from django.urls import path

from . import challenge_views as views

urlpatterns = [
    path('', views.ChallengeCollectionView.as_view(), name='challenges'),
    # Before the keys: no challenge is called like these.
    path('mine/', views.MyChallengesView.as_view(), name='challenges_mine'),
    path('browse/', views.BrowseChallengesView.as_view(), name='challenges_browse'),
    path('activity/', views.MyChallengeActivityView.as_view(), name='challenges_activity'),
    path('<slug:key>/', views.ChallengeItemView.as_view(), name='challenge_item'),
    path('<slug:key>/join/', views.ChallengeJoinView.as_view(), name='challenge_join'),
    path('<slug:key>/invite/', views.ChallengeInviteView.as_view(), name='challenge_invite'),
    path('<slug:key>/share/', views.ChallengeShareView.as_view(), name='challenge_share'),
    path('<slug:key>/members/', views.ChallengeMembersView.as_view(), name='challenge_members'),
    path('<slug:key>/activity/', views.ChallengeActivityView.as_view(), name='challenge_activity'),
]
