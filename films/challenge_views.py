from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import challenges


class ChallengeCollectionView(APIView):
    def get(self, request):
        return Response({'data': challenges.all_challenges(request.user)})


class ChallengeItemView(APIView):
    def get(self, request, key):
        return Response(challenges.challenge_payload(request.user, key))


class ChallengeJoinView(APIView):
    def post(self, request, key):
        return Response(challenges.join(request.user, key), status=status.HTTP_200_OK)
