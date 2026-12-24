import re
import shutil
import tempfile
from collections import Counter
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db.models import F
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.management.commands import seed_trending_conversations as seed
from films.models import Film, FilmEntry
from films.movie_source import MovieSourceUnavailable
from movielists.models import MovieList, MovieListItem, MovieListLike
from social.models import Follow
from takes.models import FilmReaction, PollVote, Take, TakeComment, TakeCommentVote, TakeVote

User = get_user_model()


@patch.object(seed, 'try_stored_film', return_value=None)
class SeedTrendingConversationsTests(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media)
        self.media = Path(media)
        settings = override_settings(MEDIA_ROOT=media)
        settings.enable()
        self.addCleanup(settings.disable)
        # The film source is never called.
        source = patch.object(seed, 'fetch_film_detail', side_effect=MovieSourceUnavailable)
        self.fetch_film_detail = source.start()
        self.addCleanup(source.stop)

    def run_seed(self, *args):
        call_command('seed_trending_conversations', *args, stdout=StringIO())

    def test_accounts_are_labelled_and_cannot_sign_in(self, _film):
        self.run_seed()
        users = User.objects.all()
        self.assertEqual(len(users), len(seed.ACCOUNTS))
        for user in users:
            self.assertTrue(user.bio.endswith('Demo account.'))
            self.assertFalse(user.has_usable_password())
            self.assertRegex(user.username, r'^[A-Za-z0-9]+$')
            self.assertLessEqual(len(user.bio), 280)

    def test_posts_and_comments_fit_the_limits_of_the_app(self, _film):
        self.run_seed()
        self.assertEqual(Take.objects.count(), len(seed.POSTS))
        for take in Take.objects.all():
            self.assertLessEqual(len(take.title), 120)
            self.assertLessEqual(len(take.body), 1500 if take.tag == 'review' else 280)
            self.assertEqual(take.reaction is not None, take.tag == 'review')
        for comment in TakeComment.objects.select_related('take', 'parent'):
            self.assertLessEqual(len(comment.body), 300)
            self.assertGreater(comment.created_at, comment.take.created_at)
            self.assertLess(comment.created_at, timezone.now())
            # An @name is somebody who is in the conversation.
            for name in re.findall(r'@(\w+)', comment.body):
                self.assertIn(name, seed.USERNAMES)
        self.assertTrue(PollVote.objects.exists())
        self.assertFalse(TakeVote.objects.filter(user_id=F('take__author_id')).exists())
        self.assertEqual(Follow.objects.filter(follower=F('following')).count(), 0)

    def test_there_is_enough_of_everything_and_nothing_twice(self, _film):
        self.run_seed()
        tags = Counter(Take.objects.values_list('tag', flat=True))
        self.assertGreaterEqual(tags['review'], 500)
        self.assertGreaterEqual(tags['question'] + tags['discussion'], 300)
        self.assertGreaterEqual(tags['poll'], 70)
        self.assertGreaterEqual(TakeComment.objects.count(), 2000)
        likes = (
            TakeVote.objects.filter(kind__in=['up', 'like']).count()
            + TakeCommentVote.objects.filter(kind='like').count() + MovieListLike.objects.count()
        )
        self.assertGreater(likes, 25500)
        bodies = Counter(Take.objects.values_list('body', flat=True))
        self.assertEqual([body for body, times in bodies.items() if times > 1], [])
        release = {seed.FILMS[key][0]: day for key, day in seed.RELEASED.items()}
        for film_id, created in Take.objects.filter(film_id__in=release).values_list('film_id', 'created_at'):
            self.assertGreaterEqual((created.month, created.day), release[film_id])

    def test_everyone_has_an_avatar_a_cover_a_top_five_and_follows(self, _film):
        self.run_seed()
        for user in User.objects.all():
            self.assertTrue(user.avatar.storage.exists(user.avatar.name))
            self.assertTrue(user.cover.storage.exists(user.cover.name))
            self.assertEqual(FilmEntry.objects.filter(user=user, list_type='top_5').count(), 5)
            self.assertTrue(Follow.objects.filter(follower=user).exists())
            self.assertTrue(Follow.objects.filter(following=user).exists())
        self.assertEqual(MovieList.objects.count(), len(seed.COLLECTIONS))
        # Random, so not everybody follows everybody.
        everybody = len(seed.ACCOUNTS) * (len(seed.ACCOUNTS) - 1)
        self.assertLess(Follow.objects.count(), everybody / 2)
        self.run_seed('--remove')
        self.assertEqual([path for path in self.media.rglob('*') if path.is_file()], [])

    def test_reset_replaces_the_accounts_of_the_first_version(self, _film):
        former = User(username='kaiju_june', email='kaiju_june@example.com', bio='Monsters. Demo account.')
        former.set_unusable_password()
        former.save()
        self.run_seed('--reset')
        self.assertFalse(User.objects.filter(username='kaiju_june').exists())
        self.assertEqual(User.objects.count(), len(seed.ACCOUNTS))

    def test_a_rerun_fills_in_films_stored_without_details(self, _film):
        self.run_seed()
        matrix = Film.objects.get(imdb_id='tt0133093')
        self.assertEqual((matrix.poster_url, matrix.overview), (seed.FILMS['matrix'][3], ''))
        self.fetch_film_detail.side_effect = None
        self.fetch_film_detail.return_value = {
            'title': 'A film', 'year': 1999, 'overview': 'A plot.', 'runtime': 136, 'genres': ['Action'],
            'director': 'Someone', 'poster_url': 'https://example.com/new.jpg', 'rating': 8.7,
        }
        self.run_seed()
        matrix.refresh_from_db()
        self.assertEqual((matrix.poster_url, matrix.overview), ('https://example.com/new.jpg', 'A plot.'))
        self.assertFalse(MovieListItem.objects.exclude(poster_url='https://example.com/new.jpg').exists())
        self.assertFalse(Film.objects.filter(overview='').exists())

    def test_a_rerun_adds_only_what_is_new(self, _film):
        self.run_seed()
        deep = Take.objects.filter(film_id=seed.FILMS['the_father'][0])
        # As if these posts had been written after the accounts were made.
        FilmReaction.objects.filter(film_id=seed.FILMS['the_father'][0]).delete()
        deep.delete()
        MovieList.objects.filter(name__startswith='Films that need a long talk').delete()
        kept = Take.objects.first()
        person = User.objects.create_user('person', 'person@example.org', 'a-test-pass-1')
        reply = TakeComment.objects.create(take=kept, author=person, body='A real reply')
        self.run_seed()
        self.assertEqual(Take.objects.count(), len(seed.POSTS))
        self.assertEqual(MovieList.objects.count(), len(seed.COLLECTIONS))
        self.assertTrue(TakeComment.objects.filter(pk=reply.pk).exists())
        self.run_seed()
        self.assertEqual(Take.objects.count(), len(seed.POSTS))

    def test_answers_hang_under_the_line_they_answer(self, _film):
        self.run_seed()
        deep = TakeComment.objects.filter(take__film_id=seed.FILMS['the_father'][0], parent__parent__isnull=False)
        self.assertTrue(deep.exists())
        for comment in deep.select_related('parent'):
            self.assertNotEqual(comment.author_id, comment.parent.author_id)
            self.assertGreater(comment.created_at, comment.parent.created_at)
        flat = TakeComment.objects.filter(take__film_id=seed.FILMS['inception'][0], parent__parent__isnull=False)
        self.assertFalse(flat.exists())

    def test_long_threads_have_several_people(self, _film):
        threads = [thread for post in seed.POSTS for thread in post['threads'] if len(thread) >= 6]
        self.assertGreaterEqual(len(threads), 25)
        for thread in threads:
            self.assertGreaterEqual(len({name for name, _said in thread}), 2)
            for (one, _), (two, _) in zip(thread, thread[1:]):
                self.assertNotEqual(one, two)

    def test_runs_once_and_remove_only_deletes_its_own(self, _film):
        other = User.objects.create_user('someone', 'someone@example.com', 'a-test-pass-1')
        self.run_seed()
        self.run_seed()
        self.assertEqual(Take.objects.count(), len(seed.POSTS))
        self.run_seed('--remove')
        self.assertEqual(list(User.objects.all()), [other])
        self.assertFalse(Take.objects.exists())

    def test_leaves_a_real_person_with_the_same_username_alone(self, _film):
        User.objects.create_user('JuneKaiju', 'june@example.org', 'a-test-pass-1')
        with self.assertRaises(CommandError):
            self.run_seed()
        self.run_seed('--remove')
        self.assertTrue(User.objects.filter(username='JuneKaiju').exists())
        self.assertFalse(Take.objects.exists())
