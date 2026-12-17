from django.urls import path

from . import challenge_views

urlpatterns = [
    path('', challenge_views.ChallengeCollectionView.as_view(), name='challenges'),
    path('<slug:key>/', challenge_views.ChallengeItemView.as_view(), name='challenge_item'),
    path('<slug:key>/join/', challenge_views.ChallengeJoinView.as_view(), name='challenge_join'),
]
