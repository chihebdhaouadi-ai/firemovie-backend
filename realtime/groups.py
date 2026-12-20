"""Channel-layer group names.

Every signed-in socket joins its user's group, which carries notifications,
friend requests and the inbox.
"""


def user_group(user_id):
    return f'user.{int(user_id)}'
