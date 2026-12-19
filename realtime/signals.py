"""Turns committed writes into realtime events.

Model signals cover every write path of a model (views, services, admin,
cascades), so the services stay unchanged. Writes done with
``QuerySet.update()`` send no signal; those that matter (marking
notifications read) push explicitly from their view.

Event names, by group:

``user`` (the user's own group)
    notification.created, notification.read, friend_request.created,
    friend_request.accepted, friend_request.removed, follow.created,
    follow.removed, message.created, message.updated, conversation.updated,
    conversation.read, typing (relayed by the consumer)

``take:<id>`` and ``list:<id>``
    comment.created, comment.updated, comment.deleted, comment.voted,
    take.updated, take.deleted, take.voted, list.updated, list.deleted,
    list.liked
"""

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from messaging.models import Ballot, Conversation, GroupVote, Membership, Message
from messaging.models import PollVote as MessagePollVote
from messaging.models import Reaction as MessageReaction
from movielists.models import MovieList, MovieListComment, MovieListLike
from social.models import Follow, FriendRequest, Notification
from takes.models import PollVote as TakePollVote
from takes.models import Take, TakeComment, TakeCommentVote, TakeVote

from .events import push_to_topic, push_to_users
from .groups import list_topic, take_topic


def unread_notifications(user_id):
    return Notification.objects.filter(recipient_id=user_id, read=False).count()


def push_notification_read(user_id):
    """For writes done with ``update()``: the user's other devices clear their badge."""
    push_to_users([user_id], 'notification.read', {'unread_count': unread_notifications(user_id)})


# --- Notifications, friends and follows ------------------------------------


@receiver(post_save, sender=Notification, dispatch_uid='realtime_notification_saved')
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
def friend_request_saved(sender, instance, created, **kwargs):
    data = {'id': instance.pk, 'sender': instance.sender_id, 'receiver': instance.receiver_id}
    if created:
        push_to_users([instance.receiver_id, instance.sender_id], 'friend_request.created', data)
    elif instance.status == FriendRequest.Status.ACCEPTED:
        push_to_users([instance.sender_id, instance.receiver_id], 'friend_request.accepted', data)


@receiver(post_delete, sender=FriendRequest, dispatch_uid='realtime_friend_request_deleted')
def friend_request_deleted(sender, instance, **kwargs):
    push_to_users([instance.sender_id, instance.receiver_id], 'friend_request.removed', {
        'id': instance.pk, 'sender': instance.sender_id, 'receiver': instance.receiver_id,
    })


@receiver(post_save, sender=Follow, dispatch_uid='realtime_follow_saved')
def follow_saved(sender, instance, created, **kwargs):
    if created:
        push_to_users([instance.following_id, instance.follower_id], 'follow.created', {
            'follower': instance.follower_id, 'following': instance.following_id,
        })


@receiver(post_delete, sender=Follow, dispatch_uid='realtime_follow_deleted')
def follow_deleted(sender, instance, **kwargs):
    push_to_users([instance.following_id, instance.follower_id], 'follow.removed', {
        'follower': instance.follower_id, 'following': instance.following_id,
    })


# --- Inbox ------------------------------------------------------------------


def _members(conversation_id):
    return list(
        Membership.objects.filter(conversation_id=conversation_id).values_list('user_id', flat=True)
    )


@receiver(post_save, sender=Message, dispatch_uid='realtime_message_saved')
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
def message_detail_changed(sender, instance, **kwargs):
    _message_changed(instance.message_id)


# Fields that only change when the member reads the chat. Those saves go to the
# reader alone (their other devices update the badge); sending them to the
# other members would make two open chats refresh each other forever.
READ_FIELDS = frozenset({'last_read_at', 'marked_unread'})


@receiver(post_save, sender=Membership, dispatch_uid='realtime_membership_saved')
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
def membership_deleted(sender, instance, **kwargs):
    push_to_users(
        [instance.user_id, *_members(instance.conversation_id)],
        'conversation.updated',
        {'conversation': instance.conversation_id, 'left': instance.user_id},
    )


@receiver(post_save, sender=Conversation, dispatch_uid='realtime_conversation_saved')
def conversation_saved(sender, instance, created, **kwargs):
    if not created:
        push_to_users(_members(instance.pk), 'conversation.updated', {'conversation': instance.pk})


@receiver(post_save, sender=GroupVote, dispatch_uid='realtime_group_vote_saved')
@receiver(post_delete, sender=GroupVote, dispatch_uid='realtime_group_vote_deleted')
def group_vote_changed(sender, instance, **kwargs):
    push_to_users(_members(instance.conversation_id), 'conversation.updated', {
        'conversation': instance.conversation_id,
    })


