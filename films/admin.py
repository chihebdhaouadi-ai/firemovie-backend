from django.contrib import admin

from .models import Challenge, ChallengeFilm


class ChallengeFilmInline(admin.TabularInline):
    model = ChallengeFilm
    extra = 0


@admin.register(Challenge)
class ChallengeAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'visibility', 'created_at')
    list_filter = ('visibility',)
    search_fields = ('name', 'owner__username')
    inlines = [ChallengeFilmInline]
