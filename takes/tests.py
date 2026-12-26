import tempfile
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from films.models import Person
from films.movie_source import MovieSourceUnavailable
from social.models import FriendRequest

from .models import FilmReaction, Tag, Take, TakeComment, TakeCommentVote, TakeVote

FILM = 'tt0111161'


class SummaryTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.ben = User.objects.create_user(username='ben', password='pw-123456')
        self.cara = User.objects.create_user(username='cara', password='pw-123456')
        self.client.force_authenticate(self.viewer)

    def react(self, user, reaction):
        FilmReaction.objects.create(film_id=FILM, user=user, reaction=reaction)

    def summary(self):
        response = self.client.get(f'/api/takes/films/{FILM}/summary/')
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_everyone_percent_counts_positive_over_positive_plus_negative(self):
        self.react(self.ana, 'loved')
        self.react(self.ben, 'bored')
        self.react(self.cara, 'shocked')
        data = self.summary()
        self.assertEqual(data['total'], 3)
        self.assertEqual(data['everyone_percent'], 50)
        self.assertEqual(data['trusted_percent'], 50)

    def test_neutral_reactions_are_excluded_from_percentages(self):
        self.react(self.ana, 'shocked')
        self.react(self.ben, 'made_cry')
        data = self.summary()
        self.assertIsNone(data['everyone_percent'])
        self.assertIsNone(data['trusted_percent'])

    def test_most_felt_lists_top_three_with_counts(self):
        self.react(self.ana, 'loved')
        self.react(self.ben, 'loved')
        self.react(self.cara, 'bored')
        data = self.summary()
        self.assertEqual(
            data['most_felt'],
            [{'reaction': 'loved', 'count': 2}, {'reaction': 'bored', 'count': 1}],
        )

    def test_trusted_percent_weights_authors_with_up_votes(self):
        take = Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Great.')
        for voter in (self.viewer, self.ben, self.cara):
            TakeVote.objects.create(take=take, user=voter, kind='up')
        self.react(self.ana, 'loved')
        self.react(self.ben, 'bored')
        data = self.summary()
        self.assertEqual(data['everyone_percent'], 50)
        self.assertEqual(data['trusted_percent'], round(100 * 1.3 / 2.3))

    def test_my_reaction_reflects_viewer(self):
        self.react(self.viewer, 'masterpiece')
        self.assertEqual(self.summary()['my_reaction'], 'masterpiece')


class MultiReactionTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.client.force_authenticate(self.viewer)
        self.url = f'/api/takes/films/{FILM}/reaction/'

    def put(self, body):
        return self.client.put(self.url, body, format='json')

    def test_up_to_three_feelings_are_kept_in_pick_order(self):
        data = self.put({'reactions': ['made_think', 'loved', 'shocked']}).json()
        self.assertEqual(data['my_reactions'], ['made_think', 'loved', 'shocked'])
        self.assertEqual(data['my_reaction'], 'made_think')
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['counts']['loved'], 1)

    def test_putting_again_replaces_the_feelings(self):
        self.put({'reactions': ['loved', 'bored']})
        data = self.put({'reactions': ['masterpiece']}).json()
        self.assertEqual(data['my_reactions'], ['masterpiece'])
        self.assertEqual(FilmReaction.objects.filter(user=self.viewer).count(), 1)

    def test_empty_list_clears(self):
        self.put({'reactions': ['loved']})
        data = self.put({'reactions': []}).json()
        self.assertEqual(data['my_reactions'], [])
        self.assertIsNone(data['my_reaction'])

    def test_rejects_more_than_three_duplicates_and_unknown(self):
        for body in (
            {'reactions': ['loved', 'bored', 'shocked', 'made_cry']},
            {'reactions': ['loved', 'loved']},
            {'reactions': ['nope']},
            {'reactions': 'loved'},
            {},
        ):
            response = self.put(body)
            self.assertEqual(response.status_code, 400, body)
            self.assertEqual(response.data['code'], 'invalid_reaction')

    def test_percentages_count_people_by_their_leaning(self):
        self.put({'reactions': ['loved', 'made_think', 'bored']})
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='bored')
        data = self.client.get(f'/api/takes/films/{FILM}/summary/').json()
        self.assertEqual(data['total'], 2)
        self.assertEqual(data['everyone_percent'], 50)
        self.assertEqual(data['counts']['bored'], 2)

    def test_film_takes_carry_each_authors_current_feelings(self):
        Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Wow.')
        for reaction in ('loved', 'made_cry', 'masterpiece'):
            FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction=reaction)
        items = self.client.get(f'/api/takes/films/{FILM}/takes/').json()
        self.assertEqual(items[0]['author_reactions'], ['loved', 'made_cry', 'masterpiece'])
        self.assertEqual(items[0]['reaction'], 'loved')

    def test_a_new_take_carries_all_the_authors_feelings(self):
        self.put({'reactions': ['blew_mind', 'loved']})
        item = self.client.post(
            f'/api/takes/films/{FILM}/takes/', {'body': 'Big.'}, format='json'
        ).json()
        self.assertEqual(item['author_reactions'], ['blew_mind', 'loved'])

    def test_takes_carry_the_authors_frame(self):
        self.ana.equipped_frame = 'gold'
        self.ana.save(update_fields=['equipped_frame'])
        Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Wow.')
        items = self.client.get(f'/api/takes/films/{FILM}/takes/').json()
        self.assertEqual(items[0]['author_frame'], 'gold')

    def test_a_take_can_be_up_to_1500_characters(self):
        self.put({'reactions': ['loved']})
        url = f'/api/takes/films/{FILM}/takes/'
        ok = self.client.post(url, {'body': 'a' * 1500}, format='json')
        self.assertEqual(ok.status_code, 201, ok.content)
        Take.objects.filter(author=self.viewer).delete()
        too_long = self.client.post(url, {'body': 'a' * 1501}, format='json')
        self.assertEqual(too_long.status_code, 400)

    def test_review_take_keeps_the_first_feeling(self):
        take = Take.objects.create(film_id=FILM, author=self.viewer, reaction='bored', body='Hm.')
        self.put({'reactions': ['blew_mind', 'loved']})
        take.refresh_from_db()
        self.assertEqual(take.reaction, 'blew_mind')


class ReactionTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.client.force_authenticate(self.viewer)
        self.url = f'/api/takes/films/{FILM}/reaction/'

    def test_put_sets_reaction(self):
        response = self.client.put(self.url, {'reaction': 'loved'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['my_reaction'], 'loved')
        self.assertTrue(FilmReaction.objects.filter(user=self.viewer, reaction='loved').exists())

    def test_put_null_clears_reaction(self):
        self.client.put(self.url, {'reaction': 'loved'}, format='json')
        response = self.client.put(self.url, {'reaction': None}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()['my_reaction'])
        self.assertFalse(FilmReaction.objects.filter(user=self.viewer).exists())

    def test_clearing_reaction_keeps_take_reaction(self):
        self.client.put(self.url, {'reaction': 'loved'}, format='json')
        self.client.post(f'/api/takes/films/{FILM}/takes/', {'body': 'Solid.'}, format='json')
        self.client.put(self.url, {'reaction': None}, format='json')
        self.assertEqual(Take.objects.get(film_id=FILM, author=self.viewer).reaction, 'loved')

    def test_changing_reaction_updates_existing_take(self):
        self.client.put(self.url, {'reaction': 'loved'}, format='json')
        self.client.post(f'/api/takes/films/{FILM}/takes/', {'body': 'Solid.'}, format='json')
        self.client.put(self.url, {'reaction': 'bored'}, format='json')
        self.assertEqual(Take.objects.get(film_id=FILM, author=self.viewer).reaction, 'bored')

    def test_invalid_reaction_is_rejected(self):
        response = self.client.put(self.url, {'reaction': 'meh'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_reaction')

    def test_missing_reaction_key_is_rejected(self):
        response = self.client.put(self.url, {}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_reaction')


class TakeTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.ben = User.objects.create_user(username='ben', password='pw-123456')
        self.url = f'/api/takes/films/{FILM}/takes/'

    def test_take_requires_reaction_first(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'Hi.'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'reaction_required')

    def test_take_is_created_with_reaction(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='made_think')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': '  Hi.  '}, format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['body'], 'Hi.')
        self.assertEqual(data['reaction'], 'made_think')
        self.assertTrue(data['is_mine'])
        self.assertFalse(data['is_most_helpful'])

    def test_take_keeps_its_title(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'title': '  A classic  ', 'body': 'Hi.'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['title'], 'A classic')
        feed = self.client.get(self.url).json()
        self.assertEqual(feed[0]['title'], 'A classic')

    def test_take_can_use_the_wizard_express_skin(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'All aboard.', 'skin': 'wizard_express'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['skin'], 'wizard_express')

    def test_take_skin_defaults_to_normal(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'Plain.'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['skin'], 'normal')
        self.assertEqual(Take.objects.get().skin, 'normal')

    def test_take_skin_is_saved_and_shown_to_others(self):
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='loved')
        self.client.force_authenticate(self.ana)
        response = self.client.post(
            self.url, {'body': 'Zap.', 'skin': 'electric_thunder'}, format='json'
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['skin'], 'electric_thunder')

        self.client.force_authenticate(self.viewer)
        takes = self.client.get(self.url).json()
        self.assertEqual(takes[0]['skin'], 'electric_thunder')

    def test_unknown_take_skin_is_rejected(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'Hi.', 'skin': 'rainbow'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Take.objects.exists())

    def test_second_take_for_same_film_is_conflict(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.client.force_authenticate(self.viewer)
        self.client.post(self.url, {'body': 'One.'}, format='json')
        response = self.client.post(self.url, {'body': 'Two.'}, format='json')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'already_posted')

    def test_empty_body_is_rejected(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': '   '}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_takes_are_ordered_by_helpfulness_and_flag_most_helpful_for_others(self):
        older = Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Older.')
        Take.objects.create(film_id=FILM, author=self.ben, reaction='bored', body='Newer.')
        TakeVote.objects.create(take=older, user=self.ben, kind='up')

        self.client.force_authenticate(self.viewer)
        takes = self.client.get(self.url).json()
        self.assertEqual([take['body'] for take in takes], ['Older.', 'Newer.'])
        self.assertTrue(takes[0]['is_most_helpful'])
        self.assertFalse(takes[1]['is_most_helpful'])

    def test_most_helpful_never_flags_own_take(self):
        mine = Take.objects.create(film_id=FILM, author=self.viewer, reaction='loved', body='Mine.')
        TakeVote.objects.create(take=mine, user=self.ana, kind='up')

        self.client.force_authenticate(self.viewer)
        takes = self.client.get(self.url).json()
        self.assertEqual(takes[0]['id'], mine.id)
        self.assertFalse(takes[0]['is_most_helpful'])
        self.assertTrue(takes[0]['is_mine'])


class VoteTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.take = Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Yes.')
        self.client.force_authenticate(self.viewer)

    def url(self, kind, take_id=None):
        return f'/api/takes/takes/{take_id or self.take.id}/votes/{kind}/'

    def test_vote_is_idempotent_and_can_be_removed(self):
        self.client.put(self.url('up'), {'active': True}, format='json')
        response = self.client.put(self.url('up'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TakeVote.objects.filter(take=self.take, user=self.viewer).count(), 1)
        self.assertEqual(response.json()['votes']['up'], 1)
        self.assertEqual(response.json()['my_votes'], ['up'])

        response = self.client.put(self.url('up'), {'active': False}, format='json')
        self.assertEqual(response.json()['votes']['up'], 0)
        self.assertEqual(response.json()['my_votes'], [])

    def test_cannot_vote_on_own_take(self):
        self.client.force_authenticate(self.ana)
        response = self.client.put(self.url('up'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'own_take')

    def test_unknown_vote_kind_is_rejected(self):
        response = self.client.put(self.url('thumbs_up'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_vote')

    def test_missing_take_is_404(self):
        response = self.client.put(self.url('up', take_id=999999), {'active': True}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_like_and_dislike_work_on_questions(self):
        self.take.tag = 'question'
        self.take.save(update_fields=['tag'])
        response = self.client.put(self.url('like'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['votes']['like'], 1)
        self.assertEqual(response.json()['my_votes'], ['like'])

        response = self.client.put(self.url('dislike'), {'active': True}, format='json')
        self.assertEqual(response.json()['votes']['dislike'], 1)
        self.assertEqual(response.json()['votes']['like'], 0)
        self.assertEqual(response.json()['my_votes'], ['dislike'])

    def test_topic_takes_only_one_of_like_or_dislike(self):
        self.take.tag = 'question'
        self.take.save(update_fields=['tag'])
        self.client.put(self.url('dislike'), {'active': True}, format='json')
        response = self.client.put(self.url('like'), {'active': True}, format='json')
        self.assertEqual(response.json()['my_votes'], ['like'])
        self.assertEqual(TakeVote.objects.filter(take=self.take, user=self.viewer).count(), 1)
        response = self.client.put(self.url('like'), {'active': False}, format='json')
        self.assertEqual(response.json()['my_votes'], [])

    def test_like_and_dislike_are_rejected_on_reviews(self):
        response = self.client.put(self.url('like'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_vote')
        self.assertFalse(TakeVote.objects.filter(take=self.take, kind='like').exists())


class CommentTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.take = Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Yes.')
        self.url = f'/api/takes/takes/{self.take.id}/comments/'

    def test_writer_comment_is_flagged(self):
        self.client.force_authenticate(self.ana)
        response = self.client.post(self.url, {'body': 'Thanks all.'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['is_writer'])

    def test_other_viewer_comment_is_not_writer(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'Agreed.'}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.json()['is_writer'])

    def test_comments_list_in_order_and_counted_on_take(self):
        self.client.force_authenticate(self.viewer)
        self.client.post(self.url, {'body': 'First.'}, format='json')
        self.client.post(self.url, {'body': 'Second.'}, format='json')
        comments = self.client.get(self.url).json()
        self.assertEqual([comment['body'] for comment in comments], ['First.', 'Second.'])
        takes = self.client.get(f'/api/takes/films/{FILM}/takes/').json()
        self.assertEqual(takes[0]['comment_count'], 2)

    def test_comment_is_bounded_to_300_characters(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'x' * 301}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(TakeComment.objects.count(), 0)

    def test_missing_take_is_404(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.get('/api/takes/takes/999999/comments/')
        self.assertEqual(response.status_code, 404)

    def test_reply_points_at_its_parent_comment(self):
        self.client.force_authenticate(self.viewer)
        parent = self.client.post(self.url, {'body': 'Parent.'}, format='json').json()
        reply = self.client.post(
            self.url, {'body': 'Child.', 'parent_id': parent['id']}, format='json'
        ).json()
        self.assertEqual(reply['parent_id'], parent['id'])
        comments = self.client.get(self.url).json()
        self.assertIsNone(comments[0]['parent_id'])
        self.assertEqual(comments[1]['parent_id'], parent['id'])

    def test_reply_to_a_comment_on_another_take_is_rejected(self):
        cara = get_user_model().objects.create_user(username='cara', password='pw-123456')
        other = Take.objects.create(film_id='tt0068646', author=cara, reaction='loved', body='Other.')
        foreign = TakeComment.objects.create(take=other, author=cara, body='Elsewhere.')
        self.client.force_authenticate(self.viewer)
        response = self.client.post(
            self.url, {'body': 'Hi.', 'parent_id': foreign.id}, format='json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_parent')
        self.assertEqual(TakeComment.objects.filter(take=self.take).count(), 0)

    def test_comment_without_parent_is_top_level(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.post(self.url, {'body': 'Top.', 'parent_id': None}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()['parent_id'])


class FriendActivityTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.dan = User.objects.create_user(username='dan', password='pw-123456')
        self.ben = User.objects.create_user(username='ben', password='pw-123456')
        self.cara = User.objects.create_user(username='cara', password='pw-123456')
        FriendRequest.objects.create(sender=self.viewer, receiver=self.ana, status='accepted')
        FriendRequest.objects.create(sender=self.dan, receiver=self.viewer, status='accepted')
        FriendRequest.objects.create(sender=self.ben, receiver=self.viewer, status='pending')
        self.url = f'/api/takes/films/{FILM}/friends/'
        self.client.force_authenticate(self.viewer)

    def test_only_accepted_friends_in_either_direction_appear(self):
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='loved')
        FilmReaction.objects.create(film_id=FILM, user=self.dan, reaction='made_laugh')
        FilmReaction.objects.create(film_id=FILM, user=self.ben, reaction='bored')
        FilmReaction.objects.create(film_id=FILM, user=self.cara, reaction='shocked')
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        data = self.client.get(self.url).json()
        self.assertEqual(sorted(row['user']['username'] for row in data), ['ana', 'dan'])

    def test_row_includes_reaction_and_take_preview(self):
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='loved')
        take = Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Great.')
        data = self.client.get(self.url).json()
        self.assertEqual(data[0]['reaction'], 'loved')
        self.assertEqual(data[0]['take']['id'], take.id)
        self.assertEqual(data[0]['take']['body'], 'Great.')
        self.assertEqual(data[0]['user']['id'], self.ana.id)
        self.assertEqual(data[0]['user']['equipped_frame'], 'bronze')
        self.assertIn('updated_at', data[0])

    def test_reaction_without_take_has_null_take(self):
        FilmReaction.objects.create(film_id=FILM, user=self.dan, reaction='made_laugh')
        data = self.client.get(self.url).json()
        self.assertEqual(len(data), 1)
        self.assertIsNone(data[0]['take'])

    def test_cleared_reaction_is_hidden(self):
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='loved')
        Take.objects.create(film_id=FILM, author=self.ana, reaction='loved', body='Great.')
        FilmReaction.objects.filter(film_id=FILM, user=self.ana).delete()
        self.assertEqual(self.client.get(self.url).json(), [])

    def test_no_friends_returns_empty_list(self):
        FriendRequest.objects.all().delete()
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='loved')
        self.assertEqual(self.client.get(self.url).json(), [])


class TopicTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.client.force_authenticate(self.viewer)

    def post(self, body, tag=None, film=FILM):
        payload = {'body': body}
        if tag is not None:
            payload['tag'] = tag
        return self.client.post(f'/api/takes/films/{film}/takes/', payload, format='json')

    def test_question_needs_no_reaction(self):
        response = self.post('Who shot the cafe scene?', 'question')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['tag'], 'question')
        self.assertIsNone(response.json()['reaction'])

    def test_review_still_requires_a_reaction(self):
        response = self.post('Great film.', 'review')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'reaction_required')

    def test_topics_do_not_block_a_review_on_the_same_film(self):
        self.post('A question', 'question')
        self.post('A discussion', 'discussion')
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        response = self.post('My review', 'review')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.post('Another review', 'review').status_code, 409)

    def test_reaction_change_leaves_topics_untouched(self):
        self.post('A question', 'question')
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.post('My review', 'review')
        self.client.put(f'/api/takes/films/{FILM}/reaction/', {'reaction': 'bored'}, format='json')
        topic = Take.objects.get(author=self.viewer, tag='question')
        self.assertIsNone(topic.reaction)
        self.assertEqual(Take.objects.get(author=self.viewer, tag='review').reaction, 'bored')

    def test_explore_lists_topics_from_any_film_newest_first(self):
        self.client.logout()
        self.client.force_authenticate(self.ana)
        self.post('Old discussion', 'discussion', film='tt0000001')
        self.post('Newest question', 'question', film='tt0000002')
        feed = self.client.get('/api/takes/explore/').json()
        self.assertEqual([item['body'] for item in feed], ['Newest question', 'Old discussion'])
        self.assertEqual(feed[0]['film']['film_id'], 'tt0000002')
        self.assertEqual(feed[0]['tag'], 'question')

    def _explore_ids(self, query=''):
        return [item['id'] for item in self.client.get(f'/api/takes/explore/{query}').json()]

    def test_explore_pages_reach_every_take_once_by_date(self):
        now = timezone.now()
        takes = [
            Take.objects.create(film_id='tt1', author=self.ana, tag='question', body=f'Q{i}')
            for i in range(65)
        ]
        # Dates that disagree with ids, and a few that are the same.
        for i, take in enumerate(takes):
            Take.objects.filter(pk=take.pk).update(created_at=now - timedelta(minutes=(i * 7) % 60))
        seen, before = [], ''
        for size in (30, 30, 5, 0):
            page = self._explore_ids(before)
            self.assertEqual(len(page), size)
            seen += page
            before = f'?before={seen[-1]}'
        expected = list(Take.objects.order_by('-created_at', '-id').values_list('id', flat=True))
        self.assertEqual(seen, expected)

    def test_explore_page_after_a_deleted_take_carries_on(self):
        ids = [
            Take.objects.create(film_id='tt1', author=self.ana, tag='question', body=f'Q{i}').id
            for i in range(4)
        ]
        Take.objects.filter(pk=ids[2]).delete()
        self.assertEqual(self._explore_ids(f'?before={ids[2]}'), [ids[1], ids[0]])

    def test_guests_read_and_change_nothing(self):
        self.ana.username = 'ana@example.com'
        self.ana.save()
        FilmReaction.objects.create(film_id=FILM, user=self.ana, reaction='loved')
        take = Take.objects.create(film_id=FILM, author=self.ana, tag='question', body='Why?')
        poll = Take.objects.create(film_id='', author=self.ana, tag='poll', body='Pick')
        reply = TakeComment.objects.create(take=take, author=self.ana, body='Because @ana@example.com')
        TakeVote.objects.create(take=take, user=self.viewer, kind='like')
        self.client.force_authenticate(None)

        reads = {
            path: self.client.get(f'/api/takes/{path}')
            for path in (
                'explore/', 'top/', 'topics/trending/', f'films/{FILM}/summary/',
                f'films/{FILM}/takes/', f'takes/{take.id}/', f'takes/{take.id}/comments/',
            )
        }
        for path, response in reads.items():
            self.assertEqual(response.status_code, 200, path)
            # An email address used as a name never leaves the server.
            self.assertNotIn('@example.com', response.content.decode(), path)
        item = reads[f'takes/{take.id}/'].json()
        self.assertEqual(item['author_name'], 'ana')
        self.assertEqual((item['is_mine'], item['my_votes'], item['is_saved']), (False, [], False))
        self.assertEqual(item['votes']['like'], 1)
        self.assertEqual(reads[f'films/{FILM}/summary/'].json()['my_reactions'], [])

        for method, path in (
            ('get', 'friends/takes/'), ('get', 'friends/stories/'), ('get', 'me/takes/'), ('get', 'saved/'),
            ('get', f'films/{FILM}/friends/'), ('get', 'leaderboard/'),
            ('post', 'topics/'), ('post', f'films/{FILM}/takes/'), ('put', f'films/{FILM}/reaction/'),
            ('patch', f'takes/{take.id}/'), ('delete', f'takes/{take.id}/'),
            ('post', f'takes/{take.id}/comments/'), ('put', f'takes/{take.id}/votes/like/'),
            ('put', f'takes/{take.id}/save/'), ('post', f'takes/{take.id}/report/'),
            ('post', f'takes/{take.id}/share/'), ('post', f'takes/{poll.id}/poll/'),
            ('put', f'comments/{reply.id}/votes/like/'), ('post', 'translate/'),
        ):
            response = getattr(self.client, method)(f'/api/takes/{path}', {}, format='json')
            self.assertEqual(response.status_code, 401, (method, path))
        self.assertTrue(Take.objects.filter(pk=take.pk, body='Why?').exists())

    def test_members_still_see_full_usernames(self):
        self.ana.username = 'ana@example.com'
        self.ana.save()
        Take.objects.create(film_id=FILM, author=self.ana, tag='question', body='Why?')
        self.assertEqual(self.client.get('/api/takes/explore/').json()[0]['author_name'], 'ana@example.com')

    def test_explore_filters_by_tag(self):
        self.post('A question', 'question', film='tt0000001')
        self.post('A discussion', 'discussion', film='tt0000002')
        feed = self.client.get('/api/takes/explore/?tag=question').json()
        self.assertEqual([item['body'] for item in feed], ['A question'])
        bad = self.client.get('/api/takes/explore/?tag=nonsense')
        self.assertEqual((bad.status_code, bad.json()['code']), (400, 'invalid_tag'))

    def test_explore_ignores_an_unusable_before(self):
        self.post('A question', 'question', film='tt0000001')
        for value in ('', 'abc', '-1', '9' * 40):
            self.assertEqual(len(self._explore_ids(f'?before={value}')), 1)

    def test_trending_ranks_recent_topics_by_replies_and_votes(self):
        self.post('Quiet question', 'question', film='tt0000001')
        self.post('Busy discussion', 'discussion', film='tt0000002')
        busy = Take.objects.get(body='Busy discussion')
        TakeComment.objects.create(take=busy, author=self.ana, body='Agreed')
        TakeVote.objects.create(take=busy, user=self.ana, kind='up')
        feed = self.client.get('/api/takes/topics/trending/').json()
        self.assertEqual([item['body'] for item in feed], ['Busy discussion', 'Quiet question'])
        self.assertEqual(feed[0]['comment_count'], 1)

    def test_top_takes_rank_all_time_by_replies_and_votes(self):
        self.post('Quiet question', 'question', film='tt0000001')
        self.post('Busy poll-free scene', 'scene', film='tt0000002')
        busy = Take.objects.get(body='Busy poll-free scene')
        Take.objects.filter(id=busy.id).update(created_at=timezone.now() - timedelta(days=60))
        TakeComment.objects.create(take=busy, author=self.ana, body='Agreed')
        feed = self.client.get('/api/takes/top/').json()
        self.assertEqual([item['body'] for item in feed], ['Busy poll-free scene', 'Quiet question'])

    def test_top_takes_filter_by_tag_and_reject_unknown_tag(self):
        self.post('A question', 'question', film='tt0000001')
        self.post('A scene', 'scene', film='tt0000002')
        feed = self.client.get('/api/takes/top/', {'tag': 'scene'}).json()
        self.assertEqual([item['body'] for item in feed], ['A scene'])
        response = self.client.get('/api/takes/top/', {'tag': 'nope'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'invalid_tag')

    def test_trending_skips_reviews_and_topics_older_than_a_week(self):
        FilmReaction.objects.create(film_id=FILM, user=self.viewer, reaction='loved')
        self.post('My review', 'review')
        self.post('Stale question', 'question')
        Take.objects.filter(body='Stale question').update(
            created_at=timezone.now() - timedelta(days=8)
        )
        self.post('Fresh question', 'question')
        feed = self.client.get('/api/takes/topics/trending/').json()
        self.assertEqual([item['body'] for item in feed], ['Fresh question'])


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class TopicCreateTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.client.force_authenticate(self.viewer)

    def photo(self, name='pic.png', content_type='image/png', size=1024):
        return SimpleUploadedFile(name, b'x' * size, content_type=content_type)

    def post(self, **data):
        return self.client.post('/api/takes/topics/', data, format='multipart')

    def test_question_about_a_movie_has_no_reaction(self):
        response = self.post(body='Who shot the cafe scene?', tag='question', film_id=FILM)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['film_id'], FILM)
        self.assertEqual(response.json()['tag'], 'question')
        self.assertIsNone(response.json()['reaction'])
        self.assertIsNone(response.json()['image_url'])

    def test_topic_keeps_its_card_skin(self):
        response = self.post(
            body='Who shot it?', tag='question', film_id=FILM, skin='electric_thunder'
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['skin'], 'electric_thunder')
        self.assertEqual(self.client.get('/api/takes/explore/').json()[0]['skin'], 'electric_thunder')

    def test_photo_topic_needs_no_movie(self):
        response = self.post(body='Spot the location?', tag='discussion', image=self.photo())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['film_id'], '')
        self.assertIn('takes/', response.json()['image_url'])
        self.assertEqual(Take.objects.get().tag, 'discussion')

    def test_hot_takes_are_discussions_now(self):
        response = self.post(body='A bold film opinion', tag='hot_take', film_id=FILM)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['tag'], 'discussion')
        old = Take.objects.create(film_id=FILM, author=self.viewer, tag='hot_take', body='Old one')
        found = self.client.get('/api/takes/explore/', {'tag': 'discussion'}).json()
        self.assertEqual({take['id'] for take in found}, {old.id, response.json()['id']})

    def test_topic_needs_a_movie_or_a_photo(self):
        response = self.post(body='Just words', tag='question')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'topic_needs_subject')
        self.assertFalse(Take.objects.exists())

    def test_reviews_cannot_use_the_topic_endpoint(self):
        response = self.post(body='Great film', tag='review', film_id=FILM)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Take.objects.exists())

    def test_rejects_non_image_files(self):
        response = self.post(body='Look', tag='question', image=self.photo('x.gif', 'image/gif'))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Take.objects.exists())

    def test_rejects_photos_over_five_megabytes(self):
        big = self.photo(size=5 * 1024 * 1024 + 1)
        response = self.post(body='Look', tag='question', image=big)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'image_too_large')

    def test_photo_topics_appear_in_explore(self):
        self.post(body='Photo question', tag='question', image=self.photo())
        feed = self.client.get('/api/takes/explore/').json()
        self.assertEqual(feed[0]['body'], 'Photo question')
        self.assertIsNone(feed[0]['film']['film_id'] or None)


class FriendAndOwnTakesTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.stranger = User.objects.create_user(username='stranger', password='pw-123456')
        self.pending = User.objects.create_user(username='pending', password='pw-123456')
        FriendRequest.objects.create(sender=self.viewer, receiver=self.ana, status='accepted')
        FriendRequest.objects.create(sender=self.pending, receiver=self.viewer, status='pending')
        self.client.force_authenticate(self.viewer)

    def _take(self, author, body, film=FILM, tag=Tag.REVIEW):
        return Take.objects.create(
            film_id=film, author=author, tag=tag, body=body,
            reaction='loved' if tag == Tag.REVIEW else None,
        )

    def test_friend_takes_lists_only_accepted_friends_reviews_newest_first(self):
        self._take(self.ana, 'Older friend review', film='tt0000001')
        self._take(self.ana, 'Newest friend review', film='tt0000002')
        self._take(self.stranger, 'Stranger review')
        self._take(self.pending, 'Pending friend review')
        self._take(self.ana, 'Friend question', tag=Tag.QUESTION)
        feed = self.client.get('/api/takes/friends/takes/').json()
        self.assertEqual([item['body'] for item in feed],
                         ['Newest friend review', 'Older friend review'])
        self.assertEqual(feed[0]['film']['film_id'], 'tt0000002')
        self.assertFalse(feed[0]['is_mine'])

    def test_friend_takes_is_empty_without_friends(self):
        FriendRequest.objects.filter(sender=self.viewer).delete()
        self.assertEqual(self.client.get('/api/takes/friends/takes/').json(), [])

    def test_my_takes_lists_only_own_reviews(self):
        self._take(self.viewer, 'My first take', film='tt0000001')
        self._take(self.viewer, 'My question', tag=Tag.QUESTION)
        self._take(self.ana, 'Friend take', film='tt0000001')
        feed = self.client.get('/api/takes/me/takes/').json()
        self.assertEqual([item['body'] for item in feed], ['My first take'])
        self.assertTrue(feed[0]['is_mine'])
        self.assertEqual(feed[0]['film']['film_id'], 'tt0000001')

    def test_both_endpoints_require_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/takes/friends/takes/').status_code, 401)
        self.assertEqual(self.client.get('/api/takes/me/takes/').status_code, 401)


class CommentStanceTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.author = User.objects.create_user(username='author', password='pw-123456')
        self.review = Take.objects.create(
            tag=Tag.REVIEW,
            author=self.author,
            body='A review',
            reaction='loved',
        )
        self.question = Take.objects.create(
            tag=Tag.QUESTION,
            author=self.author,
            body='A question',
        )
        self.client.force_authenticate(self.viewer)

    def comments_url(self, take):
        return f'/api/takes/takes/{take.id}/comments/'

    def test_review_comment_stance_is_saved_and_serialized_on_reads(self):
        response = self.client.post(
            self.comments_url(self.review),
            {'body': 'You changed my mind', 'stance': 'changed_my_mind'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['stance'], 'changed_my_mind')

        comments = self.client.get(self.comments_url(self.review)).json()
        self.assertEqual(comments[0]['stance'], 'changed_my_mind')
        self.assertEqual(
            TakeComment.objects.get().stance,
            'changed_my_mind',
        )

    def test_comments_without_a_stance_remain_supported(self):
        response = self.client.post(
            self.comments_url(self.review),
            {'body': 'A regular comment'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()['stance'])
        self.assertIsNone(
            self.client.get(self.comments_url(self.review)).json()[0]['stance']
        )

    def test_review_author_may_comment_without_stance_but_cannot_cast_stance_vote(self):
        self.client.force_authenticate(self.author)
        response = self.client.post(
            self.comments_url(self.review),
            {'body': 'My own review', 'stance': 'changed_my_mind'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'own_take')
        self.assertFalse(TakeComment.objects.exists())
        self.assertFalse(TakeVote.objects.filter(take=self.review).exists())

        response = self.client.post(
            self.comments_url(self.review),
            {'body': 'A regular comment on my review'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()['stance'])
        self.assertFalse(TakeVote.objects.filter(take=self.review).exists())

    def test_stance_activates_existing_take_vote_once_and_updates_counters(self):
        TakeVote.objects.create(
            take=self.review,
            user=self.viewer,
            kind='draw',
        )
        response = self.client.post(
            self.comments_url(self.review),
            {'body': 'Fair point', 'stance': 'disagree_but_fair'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            TakeVote.objects.filter(
                take=self.review,
                user=self.viewer,
                kind='draw',
            ).count(),
            1,
        )

        item = next(
            item for item in self.client.get('/api/takes/explore/').json()
            if item['id'] == self.review.id
        )
        self.assertEqual(item['votes']['draw'], 1)
        self.assertEqual(item['my_votes'], ['draw'])

    def test_stance_is_rejected_for_non_review_take(self):
        response = self.client.post(
            self.comments_url(self.question),
            {'body': 'Not a review comment', 'stance': 'changed_my_mind'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_stance')
        self.assertFalse(TakeComment.objects.exists())

    def test_reply_cannot_have_a_stance(self):
        parent = TakeComment.objects.create(
            take=self.review,
            author=self.author,
            body='Top-level comment',
        )
        response = self.client.post(
            self.comments_url(self.review),
            {
                'body': 'A reply',
                'parent_id': parent.id,
                'stance': 'changed_my_mind',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_stance')
        self.assertEqual(TakeComment.objects.count(), 1)
        self.assertFalse(TakeVote.objects.filter(take=self.review).exists())

    def test_unknown_stance_is_rejected(self):
        response = self.client.post(
            self.comments_url(self.review),
            {'body': 'Invalid stance', 'stance': 'maybe'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(TakeComment.objects.exists())


class CommentVoteTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.ana = User.objects.create_user(username='ana', password='pw-123456')
        self.bo = User.objects.create_user(username='bo', password='pw-123456')
        self.take = Take.objects.create(tag=Tag.QUESTION, author=self.ana, body='Worth it?')
        self.comment = TakeComment.objects.create(take=self.take, author=self.bo, body='Yes.')

    def url(self, kind, comment_id=None):
        return f'/api/takes/comments/{comment_id or self.comment.id}/votes/{kind}/'

    def test_like_then_dislike_replaces_the_previous_vote(self):
        self.client.force_authenticate(self.viewer)
        self.client.put(self.url('like'), {'active': True}, format='json')
        response = self.client.put(self.url('dislike'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body['likes'], body['dislikes'], body['my_vote']), (0, 1, 'dislike'))
        self.assertEqual(TakeCommentVote.objects.filter(comment=self.comment, user=self.viewer).count(), 1)

    def test_removing_a_vote_clears_it(self):
        self.client.force_authenticate(self.viewer)
        self.client.put(self.url('like'), {'active': True}, format='json')
        response = self.client.put(self.url('like'), {'active': False}, format='json')
        self.assertEqual(response.json()['likes'], 0)
        self.assertIsNone(response.json()['my_vote'])

    def test_vote_is_idempotent(self):
        self.client.force_authenticate(self.viewer)
        self.client.put(self.url('like'), {'active': True}, format='json')
        response = self.client.put(self.url('like'), {'active': True}, format='json')
        self.assertEqual(response.json()['likes'], 1)

    def test_cannot_vote_on_own_comment(self):
        self.client.force_authenticate(self.bo)
        response = self.client.put(self.url('like'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'own_comment')

    def test_unknown_kind_is_rejected(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.put(self.url('loved'), {'active': True}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_vote')

    def test_missing_comment_is_404(self):
        self.client.force_authenticate(self.viewer)
        response = self.client.put(self.url('like', comment_id=99999), {'active': True}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_comment_list_counts_votes_and_flags_viewer_state(self):
        other = get_user_model().objects.create_user(username='cy', password='pw-123456')
        TakeCommentVote.objects.create(comment=self.comment, user=self.viewer, kind='like')
        TakeCommentVote.objects.create(comment=self.comment, user=other, kind='dislike')
        self.client.force_authenticate(self.viewer)
        comments = self.client.get(f'/api/takes/takes/{self.take.id}/comments/').json()
        item = comments[0]
        self.assertEqual((item['likes'], item['dislikes'], item['my_vote']), (1, 1, 'like'))
        self.assertFalse(item['is_mine'])

    def test_author_sees_is_mine_on_own_comment(self):
        self.client.force_authenticate(self.bo)
        comments = self.client.get(f'/api/takes/takes/{self.take.id}/comments/').json()
        self.assertTrue(comments[0]['is_mine'])
        self.assertEqual(comments[0]['my_vote'], None)


class PollAndSceneTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='poll-viewer', password='pw-123456')
        self.friend = User.objects.create_user(username='poll-friend', password='pw-123456')
        self.client.force_authenticate(self.viewer)

    def create(self, **payload):
        return self.client.post('/api/takes/topics/', payload, format='json')

    def test_poll_needs_no_movie_and_returns_options(self):
        response = self.create(body='Best Nolan film?', tag='poll', options=['Memento', 'Inception'])
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['tag'], 'poll')
        self.assertEqual(body['film_id'], '')
        self.assertEqual([option['label'] for option in body['poll_options']], ['Memento', 'Inception'])
        self.assertEqual({option['votes'] for option in body['poll_options']}, {0})
        self.assertIsNone(body['my_poll_option_id'])
        self.assertFalse(body['spoiler'])

    def test_poll_options_must_be_two_to_four_distinct_labels(self):
        response = self.create(body='Pick one', tag='poll', options=['Only one'])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'poll_options_invalid')

        response = self.create(body='Pick one', tag='poll', options=['Same', 'same'])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'poll_options_invalid')

        response = self.create(body='Pick one', tag='poll', options=['a', 'b', 'c', 'd', 'e'])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Take.objects.exists())

    def test_blank_poll_options_are_dropped(self):
        response = self.create(body='Pick one', tag='poll', options=['Yes', '  ', 'No'])
        self.assertEqual(response.status_code, 201)
        self.assertEqual([option['label'] for option in response.json()['poll_options']], ['Yes', 'No'])

        response = self.create(body='Pick one', tag='poll', options=['Yes', ' '])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'poll_options_invalid')

    def test_voting_counts_once_per_viewer_and_can_change(self):
        poll = self.create(body='Pick one', tag='poll', options=['Yes', 'No']).json()
        yes, no = (option['id'] for option in poll['poll_options'])
        url = f'/api/takes/takes/{poll["id"]}/poll/'

        first = self.client.post(url, {'option_id': yes}, format='json')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()['my_poll_option_id'], yes)

        self.client.force_authenticate(self.friend)
        self.client.post(url, {'option_id': no}, format='json')
        self.client.force_authenticate(self.viewer)
        changed = self.client.post(url, {'option_id': no}, format='json').json()

        counts = {option['id']: option['votes'] for option in changed['poll_options']}
        self.assertEqual(counts, {yes: 0, no: 2})
        self.assertEqual(changed['my_poll_option_id'], no)

    def test_vote_rejects_option_from_another_poll_and_non_polls(self):
        first = self.create(body='First?', tag='poll', options=['A', 'B']).json()
        second = self.create(body='Second?', tag='poll', options=['C', 'D']).json()
        url = f'/api/takes/takes/{first["id"]}/poll/'

        response = self.client.post(url, {'option_id': second['poll_options'][0]['id']}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'invalid_option')

        question = self.create(body='Why?', tag='question', film_id=FILM).json()
        response = self.client.post(f'/api/takes/takes/{question["id"]}/poll/', {'option_id': 1}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'not_a_poll')

    def test_scene_needs_a_movie_and_a_scene_name(self):
        response = self.create(body='Why it works', tag='scene', scene='The interrogation room')
        self.assertEqual(response.json()['code'], 'scene_needs_film')

        response = self.create(body='Why it works', tag='scene', film_id=FILM)
        self.assertEqual(response.json()['code'], 'scene_required')
        self.assertFalse(Take.objects.exists())

    def test_scene_and_spoiler_fields_are_saved_and_appear_in_explore(self):
        response = self.create(
            body='Nothing moves but the dialogue.', tag='scene', film_id=FILM,
            scene='The interrogation room', timecode='1h 12m', spoiler=True,
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['scene'], 'The interrogation room')
        self.assertEqual(body['timecode'], '1h 12m')
        self.assertTrue(body['spoiler'])
        self.assertEqual(body['poll_options'], [])

        feed = self.client.get('/api/takes/explore/').json()
        self.assertEqual(feed[0]['tag'], 'scene')
        self.assertTrue(feed[0]['spoiler'])
        self.assertEqual(feed[0]['scene'], 'The interrogation room')

    def test_non_scene_topics_drop_scene_fields(self):
        response = self.create(
            body='A question', tag='question', film_id=FILM, scene='Ignored', timecode='0:10'
        )
        self.assertEqual(response.json()['scene'], '')
        self.assertEqual(response.json()['timecode'], '')

    def test_poll_accepts_repeated_multipart_options_from_the_app(self):
        response = self.client.post(
            '/api/takes/topics/',
            {'body': 'Best Nolan film?', 'tag': 'poll', 'options': ['Memento', 'Inception'], 'spoiler': 'true'},
            format='multipart',
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual([option['label'] for option in body['poll_options']], ['Memento', 'Inception'])
        self.assertTrue(body['spoiler'])


class TopicTitleTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user(username='titler', password='pw-123456')
        self.client.force_authenticate(self.user)

    def test_topic_keeps_its_title_and_title_is_optional(self):
        response = self.client.post('/api/takes/topics/', {
            'title': '  Did Joker win?  ', 'body': 'He proved his point without killing Batman.', 'tag': 'question',
            'film_id': 'tt0468569',
        }, format='multipart')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['title'], 'Did Joker win?')
        response = self.client.post('/api/takes/topics/', {'body': 'No title here', 'tag': 'question', 'film_id': 'tt0468569'},
                                    format='multipart')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['title'], '')

    def test_title_is_limited(self):
        response = self.client.post('/api/takes/topics/', {'title': 'x' * 121, 'body': 'b', 'tag': 'question', 'film_id': 'tt0468569'},
                                    format='multipart')
        self.assertEqual(response.status_code, 400)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class CommentPhotoTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.viewer = User.objects.create_user(username='viewer', password='pw-123456')
        self.client.force_authenticate(self.viewer)
        self.topic = Take.objects.create(film_id=FILM, author=self.viewer, tag='question', body='Why?')
        self.url = f'/api/takes/takes/{self.topic.id}/comments/'

    def photo(self, content_type='image/png', size=1024):
        return SimpleUploadedFile('pic.png', b'x' * size, content_type=content_type)

    def test_a_comment_can_carry_a_photo_with_or_without_text(self):
        response = self.client.post(self.url, {'body': 'Look', 'image': self.photo()}, format='multipart')
        self.assertEqual(response.status_code, 201)
        self.assertIn('/comments/', response.json()['image_url'])
        only_photo = self.client.post(self.url, {'image': self.photo()}, format='multipart')
        self.assertEqual(only_photo.status_code, 201)
        self.assertEqual(only_photo.json()['body'], '')
        listed = self.client.get(self.url).json()
        self.assertTrue(all(item['image_url'] for item in listed))

    def test_an_empty_comment_is_refused(self):
        response = self.client.post(self.url, {'body': '  '}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_only_small_images_are_accepted(self):
        bad_type = self.client.post(
            self.url, {'image': self.photo(content_type='application/pdf')}, format='multipart'
        )
        self.assertEqual(bad_type.status_code, 400)
        too_big = self.client.post(
            self.url, {'image': self.photo(size=5 * 1024 * 1024 + 1)}, format='multipart'
        )
        self.assertEqual(too_big.status_code, 400)

    def test_plain_comments_have_no_photo(self):
        response = self.client.post(self.url, {'body': 'Text only'}, format='json')
        self.assertIsNone(response.json()['image_url'])


class CommentAuthorTests(APITestCase):
    def test_comments_carry_the_authors_photo_and_frame(self):
        User = get_user_model()
        viewer = User.objects.create_user(username='viewer', password='pw-123456')
        viewer.equipped_frame = 'gold'
        viewer.save(update_fields=['equipped_frame'])
        topic = Take.objects.create(film_id=FILM, author=viewer, tag='question', body='Why?')
        self.client.force_authenticate(viewer)
        item = self.client.post(
            f'/api/takes/takes/{topic.id}/comments/', {'body': 'Hi'}, format='json'
        ).json()
        self.assertEqual(item['author_frame'], 'gold')
        self.assertIn('author_avatar', item)
        self.assertIsNone(item['author_avatar'])


PHOTO = 'https://m.media-amazon.com/nolan.jpg'


class PersonTopicTests(APITestCase):
    """Topics about an actor, a director or anyone else on a film's crew."""

    def setUp(self):
        self.viewer = get_user_model().objects.create_user(username='viewer', password='pw-123456')
        self.client.force_authenticate(self.viewer)
        self.nolan = Person.objects.create(
            imdb_id='nm0634240', name='Christopher Nolan', job='Director', photo_url=PHOTO,
        )

    def post(self, **data):
        return self.client.post(
            '/api/takes/topics/', {'title': 'His best decade?', 'body': 'I say the 2000s.', 'tag': 'question', **data}, format='multipart',
        )

    def test_a_topic_can_be_about_a_person(self):
        response = self.post(person_id='nm0634240')
        self.assertEqual(response.status_code, 201)
        expected = {
            'person_id': 'nm0634240', 'name': 'Christopher Nolan', 'job': 'Director',
            'photo_url': PHOTO,
        }
        self.assertEqual(response.json()['person'], expected)
        self.assertEqual(self.client.get('/api/takes/explore/').json()[0]['person'], expected)

    def test_other_posts_have_no_person(self):
        self.assertIsNone(self.post(film_id=FILM).json()['person'])

    def test_a_film_or_a_person_not_both_and_not_neither(self):
        self.assertEqual(self.post(film_id=FILM, person_id='nm0634240').json()['code'], 'one_subject')
        self.assertEqual(self.post().json()['code'], 'topic_needs_subject')

    def test_details_are_needed(self):
        self.assertEqual(self.post(body='', film_id=FILM).status_code, 400)

    def test_someone_new_is_looked_up_once_and_unknown_ids_are_refused(self):
        with mock.patch('films.suggestions.person_detail',
                        return_value={'name': 'Greta Gerwig', 'photo_url': PHOTO}) as lookup:
            self.assertEqual(self.post(person_id='nm1950086').json()['person']['name'], 'Greta Gerwig')
            self.post(person_id='nm1950086')
        self.assertEqual(lookup.call_count, 1)
        self.assertEqual(self.post(person_id='nope').json()['code'], 'person_not_found')

    def test_a_suggested_person_gets_the_imdb_photo_or_stays_as_is(self):
        Person.objects.create(imdb_id='nm0000003', name='Suggested', photo_url='https://image.tmdb.org/t/p/h632/AbCdEf12345.jpg')
        with mock.patch('films.suggestions.person_detail', side_effect=MovieSourceUnavailable()):
            first = self.post(person_id='nm0000003').json()['person']
        self.assertEqual(first['photo_url'], '/api/films/people/photo/AbCdEf12345.jpg')
        with mock.patch('films.suggestions.person_detail', return_value={'name': 'S', 'photo_url': PHOTO}):
            second = self.post(person_id='nm0000003').json()['person']
        self.assertEqual((second['name'], second['photo_url']), ('Suggested', PHOTO))

    def test_explore_asks_no_more_for_more_people(self):
        def queries():
            with CaptureQueriesContext(connection) as context:
                self.client.get('/api/takes/explore/')
            return len(context)

        self.post(person_id='nm0634240')
        one = queries()
        Person.objects.create(imdb_id='nm0000002', name='Someone', photo_url=PHOTO)
        self.post(person_id='nm0000002')
        self.assertEqual(queries(), one)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class VideoTopicTests(APITestCase):
    MP4 = b'\x00\x00\x00\x18ftypmp42' + b'x' * 64

    def setUp(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username='v', password='pw-123456'))

    def post(self, name='clip.mp4', data=MP4, **fields):
        return self.client.post('/api/takes/topics/', {
            'title': 'Watch the light', 'body': 'Frame by frame.', 'tag': 'discussion',
            'video': SimpleUploadedFile(name, data, content_type='video/mp4'), **fields,
        }, format='multipart')

    def test_a_video_can_be_the_topic(self):
        response = self.post()
        self.assertEqual(response.status_code, 201)
        self.assertIn('takes/videos/', response.json()['video_url'])
        self.assertIn('takes/videos/', self.client.get('/api/takes/explore/').json()[0]['video_url'])

    def test_it_can_also_be_about_a_film(self):
        self.assertEqual(self.post(film_id=FILM).json()['film_id'], FILM)

    def test_only_real_videos_up_to_the_limit(self):
        self.assertEqual(self.post(name='clip.exe').json()['code'], 'invalid_video')
        self.assertEqual(self.post(data=b'<html>not a video</html>').json()['code'], 'invalid_video')
        with mock.patch('takes.views.MAX_TOPIC_VIDEO_BYTES', 10):
            self.assertEqual(self.post().json()['code'], 'video_too_large')

    def test_a_photo_or_a_video(self):
        photo = SimpleUploadedFile('p.png', b'x', content_type='image/png')
        self.assertEqual(self.post(image=photo).json()['code'], 'one_attachment')

    def test_other_posts_have_no_video(self):
        response = self.client.post('/api/takes/topics/', {'body': 'b', 'tag': 'question', 'film_id': FILM})
        self.assertIsNone(response.json()['video_url'])