@receiver(post_save, sender=Ballot, dispatch_uid='realtime_ballot_saved')
def ballot_saved(sender, instance, **kwargs):
    conversation_id = GroupVote.objects.filter(pk=instance.vote_id).values_list(
        'conversation_id', flat=True,
    ).first()
    if conversation_id is not None:
        push_to_users(_members(conversation_id), 'conversation.updated', {
            'conversation': conversation_id,
        })


# --- Takes and topics -------------------------------------------------------


@receiver(post_save, sender=TakeComment, dispatch_uid='realtime_take_comment_saved')
def take_comment_saved(sender, instance, created, **kwargs):
    push_to_topic(take_topic(instance.take_id), 'comment.created' if created else 'comment.updated', {
        'take': instance.take_id,
        'comment': instance.pk,
        'parent': instance.parent_id,
        'author': instance.author_id,
    })


@receiver(post_delete, sender=TakeComment, dispatch_uid='realtime_take_comment_deleted')
def take_comment_deleted(sender, instance, **kwargs):
    push_to_topic(take_topic(instance.take_id), 'comment.deleted', {
        'take': instance.take_id, 'comment': instance.pk, 'parent': instance.parent_id,
    })


@receiver(post_save, sender=TakeCommentVote, dispatch_uid='realtime_take_comment_vote_saved')
@receiver(post_delete, sender=TakeCommentVote, dispatch_uid='realtime_take_comment_vote_deleted')
def take_comment_voted(sender, instance, **kwargs):
    take_id = TakeComment.objects.filter(pk=instance.comment_id).values_list('take_id', flat=True).first()
    if take_id is not None:
        push_to_topic(take_topic(take_id), 'comment.voted', {
            'take': take_id, 'comment': instance.comment_id,
        })


@receiver(post_save, sender=TakeVote, dispatch_uid='realtime_take_vote_saved')
@receiver(post_delete, sender=TakeVote, dispatch_uid='realtime_take_vote_deleted')
def take_voted(sender, instance, **kwargs):
    push_to_topic(take_topic(instance.take_id), 'take.voted', {
        'take': instance.take_id, 'kind': instance.kind,
    })


@receiver(post_save, sender=TakePollVote, dispatch_uid='realtime_take_poll_saved')
@receiver(post_delete, sender=TakePollVote, dispatch_uid='realtime_take_poll_deleted')
def take_poll_voted(sender, instance, **kwargs):
    push_to_topic(take_topic(instance.take_id), 'take.voted', {'take': instance.take_id, 'kind': 'poll'})


@receiver(post_save, sender=Take, dispatch_uid='realtime_take_saved')
def take_saved(sender, instance, created, **kwargs):
    if not created:
        push_to_topic(take_topic(instance.pk), 'take.updated', {'take': instance.pk})


@receiver(post_delete, sender=Take, dispatch_uid='realtime_take_deleted')
def take_deleted(sender, instance, **kwargs):
    push_to_topic(take_topic(instance.pk), 'take.deleted', {'take': instance.pk})


# --- Movie lists ------------------------------------------------------------


@receiver(post_save, sender=MovieListComment, dispatch_uid='realtime_list_comment_saved')
def list_comment_saved(sender, instance, created, **kwargs):
    push_to_topic(list_topic(instance.movie_list_id), 'comment.created' if created else 'comment.updated', {
        'list': instance.movie_list_id,
        'comment': instance.pk,
        'parent': instance.parent_id,
        'author': instance.author_id,
    })


@receiver(post_delete, sender=MovieListComment, dispatch_uid='realtime_list_comment_deleted')
def list_comment_deleted(sender, instance, **kwargs):
    push_to_topic(list_topic(instance.movie_list_id), 'comment.deleted', {
        'list': instance.movie_list_id, 'comment': instance.pk, 'parent': instance.parent_id,
    })


@receiver(post_save, sender=MovieListLike, dispatch_uid='realtime_list_like_saved')
@receiver(post_delete, sender=MovieListLike, dispatch_uid='realtime_list_like_deleted')
def list_liked(sender, instance, **kwargs):
    push_to_topic(list_topic(instance.movie_list_id), 'list.liked', {
        'list': instance.movie_list_id,
        'likes': MovieListLike.objects.filter(movie_list_id=instance.movie_list_id).count(),
    })


@receiver(post_save, sender=MovieList, dispatch_uid='realtime_list_saved')
def list_saved(sender, instance, created, **kwargs):
    if not created:
        push_to_topic(list_topic(instance.pk), 'list.updated', {'list': instance.pk})


@receiver(post_delete, sender=MovieList, dispatch_uid='realtime_list_deleted')
def list_deleted(sender, instance, **kwargs):
    push_to_topic(list_topic(instance.pk), 'list.deleted', {'list': instance.pk})
