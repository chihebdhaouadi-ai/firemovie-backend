"""What a feed can be narrowed to: one film, or one person who makes films."""

from django.db.models import Q
from rest_framework.exceptions import APIException, ValidationError

from .models import Film, Person
from .movie_source import IMDB_ID_PATTERN
from .people import PERSON_ID_PATTERN, person_detail


class Subject:
    """The films that count, and the person when it is about one."""

    def __init__(self, film_ids, person_id=None):
        self.film_ids = film_ids
        self.person_id = person_id


def _films_of(person_id):
    """Films they made or played in, as far as is known: what IMDb knows them
    for, and the films here that name them as director.

    Only people the suggestions have shown are looked up at IMDb, so made-up
    ids cannot use up its quota."""
    person = Person.objects.filter(imdb_id=person_id).first()
    if person is None:
        return set()
    films = set(
        # Several directors are kept as one text.
        Film.objects.filter(
            Q(director__iexact=person.name)
            | Q(director__istartswith=f'{person.name},')
            | Q(director__iendswith=f', {person.name}')
            | Q(director__icontains=f', {person.name},')
        ).values_list('imdb_id', flat=True)
    )
    try:
        films.update(film['film_id'] for film in person_detail(person_id)['known_for'])
    except APIException:
        # The feed still has topics about them and what is known here.
        pass
    return films


def subject_param(request):
    """The film in `?film=` or the person in `?person=`; None without either."""
    film_id = request.query_params.get('film') or ''
    person_id = request.query_params.get('person') or ''
    if film_id:
        if IMDB_ID_PATTERN.fullmatch(film_id) is None:
            raise ValidationError({'film': 'Not a film id.'}, code='invalid_film')
        return Subject({film_id})
    if person_id:
        if PERSON_ID_PATTERN.fullmatch(person_id) is None:
            raise ValidationError({'person': 'Not a person id.'}, code='invalid_person')
        return Subject(_films_of(person_id), person_id)
    return None
