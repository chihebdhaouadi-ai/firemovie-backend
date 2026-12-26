from django.urls import path, re_path

from . import catalog_views, photos

urlpatterns = [
    path('search', catalog_views.FilmSearchView.as_view(), name='film_search'),
    path('suggest', catalog_views.SuggestView.as_view(), name='film_suggest'),
    re_path(
        r'^people/photo/(?P<name>[A-Za-z0-9]{10,64}\.(?:jpg|png))$',
        photos.person_photo,
        name='person_photo',
    ),
    path('browse/', catalog_views.BrowseFilmsView.as_view(), name='film_browse'),
    path('providers/', catalog_views.StreamingProvidersView.as_view(), name='film_providers'),
    path('genres/', catalog_views.FilmGenresView.as_view(), name='film_genres'),
    path('countries/', catalog_views.StreamingCountriesView.as_view(), name='film_countries'),
    path('popular/', catalog_views.PopularThisWeekView.as_view(), name='film_popular_this_week'),
    path('popular/friends/', catalog_views.PopularWithFriendsView.as_view(), name='film_popular_friends'),
    re_path(
        r'^(?P<film_id>tt\d{1,10})/$',
        catalog_views.FilmDetailView.as_view(),
        name='film_detail',
    ),
    re_path(
        r'^(?P<film_id>tt\d{1,10})/stills/$',
        catalog_views.FilmStillsView.as_view(),
        name='film_stills',
    ),
    re_path(
        r'^(?P<film_id>tt\d{1,10})/more/$',
        catalog_views.FilmsLikeView.as_view(),
        name='films_like',
    ),
    re_path(
        r'^people/(?P<person_id>nm\d{1,10})/$',
        catalog_views.PersonDetailView.as_view(),
        name='person_detail',
    ),
    re_path(
        r'^people/(?P<watchmode_id>\d{1,10})/$',
        catalog_views.WatchmodePersonDetailView.as_view(),
        name='watchmode_person_detail',
    ),
]
