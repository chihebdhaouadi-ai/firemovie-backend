from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .coming import coming_films
from .models import UpcomingFilm

LIST_LIMIT = 20


class UpcomingFilmSerializer(serializers.ModelSerializer):
    poster_url = serializers.SerializerMethodField()

    class Meta:
        model = UpcomingFilm
        fields = ('id', 'title', 'poster_url', 'release_date', 'description')

    def get_poster_url(self, film):
        return self.context['request'].build_absolute_uri(film.poster.url)


# Rows from Watchmode are numbered above the ones staff typed in.
COMING_ID_BASE = 1_000_000


class UpcomingFilmsView(APIView):
    """Films releasing from today on, soonest first: the ones staff published
    and the ones Watchmode knows. `film_id` is null for staff's own."""

    permission_classes = [AllowAny]

    def get(self, request):
        typed = UpcomingFilm.objects.filter(
            published=True,
            release_date__gte=timezone.localdate(),
        )[:LIST_LIMIT]
        rows = [
            {**row, 'film_id': None}
            for row in UpcomingFilmSerializer(
                typed, many=True, context={'request': request},
            ).data
        ]
        titles = {row['title'].casefold() for row in rows}
        rows += [
            {
                'id': COMING_ID_BASE + film.pk,
                'title': film.title,
                'poster_url': film.poster_url,
                'release_date': film.release_date.isoformat(),
                'description': '',
                'film_id': film.film_id,
            }
            for film in coming_films() if film.title.casefold() not in titles
        ]
        rows.sort(key=lambda row: row['release_date'])
        return Response(rows[:LIST_LIMIT])
