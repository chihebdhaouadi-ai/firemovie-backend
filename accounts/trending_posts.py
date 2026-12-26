"""Reads accounts/trending_posts_text/*.txt, where most of the demo posts are.

Their subjects come from debates people really have about these films, but every
line is written for the app. The files name nobody: speakers are given here, the
same way each time.

    @ film key
    T feeling | title | body          a take
    Q | title | body                  a question; D is a discussion
    P | question | option / option    a poll. A ! after Q, D or P marks spoilers
    - comment > answer > answer + somebody else

In a thread the writer of the post and the person who commented answer each
other in turn. + is somebody new joining in, and ~ is yet another person answering
them; the next > is then the one who joined in.

In files whose name starts with z_, every answer hangs under the line it answers;
in the others all answers hang under the comment.
"""

import random
import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / 'trending_posts_text'
TAGS = {'T': 'review', 'Q': 'question', 'D': 'discussion', 'P': 'poll'}


def read_posts(usernames, taken_reviews):
    """The posts as dicts. `taken_reviews` holds (film, username) pairs that
    already have a take, because everybody writes one take per film at most."""
    rng = random.Random(2026)
    taken = set(taken_reviews)
    posts, film = [], None
    for path in sorted(FOLDER.glob('*.txt')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.startswith('@ '):
                film = line[2:].strip()
            elif line.startswith('- '):
                posts[-1]['threads'].append(_thread(line[2:], posts[-1]['author'], usernames, rng))
            elif line.strip():
                posts.append({**_post(line, film, usernames, taken, rng), 'nested': path.name.startswith('z_')})
    return posts


def _post(line, film, usernames, taken, rng):
    head, title, text = [part.strip() for part in line.split(' | ')]
    tag = TAGS[head[0]]
    free = [name for name in usernames if tag != 'review' or (film, name) not in taken]
    author = rng.choice(free)
    if tag == 'review':
        taken.add((film, author))
    poll = tag == 'poll'
    return {
        'tag': tag, 'film': film, 'author': author, 'title': '' if poll else title,
        'body': title if poll else text, 'spoiler': head.endswith('!'),
        'reaction': head.split()[1] if tag == 'review' else None,
        'options': [option.strip() for option in text.split(' / ')] if poll else [],
        'threads': [],
    }


def _thread(line, author, usernames, rng):
    parts = re.split(r' ([>+~]) ', line.strip())
    opener = rng.choice([name for name in usernames if name != author])
    thread, turn, joined = [(opener, parts[0])], [author, opener], {author, opener}
    guest = second = None
    previous = ''

    def newcomer():
        name = rng.choice([name for name in usernames if name not in joined])
        joined.add(name)
        return name

    for sign, said in zip(parts[1::2], parts[2::2]):
        if sign == '+':
            name = guest = newcomer()
        elif sign == '~':
            name = second = second or newcomer()
        elif previous == '~' and guest:
            name = guest
        else:
            name = turn[0]
            turn.reverse()
        thread.append((name, said.strip()))
        previous = sign
    return thread
