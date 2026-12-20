import os

from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _seed_test_accounts(sender, **kwargs):
    """With SEED_TEST_ACCOUNTS=1, the start command's migrate also seeds the
    test accounts and their debates (once each; both commands do nothing
    if their content is already there). For hosts
    without a shell, such as Render's free plan."""
    if os.environ.get('SEED_TEST_ACCOUNTS') != '1':
        return
    from django.core.management import call_command

    call_command('seed_test_accounts')
    call_command('seed_test_conversations')


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'

    def ready(self):
        post_migrate.connect(_seed_test_accounts, sender=self)
