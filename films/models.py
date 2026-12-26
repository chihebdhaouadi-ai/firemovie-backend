from django.conf import settings
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint

TOP5_SIZE = 5


class Film(models.Model):
    imdb_id = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=300, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    overview = models.TextField(blank=True)
    runtime = models.PositiveIntegerField(null=True, blank=True)
    genres = models.JSONField(default=list, blank=True)
    director = models.CharField(max_length=200, null=True, blank=True)
    poster_url = models.CharField(max_length=500, null=True, blank=True)
    rating = models.FloatField(null=True, blank=True)
    # The US age rating, such as PG-13; '' when it has none, null until asked.
    rated = models.CharField(max_length=20, null=True, blank=True)
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'films'

    def __str__(self):
        return f'{self.imdb_id} {self.title}'


class Person(models.Model):
    """Someone who makes films, kept so topics can be about them."""

    imdb_id = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=200)
    # What they are best known as, such as Director or Actor.
    job = models.CharField(max_length=60, blank=True, default='')
    photo_url = models.CharField(max_length=500, blank=True, default='')
    # IMDb was asked for their photo, so nobody is looked up twice.
    photo_checked = models.BooleanField(default=False)

    class Meta:
        db_table = 'people'

    def __str__(self):
        return self.name


class FilmFacts(models.Model):
    """When a film's countries, companies and credits were read (films/facts.py)."""

    film_id = models.CharField(max_length=20, unique=True)
    read_at = models.DateTimeField()

    class Meta:
        db_table = 'film_facts'


class FilmCountry(models.Model):
    """A country a film comes from, by its two-letter code."""

    film_id = models.CharField(max_length=20)
    code = models.CharField(max_length=2, db_index=True)

    class Meta:
        db_table = 'film_countries'
        constraints = [
            UniqueConstraint(fields=['film_id', 'code'], name='film_country_unique'),
        ]


class FilmCompany(models.Model):
    """A production company of a film; `company_id` is Wikidata's, such as Q159846."""

    film_id = models.CharField(max_length=20)
    company_id = models.CharField(max_length=16, db_index=True)
    name = models.CharField(max_length=200)

    class Meta:
        db_table = 'film_companies'
        constraints = [
            UniqueConstraint(fields=['film_id', 'company_id'], name='film_company_unique'),
        ]


class FilmCredit(models.Model):
    """Someone who made or played in a film, by their IMDb id."""

    film_id = models.CharField(max_length=20)
    person_id = models.CharField(max_length=20, db_index=True)
    job = models.CharField(max_length=30)

    class Meta:
        db_table = 'film_credits'
        constraints = [
            UniqueConstraint(fields=['film_id', 'person_id', 'job'], name='film_credit_unique'),
        ]


class FilmLinks(models.Model):
    """Films to go on with from a film, best first (films/links.py)."""

    film_id = models.CharField(max_length=20, unique=True)
    related = models.JSONField(default=list, blank=True)
    similar = models.JSONField(default=list, blank=True)
    read_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = 'film_links'


class FilmEntry(models.Model):
    class ListType(models.TextChoices):
        TOP_5 = 'top_5', 'Top 5'
        WATCHED = 'watched', 'Watched'
        WATCHLIST = 'watchlist', 'Watchlist'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='film_entries',
    )
    film_id = models.CharField(max_length=64)
    list_type = models.CharField(max_length=16, choices=ListType.choices)
    slot_index = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'film_entries'
        ordering = ['-created_at', '-id']
        constraints = [
            UniqueConstraint(
                fields=['user', 'film_id', 'list_type'],
                name='film_entry_unique_per_list',
            ),
            UniqueConstraint(
                fields=['user', 'slot_index'],
                condition=Q(list_type='top_5'),
                name='film_entry_unique_top5_slot',
            ),
            CheckConstraint(
                condition=~Q(list_type='top_5')
                | Q(slot_index__gte=1, slot_index__lte=TOP5_SIZE),
                name='film_entry_top5_slot_range',
            ),
        ]

    def __str__(self):
        return f'{self.user_id}:{self.list_type}:{self.film_id}'


class ChallengeEnrollment(models.Model):
    """A user who started a watch challenge (see films/challenges.py)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='challenge_enrollments',
    )
    challenge_key = models.CharField(max_length=32)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'challenge_enrollments'
        constraints = [
            UniqueConstraint(
                fields=['user', 'challenge_key'],
                name='challenge_enrollment_unique',
            ),
        ]

    def __str__(self):
        return f'{self.user_id}:{self.challenge_key}'


class Challenge(models.Model):
    """A watch challenge someone made. The curated ones live in
    films/challenges.py; enrollments point at both by key."""

    class Visibility(models.TextChoices):
        PUBLIC = 'public', 'Anyone can find and join it'
        PRIVATE = 'private', 'Only people the owner invited'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='challenges',
    )
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=280, blank=True, default='')
    visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PUBLIC,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'challenges'
        ordering = ['-created_at', '-id']

    @property
    def key(self):
        """How enrollments and addresses name it."""
        return f'c{self.pk}'

    def __str__(self):
        return f'{self.name} ({self.owner_id})'


class ChallengeFilm(models.Model):
    """One film of a challenge, with the title and poster it had when added."""

    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, related_name='films')
    film_id = models.CharField(max_length=20)
    title = models.CharField(max_length=255)
    poster_url = models.CharField(max_length=500, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'challenge_films'
        ordering = ['position', 'id']
        constraints = [
            UniqueConstraint(fields=['challenge', 'film_id'], name='challenge_film_unique'),
        ]


class ChallengeInvite(models.Model):
    """Someone the owner sent a challenge to: they may open a private one."""

    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, related_name='invites')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='challenge_invites',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'challenge_invites'
        constraints = [
            UniqueConstraint(fields=['challenge', 'user'], name='challenge_invite_unique'),
        ]


class ChallengeDare(models.Model):
    """A challenge someone sent a friend, who is reminded of it until they
    finish it or say no."""

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dares_sent',
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dares',
    )
    challenge_key = models.CharField(max_length=40)
    # What the sender saw it called: the server has no name for curated ones.
    title = models.CharField(max_length=80, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    # When the friend last heard of it.
    told_at = models.DateTimeField()

    class Meta:
        db_table = 'challenge_dares'
        constraints = [
            UniqueConstraint(
                fields=['sender', 'recipient', 'challenge_key'], name='challenge_dare_unique',
            ),
        ]


class SourceAnswer(models.Model):
    """What a paid film source answered, so a restart does not ask again."""

    key = models.CharField(max_length=200, unique=True)
    answer = models.JSONField()
    asked_at = models.DateTimeField()

    class Meta:
        db_table = 'source_answers'
