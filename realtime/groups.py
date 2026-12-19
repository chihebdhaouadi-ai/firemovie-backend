"""Channel-layer group names and the topics a client may subscribe to.

Every signed-in socket joins its user's group, which carries notifications,
friend and follow requests and the inbox. Comment threads use one group per
object, joined on request with a topic such as ``take:12`` or ``list:3``.
"""

import re

TOPIC_PATTERN = re.compile(r'^(take|list):([1-9][0-9]{0,11})$')


def user_group(user_id):
    return f'user.{int(user_id)}'


def topic_group(topic):
    kind, object_id = parse_topic(topic)
    return f'topic.{kind}.{object_id}'


def parse_topic(topic):
    """Returns ``(kind, id)`` for a valid topic, or raises ``ValueError``."""
    match = TOPIC_PATTERN.match(topic or '') if isinstance(topic, str) else None
    if match is None:
        raise ValueError(f'invalid topic: {topic!r}')
    return match.group(1), int(match.group(2))


def take_topic(take_id):
    return f'take:{int(take_id)}'


def list_topic(list_id):
    return f'list:{int(list_id)}'
