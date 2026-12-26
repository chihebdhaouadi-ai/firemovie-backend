import datetime

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.authtoken.models import Token
from takes import reputation

from .errors import ProfileError
from .google import sign_in_with_google, verify_id_token
from .models import User
from .serializers import (
    GoogleLoginSerializer,
    LoginSerializer,
    ProfileUpdateSerializer,
    PublicProfileSerializer,
    RegisterSerializer,
    UserSerializer,
)


@api_view(['POST'])
@permission_classes([AllowAny])
def register_view(request):
    serializer = RegisterSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({
            'message': serializer.errors,
            'feature': 'register',
            'status': 400,
        }, status=status.HTTP_400_BAD_REQUEST)
    user = serializer.save()
    token, _ = Token.objects.get_or_create(user=user)
    return Response({
        'message': 'Account created',
        'feature': 'register',
        'status': 200,
        'token': token.key,
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([AllowAny])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({
            'message': 'wrong',
            'feature': 'login',
            'status': 400,
        }, status=status.HTTP_400_BAD_REQUEST)

    user = serializer.validated_data['user']
    token, _ = Token.objects.get_or_create(user=user)
    return Response({
        'message': 'loged in',
        'feature': 'login',
        'status': 200,
        'token': token.key,
        'user': UserSerializer(user).data,
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([AllowAny])
def google_login_view(request):
    serializer = GoogleLoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    identity = verify_id_token(serializer.validated_data['id_token'])
    user, is_new = sign_in_with_google(identity, serializer.validated_data['password'])
    token, _ = Token.objects.get_or_create(user=user)
    return Response({
        'token': token.key,
        'is_new': is_new,
        'user': UserSerializer(user, context={'request': request}).data,
    })


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def profile_view(request):
    if request.method == 'PATCH':
        serializer = ProfileUpdateSerializer(
            request.user, data=request.data, partial=True,
        )
        serializer.is_valid(raise_exception=True)
        frame = serializer.validated_data.get('equipped_frame')
        if frame is not None:
            if frame not in reputation.FRAME_KEYS:
                raise ProfileError('invalid_frame', 'Pick one of the avatar frames.')
            if not reputation.is_frame_unlocked(request.user, frame):
                raise ProfileError('frame_locked', 'Unlock this frame before equipping it.')
        serializer.save()
    return Response(UserSerializer(request.user, context={'request': request}).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def public_profile_view(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    return Response(PublicProfileSerializer(user, context={'request': request}).data)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def public_profile_content(request, user_id):
    from .profile_content import profile_content

    user = get_object_or_404(User, pk=user_id)
    return Response(profile_content(user, request.user, request))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_activity(request, user_id):
    """What someone did lately, for their friends and themselves only."""
    from .activity import activity, may_see_activity, read_cursor, read_span

    user = get_object_or_404(User, pk=user_id)
    if not may_see_activity(request.user, user):
        raise PermissionDenied('Only friends see this.', code='friends_only')
    query = request.query_params
    if 'from' in query:
        # One day of the calendar; 25 hours when the clocks go back.
        span = read_span(query['from'], query.get('to'), datetime.timedelta(hours=26))
        if span is None:
            raise ValidationError('Bad from or to.')
        return Response(activity(user, request.user, span=span))
    return Response(activity(user, request.user, read_cursor(query.get('before'))))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_activity_calendar(request, user_id):
    """What someone did in a month, in short, for the same people."""
    from .activity import calendar, may_see_activity, read_span

    user = get_object_or_404(User, pk=user_id)
    if not may_see_activity(request.user, user):
        raise PermissionDenied('Only friends see this.', code='friends_only')
    query = request.query_params
    span = read_span(query.get('from'), query.get('to'), datetime.timedelta(days=32))
    if span is None:
        raise ValidationError('Bad from or to.')
    return Response(calendar(user, span))
