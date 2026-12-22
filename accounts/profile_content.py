"""Public collections and takes shown on a person's profile."""
from django.db.models import Count

from films.models import Film
from films.services import TOP_5, WATCHED, WATCHLIST, film_ids_for
from movielists import services as list_services
from takes import services as take_services
from takes.models import Tag, Take


def profile_content(user, viewer, request):
    shelves = {}
    for kind in (TOP_5, WATCHED, WATCHLIST):
        ids = film_ids_for(user, kind)
        films = {film.imdb_id: film for film in Film.objects.filter(imdb_id__in=ids)}
        shelves[kind] = [
            {
                'film_id': film_id,
                'title': (films[film_id].title or None) if film_id in films else None,
                'poster_url': films[film_id].poster_url if film_id in films else None,
            }
            for film_id in ids
        ]
    lists = list_services._annotated(
        list_services.MovieList.objects.filter(owner=user), viewer
    )
    takes = list(
        Take.objects.select_related('author', 'person')
        .prefetch_related('votes', 'poll_options', 'poll_votes')
        .filter(author=user, tag=Tag.REVIEW)
        .annotate(comment_total=Count('comments'))
        .order_by('-created_at', '-id')
    )
    return {
        'shelves': shelves,
        'lists': [list_services.list_item(item, viewer, request) for item in lists],
        'takes': take_services._feed_items(takes, viewer),
    }
