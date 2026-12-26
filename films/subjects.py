"""What a feed can be narrowed to: one film, or the films of a person, a country
or a production company."""

import re

from django.db.models import Q
from rest_framework.exceptions import APIException, ValidationError

from . import facts
from .models import Film, Person
from .movie_source import IMDB_ID_PATTERN
from .people import PERSON_ID_PATTERN, person_detail

COUNTRY_PATTERN = re.compile(r'[A-Z]{2}')
COMPANY_ID_PATTERN = re.compile(r'Q\d{1,14}')


class Subject:
    """The films that count, and the person when it is about one."""

    def __init__(self, film_ids, person_id=None):
        self.film_ids = film_ids
        self.person_id = person_id


def _films_of(person_id):
    """Films they made or played in, as far as is known: their credits on the
    films talked about here, what IMDb knows them for, and the films here that
    name them as director.

    Only people the suggestions have shown are looked up at IMDb, so made-up
    ids cannot use up its quota."""
    films = facts.films_with(person_id)
    person = Person.objects.filter(imdb_id=person_id).first()
    if person is None:
        return films
    films.update(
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


def _param(request, name, pattern, meaning):
    value = request.query_params.get(name) or ''
    if value and pattern.fullmatch(value) is None:
        raise ValidationError({name: f'Not a {meaning}.'}, code=f'invalid_{name}')
    return value


def subject_param(request):
    """What the query narrows a feed to: `?film=`, `?person=`, `?country=` and
    `?company=`. Films have to match all that are there. None without any."""
    film_id = _param(request, 'film', IMDB_ID_PATTERN, 'film id')
    person_id = _param(request, 'person', PERSON_ID_PATTERN, 'person id')
    country = _param(request, 'country', COUNTRY_PATTERN, 'country code')
    company_id = _param(request, 'company', COMPANY_ID_PATTERN, 'company id')
    if film_id:
        # A film is as narrow as it gets.
        return Subject({film_id})
    if not (person_id or country or company_id):
        return None
    facts.keep_up()
    matches = []
    if person_id:
        matches.append(_films_of(person_id))
    if country:
        matches.append(facts.films_from(country))
    if company_id:
        matches.append(facts.films_by(company_id))
    # A topic about someone belongs to no country and no company.
    alone = not (country or company_id)
    return Subject(set.intersection(*matches), person_id if person_id and alone else None)
