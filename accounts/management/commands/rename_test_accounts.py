"""Gives the four seeded demo accounts their names, cinema handles, bios that
end in "Demo account." and avatars from accounts/seed_avatars/ (three
AI-generated portraits supplied by the project owner, and one original
illustration). Renames the demo group chat too.

Runs once: an account already renamed is left alone, and an avatar is only
set when the account has none.

    python manage.py rename_test_accounts
"""

from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from messaging.models import Conversation

User = get_user_model()

AVATARS = Path(__file__).resolve().parents[2] / 'seed_avatars'

# key: (old username, new username, display name, bio). Keys stay as the
# seed commands use them.
DEMO_ACCOUNTS = {
    'maya': ('test_maya', 'slowcinema_maya', 'Maya',
             'A24, slow cinema and anything with Tilda Swinton. Demo account.'),
    'omar': ('test_omar', 'heat_and_noir', 'Nour',
             'Crime epics, Scorsese, Mann. Will defend Heat forever. Demo account.'),
    'lena': ('test_lena', 'ghibli_lena', 'Lena',
             'Ghibli, animation and big emotional sci-fi. Demo account.'),
    'jules': ('test_jules', 'lateshow_clara', 'Clara',
              'Hot takes, superhero films and late-night rewatches. Demo account.'),
}

# Each account's picture in seed_avatars/.
AVATAR_FILES = {'maya': 'maya.jpg', 'omar': 'omar.jpg', 'lena': 'lena.jpg', 'jules': 'jules.png'}

GROUP_OLD_TITLE = 'Friday movie night (test)'
GROUP_TITLE = 'Friday movie night'
GROUP_DESCRIPTION = 'Picking what we watch on Friday.'


class Command(BaseCommand):
    help = 'Renames the seeded demo accounts and gives them film avatars, once.'

    def handle(self, *args, **options):
        renamed = avatars = 0
        with transaction.atomic():
            for key, (old, new, name, bio) in DEMO_ACCOUNTS.items():
                user = User.objects.filter(username=new).first()
                if user is None:
                    user = User.objects.filter(username=old).first()
                    if user is None:
                        continue
                    user.username = new
                    user.first_name = name
                    user.email = f'{new}@example.com'
                    user.bio = bio
                    user.save(update_fields=['username', 'first_name', 'email', 'bio'])
                    renamed += 1
                if not user.avatar:
                    picture = AVATARS / AVATAR_FILES[key]
                    user.avatar.save(
                        f'{new}{picture.suffix}', ContentFile(picture.read_bytes()), save=True,
                    )
                    avatars += 1
            Conversation.objects.filter(title=GROUP_OLD_TITLE).update(
                title=GROUP_TITLE, description=GROUP_DESCRIPTION,
            )
        self.stdout.write(self.style.SUCCESS(
            f'Demo accounts: {renamed} renamed, {avatars} avatars set.'
        ))
