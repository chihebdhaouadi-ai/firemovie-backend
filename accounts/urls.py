from django.urls import path
from . import views

urlpatterns = [
    path('login', views.login_view, name='login'),
    path('google', views.google_login_view, name='google_login'),
    path('register', views.register_view, name='register'),
    path('profile', views.profile_view, name='profile'),
    path('users/<int:user_id>/content', views.public_profile_content, name='public_profile_content'),
    path('users/<int:user_id>/activity', views.user_activity, name='user_activity'),
    path('users/<int:user_id>/activity/calendar', views.user_activity_calendar, name='user_activity_calendar'),
    path('users/<int:user_id>', views.public_profile_view, name='public_profile'),
]