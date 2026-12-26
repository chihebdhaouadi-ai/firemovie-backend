from django.core.validators import FileExtensionValidator
from django.db import models


class UpcomingFilm(models.Model):
    """A film that is not out yet, added by staff in the Django admin.

    The app shows the poster on the home page. Tapping it tells the user the
    film is not out yet and when it releases.
    """

    title = models.CharField(max_length=200)
    poster = models.FileField(
        upload_to='upcoming/posters/',
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])],
        help_text='Poster shown on the home page.',
    )
    release_date = models.DateField()
    description = models.TextField(blank=True)
    published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['release_date', 'id']

    def __str__(self):
        return f'{self.title} ({self.release_date})'


class ComingFilm(models.Model):
    """A film Watchmode says is not out yet, kept so the list is there at once
    after a restart. Refreshed by `upcoming.coming`; staff do not edit it."""

    film_id = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=300)
    poster_url = models.CharField(max_length=500)
    release_date = models.DateField()
    # When the whole list was last read; the same on every row.
    checked_at = models.DateTimeField()

    class Meta:
        ordering = ['release_date', 'id']

    def __str__(self):
        return f'{self.title} ({self.release_date})'
