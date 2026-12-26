from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .catalog import films_at_hand, try_stored_film
from .errors import ListRuleError
from .serializers import AddFilmSerializer
from .services import (
    TOP_5,
    WATCHED,
    WATCHLIST,
    add_top5,
    add_watched,
    add_watchlist,
    film_ids_for,
    popular_watched,
    remove_entry,
)


def _legacy_film_id(request):
    raw = request.data.get('imdbid')
    if not raw:
        return None, Response(
            {'status': 400, 'message': 'imdbid required'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    serializer = AddFilmSerializer(data={'film_id': raw})
    if not serializer.is_valid():
        return None, Response(
            {'status': 400, 'message': 'imdbid invalid'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return serializer.validated_data['film_id'], None


def _legacy_list_item(film_id, films):
    film = films.get(film_id) or try_stored_film(film_id)
    return {
        'imdp_id': film_id,
        'title': (film.title or None) if film else None,
        'poster_url': film.poster_url if film else None,
    }


def _legacy_list(user, list_type):
    ids = list(film_ids_for(user, list_type))
    films = films_at_hand(ids)
    return Response({'data': [_legacy_list_item(film_id, films) for film_id in ids], 'status': 200})


def _legacy_add(request, add):
    film_id, error = _legacy_film_id(request)
    if error is not None:
        return error
    try:
        add(request.user, film_id)
    except ListRuleError as exc:
        return Response(
            {'status': exc.status_code, 'message': exc.detail},
            status=exc.status_code,
        )
    return Response({'status': 200, 'message': 'MOVIE ADD IT'})


def _legacy_delete(request, list_type):
    film_id, error = _legacy_film_id(request)
    if error is not None:
        return error
    try:
        remove_entry(request.user, list_type, film_id)
    except ListRuleError:
        pass
    return Response({'status': 200, 'message': 'MOVIE REMOVED'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_top_5_movies(request):
    return _legacy_list(request.user, TOP_5)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_watched_movies(request):
    return _legacy_list(request.user, WATCHED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_watchlist_movies(request):
    return _legacy_list(request.user, WATCHLIST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_popular_movies(request):
    rows = list(popular_watched(20))
    films = films_at_hand([row['film_id'] for row in rows])
    popular = [{**_legacy_list_item(row['film_id'], films), 'count': row['count']} for row in rows]
    return Response({'data': popular, 'status': 200})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_top_5(request):
    return _legacy_add(request, add_top5)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_watched_movies(request):
    return _legacy_add(request, add_watched)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_watchlist_movies(request):
    return _legacy_add(request, add_watchlist)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def delete_top_5(request):
    return _legacy_delete(request, TOP_5)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def delete_watched(request):
    return _legacy_delete(request, WATCHED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def delete_watchlist(request):
    return _legacy_delete(request, WATCHLIST)
