from .models import Film
from .movie_source import (
    IMDB_ID_PATTERN,
    FilmNotFound,
    MovieSourceNotConfigured,
    MovieSourceUnavailable,
    fetch_film_detail,
    watch_providers,
)
from .sagas import KNOWN
from .trailers import trailer_youtube_id
from .watchmode import title_extras

STORED_FIELDS = ('title', 'year', 'overview', 'runtime', 'genres', 'director', 'poster_url', 'rating')


def stored_film(film_id):
    film = Film.objects.filter(imdb_id=film_id).first()
    if film is None:
        detail = fetch_film_detail(film_id)
        film, _ = Film.objects.update_or_create(
            imdb_id=film_id,
            defaults={
                **{field: detail[field] for field in STORED_FIELDS},
                'rated': detail.get('rated', ''),
            },
        )
    return film


def _rated(film):
    """Films kept before ratings were are asked about once, when opened."""
    if film.rated is None:
        try:
            film.rated = fetch_film_detail(film.imdb_id).get('rated', '')
        except FilmNotFound:
            film.rated = ''
        except (MovieSourceNotConfigured, MovieSourceUnavailable):
            return None
        Film.objects.filter(pk=film.pk).update(rated=film.rated)
    return film.rated or None


def films_at_hand(film_ids):
    """The films of a list by id, without asking the movie source: joining a
    saga puts dozens on a list at once. Those of a saga nobody has opened yet
    come with their title and poster only, and are not saved."""
    films = {
        film_id: Film(imdb_id=film_id, title=KNOWN[film_id][0], poster_url=KNOWN[film_id][1])
        for film_id in film_ids if film_id in KNOWN
    }
    films.update(Film.objects.in_bulk(film_ids, field_name='imdb_id'))
    return films


def try_stored_film(film_id):
    if not IMDB_ID_PATTERN.fullmatch(film_id or ''):
        return None
    try:
        return stored_film(film_id)
    except (FilmNotFound, MovieSourceNotConfigured, MovieSourceUnavailable):
        return None


EMPTY_EXTRAS = {'backdrop_url': None, 'trailer_url': None, 'cast': [], 'crew': [], 'sources': None}


def film_backdrop_stills(film_id):
    """Stills fallback: the Watchmode backdrop, when there is one."""
    backdrop = _extras(film_id).get('backdrop_url')
    return {'film_id': film_id, 'stills': [backdrop] if backdrop else []}


def _extras(film_id):
    # Extras are nice to have; the film page still opens without them.
    try:
        return title_extras(film_id)
    except (FilmNotFound, MovieSourceNotConfigured, MovieSourceUnavailable):
        return EMPTY_EXTRAS


def film_detail(film_id):
    film = stored_film(film_id)
    extras = _extras(film_id)
    sources = extras['sources']
    video_id = trailer_youtube_id(film_id, extras['trailer_url'])
    return {
        'film_id': film.imdb_id,
        **{field: getattr(film, field) for field in STORED_FIELDS},
        'rated': _rated(film),
        # The app plays this in its own player; trailer_url is the plain link.
        'trailer_youtube_id': video_id,
        'backdrop_url': extras.get('backdrop_url'),
        'trailer_url': (
            f'https://www.youtube.com/watch?v={video_id}' if video_id else extras['trailer_url']
        ),
        'cast': extras['cast'],
        'crew': extras['crew'],
        # Watchmode first; the older RapidAPI lookup only when Watchmode has nothing.
        'watch_providers': (
            {'link': None, 'available': sources} if sources else watch_providers(film_id)
        ),
    }
