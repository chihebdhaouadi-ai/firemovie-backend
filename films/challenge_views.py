from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import challenges
from .models import Challenge
from .movie_source import IMDB_ID_PATTERN


class FilmSerializer(serializers.Serializer):
    film_id = serializers.CharField(max_length=20)
    title = serializers.CharField(max_length=255)
    poster_url = serializers.URLField(
        max_length=500, required=False, allow_blank=True, allow_null=True,
    )

    def validate_film_id(self, value):
        if IMDB_ID_PATTERN.fullmatch(value) is None:
            raise serializers.ValidationError('Not an IMDb id.')
        return value


class ChallengeBodySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    description = serializers.CharField(max_length=280, required=False, allow_blank=True)
    visibility = serializers.ChoiceField(choices=Challenge.Visibility.choices, required=False)
    films = FilmSerializer(many=True)

    def validate_films(self, films):
        unique = list({film['film_id']: film for film in films}.values())
        if len(unique) < challenges.MIN_FILMS:
            raise serializers.ValidationError(f'Add at least {challenges.MIN_FILMS} films.')
        if len(unique) > challenges.MAX_FILMS:
            raise serializers.ValidationError(f'A challenge holds {challenges.MAX_FILMS} films.')
        return unique


class ShareSerializer(serializers.Serializer):
    recipient_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=20,
    )
    message = serializers.CharField(max_length=280, required=False, allow_blank=True, default='')
    # What the sender sees a curated challenge called.
    title = serializers.CharField(max_length=80, required=False, allow_blank=True, default='')


class ChallengeCollectionView(APIView):
    """The curated challenges; POST makes one of your own."""

    def get(self, request):
        return Response({'data': challenges.all_challenges(request.user, request)})

    def post(self, request):
        body = ChallengeBodySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        made = challenges.create(request.user, **body.validated_data)
        return Response(
            challenges.challenge_payload(request.user, made.key, request),
            status=status.HTTP_201_CREATED,
        )


class MyChallengesView(APIView):
    def get(self, request):
        return Response({'data': challenges.my_challenges(request.user, request)})


class BrowseChallengesView(APIView):
    def get(self, request):
        query = request.query_params.get('q', '')[:80]
        return Response({'data': challenges.browse(request.user, query, request)})


class MyChallengeActivityView(APIView):
    def get(self, request):
        return Response({'data': challenges.activity(request.user, request=request)})


class ChallengeItemView(APIView):
    def get(self, request, key):
        return Response(challenges.challenge_payload(request.user, key, request))

    def patch(self, request, key):
        body = ChallengeBodySerializer(data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        challenges.update(request.user, key, body.validated_data)
        return Response(challenges.challenge_payload(request.user, key, request))

    def delete(self, request, key):
        challenges.delete(request.user, key)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChallengeJoinView(APIView):
    def post(self, request, key):
        challenges.join(request.user, key)
        return Response(challenges.challenge_payload(request.user, key, request))

    def delete(self, request, key):
        challenges.leave(request.user, key)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChallengeInviteView(APIView):
    """DELETE turns an invitation down."""

    def delete(self, request, key):
        challenges.decline(request.user, key)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChallengeShareView(APIView):
    def post(self, request, key):
        body = ShareSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        sent = challenges.share(request.user, key, request=request, **body.validated_data)
        return Response({'sent': sent}, status=status.HTTP_201_CREATED)


class ChallengeMembersView(APIView):
    def get(self, request, key):
        return Response({'data': challenges.members(request.user, key, request)})


class ChallengeActivityView(APIView):
    def get(self, request, key):
        return Response({'data': challenges.activity(request.user, key, request)})
