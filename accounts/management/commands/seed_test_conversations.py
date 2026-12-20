"""Long, critical back-and-forths between the four test accounts made by
``seed_test_accounts``: debates under their posts (with review stances), a
debate under a list, and two long direct-message arguments.

It adds to what is there and runs once: if the debates are already in, it
does nothing. ``--remove`` takes them out again (the posts stay).

    python manage.py seed_test_conversations
    python manage.py seed_test_conversations --remove
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from messaging.models import Conversation, Membership, Message
from movielists.models import MovieList, MovieListComment
from takes.models import Take, TakeComment, TakeCommentVote
from takes.models import STANCE_VOTE
from takes.services import set_vote

User = get_user_model()

from .rename_test_accounts import DEMO_ACCOUNTS

PEOPLE = {key: new for key, (_old, new, _name, _bio) in DEMO_ACCOUNTS.items()}

# The first line of every debate opens with this, so a rerun can tell the
# debates are already in. Readers see a normal comment.
MARKER_FIRST_WORDS = 'Okay, I have to push back here.'

# Each debate: which post (author, tag, film imdb id or None), then the
# thread. The first entry is the top-level comment (with an optional review
# stance); the rest are replies to it, in order. Comments are 300 characters
# at most.
DEBATES = [
    {
        'post': ('omar', 'question', 'tt0068646'),
        'thread': [
            ('maya', None, f'{MARKER_FIRST_WORDS} Violence does not make Michael stronger, it makes him '
             'smaller. Every killing narrows who he can trust until the only person left in the room is himself.'),
            ('omar', None, 'But power in that world is trust you can enforce. Sonny was loved and he died at a '
             'toll booth. Michael is feared and he outlives everyone. Coppola is not endorsing it, he is showing '
             'the price of winning.'),
            ('lena', None, 'Look at how Coppola shoots him though. Early on Michael sits in light at the wedding. '
             'By the baptism he is in shadow while the organ plays. The film frames his rise as a descent.'),
            ('omar', None, 'Fair, the baptism montage is the thesis. He becomes godfather twice in one scene, to '
             'the child and to the family, and lies to God in both. Strong leader, hollow man. Both can be true.'),
            ('jules', None, 'Part II settles it for me. The Michael who wins everything ends alone by the lake, '
             'remembering a dinner he walked out of. Stronger, sure. Worth it? The film says no.'),
            ('maya', None, 'That is my point: strength measured by survival is the gangster’s definition, not '
             'the film’s. The door closing on Kay is Coppola telling us which definition to trust.'),
        ],
    },
    {
        'post': ('jules', 'question', 'tt0468569'),
        'thread': [
            ('lena', None, f'{MARKER_FIRST_WORDS} Harvey was always going to fall. The coin is the tell: he '
             'only ever trusted chance because he did not trust himself. The Joker just took away the trick side.'),
            ('jules', None, 'Disagree. Before Rachel dies he plays the coin as a performance, he controls the '
             'outcome. Gotham does not reveal Harvey, it breaks him. That is the scarier idea.'),
            ('omar', None, 'The film wants both. The Joker’s whole argument is that anyone falls with one bad '
             'day. If Harvey was rotten already, the Joker loses the argument and the ferry scene means less.'),
            ('lena', None, 'Okay, that is a good point. If the ferries prove people resist, Harvey has to be '
             'the counterexample of someone who did not. So he needs to be good to begin with for it to land.'),
            ('maya', None, 'And the ending only works if he was good. Batman takes the blame to protect the '
             'idea of Harvey, not the man. You only lie to preserve something that was real.'),
        ],
    },
    {
        'post': ('omar', 'hot_take', 'tt0110912'),
        'thread': [
            ('jules', None, f'{MARKER_FIRST_WORDS} Jackie Brown is a better character study, but Pulp Fiction '
             'changed how a generation thought about structure. Better and more important are not the same thing.'),
            ('omar', None, 'Important, sure. But Pulp is a playlist of great scenes. Jackie Brown is a film about '
             'ageing, money and getting out, and it lets its two leads be tired and careful. That is harder to do.'),
            ('maya', None, 'The Max Cherry thread is the best romance Tarantino has written. Nobody says it out '
             'loud. The whole film is in how Robert Forster looks at her in the mall.'),
            ('jules', None, 'I will give you Forster. But Pulp’s structure is not a gimmick: it lets Vincent die '
             'mid-film and walk out alive at the end. That is a whole argument about luck and grace.'),
            ('lena', None, 'Jules (the character) choosing to walk away is the grace note in Pulp. Jackie '
             'choosing to walk away is the whole of Jackie Brown. Same idea, one gets a scene, one gets a film.'),
            ('omar', None, 'Lena wins the thread. Both films end with someone getting out. Jackie Brown just '
             'trusts you to sit with it for two and a half hours.'),
        ],
    },
    {
        'post': ('jules', 'hot_take', 'tt1877830'),
        'thread': [
            ('omar', None, f'{MARKER_FIRST_WORDS} The Batman is the best-looking Batman film, but The Dark Knight '
             'is the better film. Reeves has mood. Nolan has an argument, and every set piece serves it.'),
            ('jules', None, 'Reeves has an argument too: vengeance is not justice, and Batman spent two years '
             'learning it. The flood scene, where he leads people out with a flare, is the whole character change.'),
            ('maya', None, 'I like that it is a detective story, but the Riddler’s politics feel like a '
             'checklist. The Joker was frightening because he had no programme. The Riddler has a subreddit.'),
            ('jules', None, 'That is the point though. The Riddler is what Batman’s vengeance looks like with '
             'a following. Batman sees himself in him and has to change. Nolan’s Joker never makes Bruce change.'),
            ('lena', None, 'Honestly this changed my mind a bit. TDK is about holding the line, The Batman is '
             'about learning which line to hold. Different films. I still rewatch TDK more.'),
        ],
    },
    {
        'post': ('jules', 'review', 'tt7286456'),
        'thread': [
            ('maya', 'disagree_but_fair', f'{MARKER_FIRST_WORDS} The film is not telling you what to feel, '
             'it is trapping you in Arthur’s head. The unreliable narration is the point. You are supposed to be '
             'unsure what is real.'),
            ('jules', None, 'Then it needed to trust that ambiguity. Instead it explains itself with the fridge, '
             'the files, the Murray monologue. An unreliable narrator who keeps over-explaining is just a reliable '
             'one in a costume.'),
            ('omar', None, 'The Murray speech is the weakest scene. Everything Phoenix shows with his body '
             'earlier gets said out loud there. It is the film losing its nerve right at the climax.'),
            ('maya', None, 'I will concede the speech. But the stairs dance works because it does not explain '
             'anything. That one scene is braver than most of the Scorsese films it is quoting.'),
            ('lena', None, 'The music is doing the heavy lifting in those moments. Hildur Guðnadóttir’s cello '
             'says what the script does not. Maybe that is why the explained scenes feel worse next to them.'),
        ],
    },
    {
        'post': ('lena', 'hot_take', 'tt1856101'),
        'thread': [
            ('omar', None, f'{MARKER_FIRST_WORDS} 2049 is gorgeous, but the original invented the look everyone '
             'copies, including 2049. Better made, maybe. Better film needs more than a cinematographer.'),
            ('lena', None, 'It has more than Deakins. The original asks if replicants are human. 2049 asks '
             'whether being special matters at all. K learning he is nobody and choosing to help anyway is braver.'),
            ('maya', None, 'Joi is the most interesting thing in either film. Is she love or product? The film '
             'refuses to answer, and the giant ad saying his name breaks my heart every time.'),
            ('jules', None, 'The pacing loses people though. Three hours of silence is a choice, and I get why '
             'some find it cold. The original is shorter and stranger and that strangeness is its power.'),
            ('omar', None, 'Okay, the K point is strong. The original is about wanting more life. 2049 is about '
             'living the small one you have well. I still prefer Roy’s speech to anything in the sequel.'),
        ],
    },
    {
        'post': ('lena', 'question', 'tt0816692'),
        'thread': [
            ('jules', None, f'{MARKER_FIRST_WORDS} The ending is too neat. Love as a physical force is a lovely '
             'line, but the tesseract solves everything by having the main character be the ghost all along.'),
            ('lena', None, 'It is neat, but it is earned emotionally. The whole film is about a father who '
             'cannot see his daughter grow up. The tesseract lets him watch every moment he missed. It is grief.'),
            ('maya', None, 'Brand’s love speech gets mocked, but she is wrong in the plot and right in the '
             'theme. Nolan lets a scientist be sentimental and then makes the ending prove her half-right.'),
            ('omar', None, 'My problem is the last ten minutes. Murph’s deathbed scene is rushed, and Cooper '
             'leaves immediately. After three hours about missing time, he spends two minutes with her.'),
            ('lena', None, 'That is deliberate though. She tells him to go: parents should not watch their kids '
             'die. It is the film’s saddest idea, said as quickly as life actually happens.'),
        ],
    },
    {
        'post': ('maya', 'question', 'tt2582802'),
        'thread': [
            ('omar', None, f'{MARKER_FIRST_WORDS} Fletcher is a monster, and the film knows it. The point is '
             'that Andrew becomes great and becomes worse at being a person in the same moment.'),
            ('maya', None, 'But the last nine minutes play as triumph. The editing, the drums, the nod. If the '
             'film thought Fletcher was wrong, why does it end on his smile?'),
            ('lena', None, 'Because it is Andrew’s triumph and Fletcher’s too, and that is the horror. The '
             'film makes you cheer and then asks what you just cheered for. Chazelle wants you complicit.'),
            ('jules', None, 'The Charlie Parker story Fletcher tells is a lie, by the way. Jo Jones never '
             'threw a cymbal at his head. The film builds its whole philosophy on a myth, which feels intentional.'),
            ('maya', None, 'That is a great detail. So the method is built on a myth, it produces a great drummer '
             'and a broken kid. I think I am landing on: great teacher of drumming, monster as a teacher of people.'),
        ],
    },
    {
        'post': ('maya', 'discussion', 'tt6751668'),
        'thread': [
            ('lena', None, f'{MARKER_FIRST_WORDS} The peach scene is funny, but the film’s real cruelty is the '
             'smell. The Parks never do anything evil. They just keep noticing the Kims smell like the basement.'),
            ('omar', None, 'Which is why the ending is not about one bad family. Mr. Kim snaps at a gesture, '
             'the nose-pinch, not at an action. Bong makes class violence come out of a reflex.'),
            ('jules', None, 'And the Kims are not heroes either. They push out the driver and the housekeeper, '
             'people in the same position. It is a film about the poor fighting over the same small room.'),
            ('maya', None, 'Exactly. The stairs are the structure: everyone below is fighting each other while '
             'the people above barely notice. The flood only climbs down.'),
        ],
    },
]

# A debate under a list: (owner, list name) then the thread.
LIST_DEBATE = {
    'list': ('jules', 'Best superhero films, ranked'),
    'thread': [
        ('omar', 'Spider-Verse above The Dark Knight is a brave ranking. I agree it is the better superhero film, '
         'but TDK is the better film.'),
        ('jules', 'That is the whole point of the list. TDK is a crime film in a cape. Spider-Verse is the only '
         'one that could not exist in any other genre. That is what makes it the best superhero film.'),
        ('lena', 'And it is about the thing superhero films usually skip: choosing to be one. Anyone can wear '
         'the mask is a better thesis than another origin story.'),
        ('maya', 'Joker on a superhero list is the real controversy. It is a character study that happens to '
         'borrow a comic book name.'),
        ('jules', 'Fair. It is on there because it shows what the genre can be stripped down to. Ranked last '
         'for a reason.'),
    ],
}

# Long direct-message arguments: (a, b, lines).
DIRECT_DEBATES = [
    ('maya', 'jules', [
        ('maya', 'Okay, still thinking about your Joker review. I think you are wrong but I want to understand why.'),
        ('jules', 'Go on, I can take it.'),
        ('maya', 'You said it tells you what to feel. I think it does the opposite: it gives you a narrator you '
         'cannot trust and dares you to sympathise. The discomfort is the design.'),
        ('jules', 'The discomfort is real, I agree. My problem is that every time it gets ambiguous, the script '
         'steps in with a reveal. The adoption files, the fridge, the girlfriend who was never there.'),
        ('maya', 'The girlfriend reveal is the best scene though. It reframes everything you thought was warm '
         'as something he invented. That is not explaining, that is pulling the rug.'),
        ('jules', 'Pulling it once is great. Pulling it four times in the last act starts to feel like the '
         'film does not trust me to notice. Compare it to Taxi Driver, which never explains Travis.'),
        ('maya', 'Taxi Driver is not trying to be a comic book film people will see in multiplexes. Some '
         'explaining is the price of getting that audience into that much darkness.'),
        ('jules', 'That is actually a good argument. A smuggling film. I still think it is a great performance '
         'in a good film, not a great one. But I will stop saying it is thin.'),
        ('maya', 'I will take “good film”. Rewatch the stairs scene and tell me it is not great.'),
        ('jules', 'The stairs scene is great. Fine. Lunch is on me.'),
    ]),
    ('omar', 'lena', [
        ('omar', 'Your 2049 take has been living in my head. Let me try a different angle.'),
        ('lena', 'Please. I am ready.'),
        ('omar', 'The original works because it is unresolved. Is Deckard a replicant? We do not know, and it '
         'does not matter. 2049 answers questions the first film was smart enough to leave open.'),
        ('lena', 'It answers one and opens a bigger one. Yes, there is a child. But the film then tells you the '
         'child is not K, and the story of being chosen was never his. The mystery moves, it does not close.'),
        ('omar', 'Hm. So it uses the chosen-one setup to undo the chosen-one idea.'),
        ('lena', 'Exactly. Most sequels make the hero more special. 2049 makes him less special and more human '
         'in the same move. The snow scene is Roy’s rain scene inverted.'),
        ('omar', 'Okay, the snow scene comparison is good. Roy saves the man who hunted him; K saves the man '
         'he was told to replace. Both die quietly, both choose mercy.'),
        ('lena', 'So we agree it is a worthy sequel and we disagree on which one is better.'),
        ('omar', 'We agree it is a worthy sequel. The original is still better. But I respect the argument more '
         'than the film, if that makes sense.'),
        ('lena', 'It makes sense. Double bill next month, and we vote after.'),
    ]),
]


class Command(BaseCommand):
    help = 'Adds long critical debates between the four test accounts, once.'

    def add_arguments(self, parser):
        parser.add_argument('--remove', action='store_true', help='Take the debates out again.')

    def handle(self, *args, **options):
        users = {key: User.objects.filter(username=name).first() for key, name in PEOPLE.items()}
        if not all(users.values()):
            self.stdout.write('The test accounts are not there; run seed_test_accounts first.')
            return
        self.users = users
        test_ids = [user.id for user in users.values()]

        if options['remove']:
            self._remove(test_ids)
            return
        if TakeComment.objects.filter(author_id__in=test_ids, body__startswith=MARKER_FIRST_WORDS).exists():
            self.stdout.write('The test debates are already in; nothing to do.')
            return
        self.now = timezone.now()
        with transaction.atomic():
            threads = self._post_debates()
            list_replies = self._list_debate()
            messages = self._direct_debates()
        self.stdout.write(self.style.SUCCESS(
            f'Added {threads} debates under posts, a {list_replies}-comment debate under a list '
            f'and {messages} messages of direct debate between the test accounts.'
        ))

    def _when(self, after, step):
        return min(after + timedelta(hours=1, minutes=37 * step), self.now - timedelta(minutes=5))

    def _post_debates(self):
        count = 0
        for debate in DEBATES:
            author, tag, film_id = debate['post']
            posts = Take.objects.filter(author=self.users[author], tag=tag)
            if film_id:
                posts = posts.filter(film_id=film_id)
            post = posts.order_by('created_at').first()
            if post is None:
                continue
            (first_by, stance, first_body), *rest = debate['thread']
            stance = stance if post.tag == 'review' else None
            top = TakeComment.objects.create(
                take=post, author=self.users[first_by], body=first_body, stance=stance,
            )
            if stance:
                # A stance on a review also casts the matching review vote.
                set_vote(post, self.users[first_by], STANCE_VOTE[stance], True)
            TakeComment.objects.filter(pk=top.pk).update(created_at=self._when(post.created_at, 0))
            for step, (by, _stance, body) in enumerate(rest, start=1):
                reply = TakeComment.objects.create(take=post, author=self.users[by], body=body, parent=top)
                TakeComment.objects.filter(pk=reply.pk).update(created_at=self._when(post.created_at, step))
                # The others agree with the sharpest points.
                if step % 2 == 0:
                    for liker in self.users.values():
                        if liker.id != reply.author_id:
                            TakeCommentVote.objects.get_or_create(
                                comment=reply, user=liker, defaults={'kind': 'like'},
                            )
            count += 1
        return count

    def _list_debate(self):
        owner, name = LIST_DEBATE['list']
        movie_list = MovieList.objects.filter(owner=self.users[owner], name=name).first()
        if movie_list is None:
            return 0
        (first_by, first_body), *rest = LIST_DEBATE['thread']
        top = MovieListComment.objects.create(movie_list=movie_list, author=self.users[first_by], body=first_body)
        MovieListComment.objects.filter(pk=top.pk).update(created_at=self._when(movie_list.created_at, 0))
        for step, (by, body) in enumerate(rest, start=1):
            reply = MovieListComment.objects.create(
                movie_list=movie_list, author=self.users[by], parent=top, body=body,
            )
            MovieListComment.objects.filter(pk=reply.pk).update(
                created_at=self._when(movie_list.created_at, step),
            )
        return len(LIST_DEBATE['thread'])

    def _direct_debates(self):
        count = 0
        for a, b, lines in DIRECT_DEBATES:
            first, second = self.users[a], self.users[b]
            low, high = sorted((first.id, second.id))
            conversation, created = Conversation.objects.get_or_create(
                direct_key=f'{low}:{high}',
                defaults={'kind': Conversation.Kind.DIRECT, 'created_by': first},
            )
            if created:
                Membership.objects.bulk_create([
                    Membership(conversation=conversation, user=first),
                    Membership(conversation=conversation, user=second),
                ])
            start = self.now - timedelta(hours=5)
            last = start
            for n, (sender, text) in enumerate(lines):
                message = Message.objects.create(conversation=conversation, sender=self.users[sender], body=text)
                last = start + timedelta(minutes=6 * n)
                Message.objects.filter(pk=message.pk).update(created_at=last)
                count += 1
            Conversation.objects.filter(pk=conversation.pk).update(updated_at=last)
            Membership.objects.filter(conversation=conversation).update(last_read_at=last)
        return count

    def _remove(self, test_ids):
        tops = TakeComment.objects.filter(author_id__in=test_ids, body__startswith=MARKER_FIRST_WORDS)
        removed = tops.count()
        tops.delete()  # replies go with them
        list_tops = MovieListComment.objects.filter(
            author_id__in=test_ids, parent__isnull=True, body=LIST_DEBATE['thread'][0][1],
        )
        list_tops.delete()
        bodies = [text for _a, _b, lines in DIRECT_DEBATES for _s, text in lines]
        Message.objects.filter(sender_id__in=test_ids, body__in=bodies).delete()
        self.stdout.write(f'Removed {removed} debates and the direct debates.')
