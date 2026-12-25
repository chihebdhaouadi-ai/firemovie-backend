from django.db import migrations


def forget(apps, schema_editor):
    """What counts as related has changed; pages read their films again."""
    apps.get_model('films', 'FilmLinks').objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [('films', '0008_film_links')]

    operations = [migrations.RunPython(forget, migrations.RunPython.noop)]
