"""Turns committed writes into realtime events, for notifications and the inbox.

Model signals cover every write path of a model (views, services, admin,
cascades), so the services stay unchanged. Writes done with
``QuerySet.update()`` send no signal; those that matter (marking
notifications read) push explicitly from their view.

Every event goes to the user's own group (topic ``user``):
    notification.created, notification.read, friend_request.created,
    friend_request.accepted, friend_request.removed, message.created,
    message.updated, conversation.updated, conversation.read

Comments, hearts, votes, typing and follows are REST only (#31).
"""

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from messaging.models import Ballot, Conversation, GroupVote, Membership, Message
from messaging.models import PollVote as MessagePollVote
from messaging.models import Reaction as MessageReaction
from social.models import FriendRequest, Notification

from .events import push_to_users, realtime_only


def unread_notifications(user_id):
    return Notification.objects.filter(recipient_id=user_id, read=False).count()


@realtime_only
def push_notification_read(user_id):
    """For writes done with ``update()``: the user's other devices clear their badge."""
    push_to_users([user_id], 'notification.read', {'unread_count': unread_notifications(user_id)})


# --- Notifications and friend requests --------------------------------------


@receiver(post_save, sender=Notification, dispatch_uid='realtime_notification_saved')
@realtime_only
def notification_saved(sender, instance, created, **kwargs):
    if created:
        push_to_users([instance.recipient_id], 'notification.created', {
            'id': instance.pk,
            'kind': instance.kind,
            'actor': instance.actor_id,
            'unread_count': unread_notifications(instance.recipient_id),
        })
    else:
        push_notification_read(instance.recipient_id)


@receiver(post_save, sender=FriendRequest, dispatch_uid='realtime_friend_request_saved')
@realtime_only
def friend_request_saved(sender, instance, created, **kwargs):
    data = {'id': instance.pk, 'sender': instance.sender_id, 'receiver': instance.receiver_id}
    if created:
        push_to_users([instance.receiver_id, instance.sender_id], 'friend_request.created', data)
    elif instance.status == FriendRequest.Status.ACCEPTED:
        push_to_users([instance.sender_id, instance.receiver_id], 'friend_request.accepted', data)


@receiver(post_delete, sender=FriendRequest, dispatch_uid='realtime_friend_request_deleted')
@realtime_only
def friend_request_deleted(sender, instance, **kwargs):
    push_to_users([instance.sender_id, instance.receiver_id], 'friend_request.removed', {
        'id': instance.pk, 'sender': instance.sender_id, 'receiver': instance.receiver_id,
    })


# --- Inbox ------------------------------------------------------------------


def _members(conversation_id):
    return list(
        Membership.objects.filter(conversation_id=conversation_id).values_list('user_id', flat=True)
    )


@receiver(post_save, sender=Message, dispatch_uid='realtime_message_saved')
@realtime_only
def message_saved(sender, instance, created, **kwargs):
    data = {
        'conversation': instance.conversation_id,
        'message': instance.pk,
        'sender': instance.sender_id,
    }
    if created:
        push_to_users(_members(instance.conversation_id), 'message.created', data)
    else:
        data.update(edited=instance.edited_at is not None, deleted=instance.deleted)
        push_to_users(_members(instance.conversation_id), 'message.updated', data)


@receiver(post_delete, sender=Message, dispatch_uid='realtime_message_deleted')
@realtime_only
def message_deleted(sender, instance, **kwargs):
    push_to_users(_members(instance.conversation_id), 'message.updated', {
        'conversation': instance.conversation_id,
        'message': instance.pk,
        'sender': instance.sender_id,
        'deleted': True,
    })


def _message_changed(message_id):
    row = Message.objects.filter(pk=message_id).values('conversation_id', 'sender_id').first()
    if row is None:
        return
    push_to_users(_members(row['conversation_id']), 'message.updated', {
        'conversation': row['conversation_id'], 'message': message_id, 'sender': row['sender_id'],
    })


@receiver(post_save, sender=MessageReaction, dispatch_uid='realtime_message_reaction_saved')
@receiver(post_delete, sender=MessageReaction, dispatch_uid='realtime_message_reaction_deleted')
@receiver(post_save, sender=MessagePollVote, dispatch_uid='realtime_message_poll_saved')
@receiver(post_delete, sender=MessagePollVote, dispatch_uid='realtime_message_poll_deleted')
@realtime_only
def message_detail_changed(sender, instance, **kwargs):
    _message_changed(instance.message_id)


# Fields that only change when the member reads the chat. Those saves go to the
# reader alone (their other devices update the badge); sending them to the
# other members would make two open chats refresh each other forever.
READ_FIELDS = frozenset({'last_read_at', 'marked_unread'})


@receiver(post_save, sender=Membership, dispatch_uid='realtime_membership_saved')
@realtime_only
def membership_saved(sender, instance, created, update_fields=None, **kwargs):
    data = {'conversation': instance.conversation_id}
    if created:
        push_to_users(_members(instance.conversation_id), 'conversation.updated', data)
    elif update_fields is not None and set(update_fields) <= READ_FIELDS:
        push_to_users([instance.user_id], 'conversation.read', data)
    else:
        # Mute, pin, clear history, hide: the member's own settings.
        push_to_users([instance.user_id], 'conversation.updated', data)


@receiver(post_delete, sender=Membership, dispatch_uid='realtime_membership_deleted')
@realtime_only
def membership_deleted(sender, instance, **kwargs):
    push_to_users(
        [instance.user_id, *_members(instance.conversation_id)],
        'conversation.updated',
        {'conversation': instance.conversation_id, 'left': instance.user_id},
    )


@receiver(post_save, sender=Conversation, dispatch_uid='realtime_conversation_saved')
@realtime_only
def conversation_saved(sender, instance, created, **kwargs):
    if not created:
        push_to_users(_members(instance.pk), 'conversation.updated', {'conversation': instance.pk})


@receiver(post_save, sender=GroupVote, dispatch_uid='realtime_group_vote_saved')
@receiver(post_delete, sender=GroupVote, dispatch_uid='realtime_group_vote_deleted')
@realtime_only
def group_vote_changed(sender, instance, **kwargs):
    push_to_users(_members(instance.conversation_id), 'conversation.updated', {
        'conversation': instance.conversation_id,
    })


@receiver(post_save, sender=Ballot, dispatch_uid='realtime_ballot_saved')
@realtime_only
def ballot_saved(sender, instance, **kwargs):
    conversation_id = GroupVote.objects.filter(pk=instance.vote_id).values_list(
        'conversation_id', flat=True,
    ).first()
    if conversation_id is not None:
        push_to_users(_members(conversation_id), 'conversation.updated', {
            'conversation': conversation_id,
        })
