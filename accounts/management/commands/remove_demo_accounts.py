"""Removes the four older demo accounts (Maya, Nour, Lena, Clara) and what they made.

Only accounts that are clearly demo accounts are touched: one of the known
usernames, a bio that ends in "Demo account.", an example.com address and no
usable password.

    python manage.py remove_demo_accounts             # preview only, changes nothing
    python manage.py remove_demo_accounts --confirm   # deletes them; back up the database first

Comments and hearts that other people left on demo posts go with those posts. The
preview counts them.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from messaging.models import Conversation, Message
from movielists.models import MovieList, MovieListComment
from takes.models import Take, TakeComment

from .rename_test_accounts import DEMO_ACCOUNTS

User = get_user_model()
USERNAMES = [name for old, new, _name, _bio in DEMO_ACCOUNTS.values() for name in (old, new)]


class Command(BaseCommand):
    help = 'Removes the four older demo accounts. Previews unless --confirm.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm', action='store_true', help='Really delete them.')

    def handle(self, *args, **options):
        named = User.objects.filter(username__in=USERNAMES)
        demo = [
            user for user in named
            if user.bio.endswith('Demo account.') and user.email.endswith('@example.com')
            and not user.has_usable_password() and not user.is_staff
        ]
        ids = [user.pk for user in demo]
        for user in named:
            if user.pk not in ids:
                self.stdout.write(f'Left alone, it does not look like a demo account: {user.username}')
        # Chats where nobody but demo accounts takes part.
        chats = Conversation.objects.filter(memberships__user__in=ids).exclude(
            pk__in=Conversation.objects.filter(memberships__in=self._others(ids)).values('pk'),
        ).distinct()
        chat_ids = list(chats.values_list('pk', flat=True))
        lost = (
            TakeComment.objects.filter(Q(take__author__in=ids) | Q(parent__author__in=ids)).exclude(author__in=ids)
            .distinct().count()
            + MovieListComment.objects.filter(Q(movie_list__owner__in=ids) | Q(parent__author__in=ids))
            .exclude(author__in=ids).distinct().count()
        )
        self.stdout.write(
            f'{len(ids)} demo accounts: {", ".join(user.username for user in demo) or "none"}\n'
            f'{Take.objects.filter(author__in=ids).count()} posts, '
            f'{TakeComment.objects.filter(author__in=ids).count()} comments, '
            f'{MovieList.objects.filter(owner__in=ids).count()} lists, '
            f'{Message.objects.filter(sender__in=ids).count()} messages, {len(chat_ids)} chats between them\n'
            f'{lost} comments by other people would go too, because they are on demo posts or threads\n'
            f'{User.objects.exclude(pk__in=ids).count()} other accounts stay'
        )
        if not options['confirm']:
            self.stdout.write('Preview, nothing was deleted.')
            return
        pictures = [picture for user in demo for picture in (user.avatar, user.cover) if picture]
        with transaction.atomic():
            Conversation.objects.filter(pk__in=chat_ids).delete()
            User.objects.filter(pk__in=ids).delete()
        for picture in pictures:
            picture.delete(save=False)
        self.stdout.write(self.style.SUCCESS('Deleted.'))

    @staticmethod
    def _others(ids):
        from messaging.models import Membership
        return Membership.objects.exclude(user__in=ids)
