import os
import shutil
import tempfile
from io import StringIO
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts import apps as accounts_apps
from accounts.management.commands import seed_trending_conversations as seed
from takes.models import Take, TakeComment

User = get_user_model()


class DemoBatchTests(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media)
        settings = override_settings(MEDIA_ROOT=media)
        settings.enable()
        self.addCleanup(settings.disable)
        for name in ('try_stored_film', 'fetch_film_detail'):
            source = patch.object(seed, name, **(
                {'return_value': None} if name == 'try_stored_film' else {'side_effect': seed.MovieSourceUnavailable}
            ))
            source.start()
            self.addCleanup(source.stop)

    def demo(self, username='slowcinema_maya'):
        user = User(username=username, email=f'{username}@example.com', bio='Slow. Demo account.')
        user.set_unusable_password()
        user.save()
        return user

    def deploy(self, **env):
        with patch.dict(os.environ, env):
            accounts_apps._seed_test_accounts(apps.get_app_config('accounts'))

    def test_the_batch_replaces_the_older_accounts_and_keeps_people(self):
        demo = self.demo()
        person = User.objects.create_user('person', 'person@example.org', 'a-test-pass-1')
        Take.objects.create(author=demo, film_id='tt1', body='Demo')
        real = Take.objects.create(author=person, film_id='tt1', body='Real')
        # Both flags are set on the hosted service.
        self.deploy(DEMO_BATCH='1', SEED_TEST_ACCOUNTS='1')
        self.deploy(DEMO_BATCH='1', SEED_TEST_ACCOUNTS='1')
        self.assertFalse(User.objects.filter(pk=demo.pk).exists())
        self.assertFalse(User.objects.filter(username='ghibli_lena').exists())
        self.assertTrue(Take.objects.filter(pk=real.pk).exists())
        self.assertEqual(User.objects.count(), len(seed.ACCOUNTS) + 1)
        self.assertEqual(Take.objects.count(), len(seed.POSTS) + 1)

    def test_a_failure_does_not_stop_the_site(self):
        with patch.object(seed.Command, 'handle', side_effect=RuntimeError), self.assertLogs('accounts.apps'):
            self.deploy(DEMO_BATCH='1')

    def test_nothing_happens_without_the_flag(self):
        self.deploy(DEMO_BATCH='', SEED_TEST_ACCOUNTS='')
        self.assertFalse(User.objects.exists())

    def test_cleanup_previews_then_deletes_only_demo_accounts(self):
        demo, person = self.demo(), User.objects.create_user('person', 'person@example.org', 'a-test-pass-1')
        # Has a demo username, but somebody can sign in to it.
        lookalike = User.objects.create_user('ghibli_lena', 'lena@example.org', 'a-test-pass-1')
        post = Take.objects.create(author=demo, film_id='tt1', body='Demo')
        TakeComment.objects.create(take=post, author=person, body='Hello')
        out = StringIO()
        call_command('remove_demo_accounts', stdout=out)
        self.assertIn('1 comments by other people would go too', out.getvalue())
        self.assertEqual(User.objects.count(), 3)
        call_command('remove_demo_accounts', confirm=True, stdout=out)
        self.assertEqual(set(User.objects.all()), {person, lookalike})
