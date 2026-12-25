# API reference

Audited 2026-11-16 from `config/urls.py` and each app's `urls.py` / views. Base path:
`/api/`. Unless marked **public**, every endpoint needs `Authorization: Token <key>`
(DRF `TokenAuthentication`, default permission `IsAuthenticated`).

Errors from the new endpoints go through `config/exceptions.py` and look like
`{"code": "<machine_code>", "detail": "<human message>"}`. Legacy endpoints (`/api/film/`,
`/api/review/`, `/api/account/login|register`) return
`{"message": …, "feature": …, "status": …}`.

"App" says whether the Flutter client calls it today.

## Accounts — `/api/account/`

| Method | Path | Auth | App | Purpose |
|---|---|---|---|---|
| POST | `register` | public | yes | Body `{username, email, password}` → `{token, message, status}` |
| POST | `login` | public | yes | Body `{email, password}` → `{token, user, message, status}` |
| POST | `google` | public | yes | Body `{id_token, password?}` → `{token, is_new, user}`. Verifies a Google ID token and signs in, or creates the account. When the email already has a password account, `409 google_password_required`: send the same token with that account's `password` once to connect them (`403 google_wrong_password`). Other errors: `google_token_invalid` (401), `google_email_unverified`, `account_disabled` (403), `google_unavailable` and `google_not_configured` (503) |
| GET, PATCH | `profile` | token | yes | Own profile (`id, username, email, balance, bio, avatar, cover, equipped_frame, …`). PATCH multipart `bio`, `avatar`, `cover`, `equipped_frame` (errors `invalid_frame`, `frame_locked`) |
| GET | `users/<id>` | token | yes | Public profile, including join date, stats and friendship |
| GET | `users/<id>/content` | token | yes | Public film shelves, movie lists and takes |
| GET | `users/<id>/activity` | token | yes | What they did, newest first, 30 at a time: films watched (with feelings), kept for later or put in the top 5, takes, comments, likes and lists. Only for accepted friends who have not blocked each other and for themselves; others get 403 `friends_only`. `next` goes into `?before=` for the page after. `shared` (first page) has the films both watched. Never holds saves, dislikes, poll votes or reports |

## Lists — `/api/lists/` (current)

| Method | Path | App | Purpose |
|---|---|---|---|
| GET | `` | yes | Counts per list |
| GET, POST | `top5/` | yes | Paginated Top 5; POST adds a film to a slot |
| PATCH, DELETE | `top5/<film_id>/` | yes | Move slot / remove |
| GET, POST | `watched/` | yes | Paginated watched list / add |
| DELETE | `watched/<film_id>/` | yes | Remove |
| GET, POST | `watchlist/` | yes | Paginated watchlist / add |
| DELETE | `watchlist/<film_id>/` | yes | Remove |

## Watch challenges — `/api/challenges/`

Two kinds, both named by a key: curated ones (`batman`, `wizarding`, `hunger_games`), which
unlock a profile frame, and the ones people make (`c12`). All of it needs an account.

| Method | Path | App | Purpose |
|---|---|---|---|
| GET | `` | yes | The curated challenges |
| POST | `` | yes | Make one: `name`, `films` (2 to 30: `film_id`, `title`, `poster_url`), optional `description`, `visibility` (`public`, `private`). Whoever makes it takes part |
| GET | `mine/` | yes | Those you made, joined or were invited to |
| GET | `browse/?q=` | yes | Public ones, most joined this week first, without yours. With `q`: every word must be in the name, text, maker or a film; `match` names the film when only that matched |
| GET | `activity/` | yes | What others did in all your challenges |
| GET, PATCH, DELETE | `<key>/` | yes | One challenge; changing and deleting are for its maker |
| POST, DELETE | `<key>/join/` | yes | Join (films not watched go on the watchlist) / leave (they stay there) |
| DELETE | `<key>/invite/` | yes | Turn an invitation down |
| POST | `<key>/share/` | yes | Chat card to friends: `recipient_ids`, `message`, `title` (for curated ones). When its maker sends it, it is also an invitation; only the maker can send a private one |
| GET | `<key>/members/` | yes | Who takes part and how many films each has watched |
| GET | `<key>/activity/` | yes | `joined`, `watched` (since joining) and `finished`, newest first |

A private challenge answers 404 to everyone but its maker, members and people invited.
Progress includes films watched before joining. People who blocked each other do not see
each other here. `participants` and `recent_joins` (last 7 days) come with every challenge.

## Lists — `/api/film/` (legacy, still used by Home)

`get_top_5_movies`, `get_wathced_list_movies`, `get_watch_list_movies`,
`get_popular_friends_list_movies` (GET) and `add_top_5_movies`, `add_watched_movies`,
`add_watchlist_movies`, `delete_top_5_movies`, `delete_wathced_list_movies`,
`delete_watch_list_movies` (POST, body `{imdbid}`). Typos are part of the contract.
Retire after the app moves to `/api/lists/`.

## Catalog — `/api/films/`

| Method | Path | App | Purpose |
|---|---|---|---|
| GET | `suggest?q=&type=` | guests too | Suggestions while typing, best first, up to 8: `{results: [{type: "film", film_id, title, year, poster_url} \| {type: "person", person_id, name, job, photo_url}]}`. `type` (`film` or `person`) keeps one kind. One Watchmode credit per new query, cached for a week; stored films, OMDb and stored people stand in without Watchmode. Only films with a cover that loads, a text and a page are listed (checked once per film, then stored); with fewer than 5 of them OMDb's well-known films join. People without a photo come last. Pictures are IMDb's where we have them (one OMDb call per film not seen before), else TMDB's. People get IMDb's photo (online-movie-database, then imdb232 `autocomplete`; one call for the people not seen before), else a path on this server. Error `query_too_short` |
| GET | `people/photo/<file>` | public | A TMDB portrait through this server, for countries that cannot reach TMDB. Cached by browsers for 30 days |
| GET | `search?q=&page=` | yes | Page 1 starts with the suggested films (unfinished words match, the well-known film comes first). Films without a cover, a text or a page are left out, so a page can hold fewer than 10. Search via RapidAPI online-movie-database, fallback OMDb. Errors `query_too_short`, `movie_source_not_configured`, `movie_source_unavailable` |
| GET | `<film_id>/` | yes | Film detail (cached in the `Film` table) plus `trailer_youtube_id` (Watchmode trailer, else KinoCheck by IMDb id, cached 7 days), `trailer_url`, `cast` (`name`, `role`), `crew` (`name`, `job`) and `watch_providers.available` (`name`, `type` sub/free/tve/rent/buy, `url`, `logo_url`, `price`) from Watchmode, cached 3 days (4 credits per uncached film). Falls back to the RapidAPI lookup for providers when Watchmode has none |
| GET | `<id>/more/` | yes | Films to go on with: `related` (prequels, sequels and the rest of its series, oldest first) and `similar` (shared themes and genres, up to 10), each with `film_id`, `title`, `year`, `poster_url`. `ready` is false while they are read for the first time (Wikidata and OMDb, in the background): ask again in a few seconds |
| GET | `<film_id>/stills/` | yes | Still images |
| GET | `popular/` | yes | Popular this week (by FilmSage activity) |
| GET | `popular/friends/` | yes | Films popular with your friends (watched, watchlist or top 5), the ones most friends share first; `friends` is how many. Not for guests |
| GET | `browse/?page=&year=&provider=&genre=&language=&country=` | yes | Most popular films from Watchmode (posters from OMDb), optionally by release year and/or streaming service (subscription, `STREAMING_COUNTRY`). Same shape as `search`. Errors `invalid_browse_filter`, `movie_source_not_configured` (no `WATCHMODE_API_KEY`) |
| GET | `providers/` | yes | Subscription streaming services in `STREAMING_COUNTRY` (`id`, `name`, `logo_url`) for `browse/?provider=` |
| GET | `genres/` | yes | Film genres (`id`, `name`) for `browse/?genre=` |
| GET | `countries/` | yes | Countries the Watchmode plan covers (`code`, `name`, `flag_url`) for `browse/?country=` (films streaming there) |

## Reading without an account

These answer `GET` without a token; everything else, and every write, returns 401
`not_authenticated`:

- Takes: `explore/`, `explore/choices/`, `top/`, `topics/trending/`, `films/<id>/summary/`, `films/<id>/takes/`,
  `takes/<id>/`, `takes/<id>/comments/`
- Films: all of `/api/films/`. Limited per address to `GUEST_FILMS_RATE` (default `60/min`,
  then 429), since they use paid outside services
- Movie lists: `explore/`, `<id>/`, `<id>/comments/`

The viewer's own fields (`is_mine`, `my_votes`, `my_vote`, `is_saved`, `my_reactions`,
`in_lists`, `liked`, `saved`) are empty or false. Usernames that are email addresses are
shortened to the part before the `@`; new accounts can't choose one.

## Takes — `/api/takes/`

| Method | Path | App | Purpose |
|---|---|---|---|
| GET | `films/<film_id>/summary/` | yes | Reaction counts per feeling, `total` people, `my_reactions` (pick order; `my_reaction` = first, for older clients), most felt, positive percentages (people, by their leaning) |
| PUT | `films/<film_id>/reaction/` | yes | Set own feelings: `{"reactions": [...]}` up to 3, replaces the set, `[]` clears; older `{"reaction": x|null}` still works. Error `invalid_reaction` |
| GET, POST | `films/<film_id>/takes/` | yes | List / create takes on a film (body up to 1500 characters; optional title up to 120; `author_frame` is the author's equipped frame). Each take has `reaction` (the first feeling, stored on the take) and `author_reactions` (the author's current feelings, up to 3, pick order). Optional `skin` (`normal` default, `electric_thunder`, `wizard_express`) sets the card background others see. Optional `spoiler` (bool, default false) tells apps to blur the take until the reader taps |
| GET | `films/<film_id>/friends/` | yes | Friends' activity on a film (one row per feeling; `user` includes `equipped_frame`) |
| POST | `topics/` | yes | Create a discussion, question, poll or scene. Needs a `body` (≤ 280) and a `film_id`, a `person_id` (IMDb `nm…`), a `video` (multipart; MP4, MOV or WebM up to 50 MB) or an `image`; polls stand on their own, scenes need a film. Optional `title` (the app always asks for one). `hot_take` from older apps is saved as a discussion, and `tag=discussion` lists include old hot takes. Every take carries `person` (`{person_id, name, job, photo_url}` or null) and `video_url`. Errors `topic_needs_subject`, `one_subject`, `one_attachment`, `invalid_video`, `video_too_large`, `person_not_found` |
| GET | `topics/trending/` | yes | Trending topics |
| GET | `top/?tag=` | yes | Top 100 takes of all time by replies (x2) and votes, optionally one tag (`review`, `question`, `discussion`, `hot_take`, `poll`, `scene`). Error `invalid_tag` |
| GET | `explore/?before=&tag=&film=&person=&country=&company=` | yes | Explore feed: the 30 newest takes. `film` (`tt…`) keeps posts on that film; `person` (`nm…`) keeps topics about them and posts on films they worked on in any job (credits from Wikidata, IMDb's known-for films, and directors of films stored here); `country` (`JP`) and `company` (`Q…`) keep posts on films from there. Several of these have to match all; with a country or company, topics about the person are left out. `before` (a take id, usually the last one shown) returns the 30 older than it; `tag` keeps one kind (as on `top/`, error `invalid_tag`). Both optional |
| GET | `explore/choices/?lang=` | yes | What the Explore feeds can be narrowed to: `countries` (`code`, `name` in `lang`) and `companies` (`company_id`, `name`), each with `posts`, how many posts and lists it leaves; most first, only those with any |
| GET | `friends/takes/` | yes | Takes by friends |
| GET | `friends/stories/` | yes | Friends' takes and comments from the last 7 days as story groups: `[{user, latest_at, items: [{kind: take\|comment, id, take_id, tag, body, spoiler, film, created_at}]}]`, newest friend first, items oldest first (max 10 per friend) |
| GET | `me/takes/` | yes | Own takes |
| GET, PATCH, DELETE | `takes/<id>/` | yes | One take shaped like a feed item (with `film`). Author only: `PATCH {"body", "skin"?, "spoiler"?}` edits (sets `edited: true`; topics stay ≤ 280), `DELETE` removes. Error `not_owner` (403) |
| POST | `takes/<id>/report/` | yes | Report a take: `{"reason": "spam"|"harassment"|"hate"|"spoiler"|"other", "details"?}`. 201 first time, 200 when updating your report. Error `own_take` |
| POST | `takes/<id>/share/` | yes | Send a take to friends: `{"recipient_ids": [...], "message"?}` (≤ 20). Each gets a `take_shared` notification. Error `not_friends` |
| PUT | `takes/<id>/votes/<kind>/` | yes | `{"active": bool}`. Reviews take one of `up` / `draw` / `down`; questions and discussions take one of `like` / `dislike`. Voting again with another kind replaces the reader's vote. A top-level review comment with stance `changed_my_mind` also votes `up`, and `disagree_but_fair` votes `draw` |
| GET, POST | `takes/<id>/comments/` | yes | Comments (threaded via `parent`, with `stance`). `@username` tags a friend, who gets a `take_mention` notification |
| POST | `takes/<id>/poll/` | yes | Vote in a poll |
| PUT | `comments/<id>/votes/<kind>/` | yes | Vote on a comment |
| GET | `leaderboard/` | yes | Reputation leaderboard |
| POST | `translate/` | yes | Translate up to 1500 characters. OpenRouter if it has a key, else Cloudflare Workers AI, which only works through the edge Worker: straight to Django the answer is 503 `translation_unavailable`. 429 `too_many_translations` over 200 new ones a day for one member |
| POST | `<id>/translate/` | yes | Translate parts of a take's page. Body `{"target_language": "fr", "keys": ["title", "body", "scene", "option:3", "comment:12"]}`, 24 keys at most. Answers `{"parts": {key: {"text", "source_language"}}}`; parts that failed or are not on that page are missing. 120 requests an hour per member. Without an OpenRouter key Django answers 503 `translation_unavailable` with the `texts`, and the edge Worker translates them; each new text counts toward the 200 a day |

## Social — `/api/social/`

| Method | Path | App | Purpose |
|---|---|---|---|
| GET | `users/search?q=` | yes | Find users |
| GET | `me/connections` | yes | Friends and pending requests |
| POST | `friend-requests` | yes | Send a request |
| POST | `friend-requests/<id>/accept`, `/decline`, `/cancel` | yes | Respond |
| POST | `movie-suggestions` | yes | Suggest a film to one or more friends |
| GET | `notifications` | yes | Newest first (max 50), with `unread_count`. Each item: `id`, `kind`, `actor`, `read`, `created_at`. `friend_request` carries `friend_request_id` only while the request is still pending (null once answered). `movie_suggestion` carries `suggestion`; `take_shared` / `take_mention` carry `take` (`id`, `film_id`, `tag`, `body`, `spoiler`), `comment_id` and `message` |
| POST | `notifications/read` | yes | Mark all read |
| POST | `notifications/<id>/read` | yes | Mark one read (opening it). 404 if it isn't yours |

### How notifications are made

| Kind | Created when | For |
|---|---|---|
| `friend_request` | A request is sent. Deleted with the request on decline or cancel | The receiver |
| `friend_accepted` | A request is accepted | The sender |
| `movie_suggestion` | A film is suggested | Each friend picked |
| `take_shared` | A take is shared (it also lands in the chat as a card) | Each friend picked |
| `take_mention` | A comment tags a friend with `@username` (not strangers, not yourself) | Each friend tagged |

Notifications are stored rows only: there is no push or websocket. The app reads
them when Home loads and after the notifications screen closes. Deleting a take
deletes its notifications. `social/test_notification_flow.py` walks every path.

## Movie lists — `/api/movie-lists/`

Lists of films people make and post ("Best heist films"). Friends see them,
heart, save, share and comment on them.

| Method | Path | App | Purpose |
|---|---|---|---|
| GET, POST | `` | yes | Your lists; create `{name, films: [{film_id, title, poster_url?}]}` (1–50 films) |
| GET | `friends/` | yes | Friends' lists |
| GET | `explore/?before=&film=&person=&country=&company=` | yes | 30 most recent public lists from all users; `film`, `person`, `country` and `company` as on takes: lists with such a film in them; `before` (a list id) returns the 30 older than it |
| GET | `saved/` | yes | Lists you saved, newest save first |
| GET, PATCH, DELETE | `<id>/` | yes | One list with its films; the owner renames, replaces films or deletes |
| PUT | `<id>/like/` | yes | `{active}` — a heart, your own list included |
| PUT | `<id>/save/` | yes | `{active}` — keep someone else's list (`own_list` for yours) |
| POST | `<id>/share/` | yes | `{recipient_ids, message?}` — posts the list into each friend's chat as a card |
| GET, POST | `<id>/comments/` | yes | Comments, oldest first. POST `{body?, parent_id?}` as JSON, or multipart with `image` (JPEG/PNG/WebP ≤ 5 MB); body or photo required. Each comment: `author`, `body`, `parent_id`, `image_url`, `is_writer` (the list's owner), `is_mine`, `created_at`. Error `invalid_parent` |

## Messaging — `/api/messaging/`

Chats between friends: `direct` (one-to-one), `group`, and `topic` (a private
group around a subject). Only friends can be messaged or added. Clients poll
for new messages; there is no push yet.

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `conversations/` | yes | The user's chats, most recently active first: `[{id, kind, title, members, last_message, unread, updated_at}]`. A direct chat's `title` is the other person's username |
| POST | `conversations/` | yes | `{kind: "direct", user_id}` opens (or reuses) the chat with a friend. `{kind: "group"\|"topic", title, member_ids}` creates one. Errors `not_friends`, `title_required`, `self_chat` |
| GET | `conversations/<id>/messages/?after=<message id>` | yes | Oldest first; the newest 100, or only those after `after`. Marks the chat read. 404 for non-members |
| POST | `conversations/<id>/messages/` | yes | `{body}` (max 2000). Error `empty_message` |

## Realtime — `/ws/` (WebSocket)

> **Off in production (2026-12-20, #33).** The server runs WSGI under gunicorn and
> `REALTIME_ENABLED` is unset, so no events are sent and the app polls REST. To turn it back
> on: set `REALTIME_ENABLED=true` and `REDIS_URL`, serve `config.asgi` with uvicorn, and build
> the app with `--dart-define=REALTIME_ENABLED=true`.

One socket per signed-in app, for **notifications and the inbox only**. Comments, hearts,
votes, typing and follows are REST only (#31). REST stays the source of truth: events say
*what changed* (ids and counts) and the app re-fetches it. Events are sent only after the
write commits. If the socket is down, the app keeps polling REST.

**Connect** to `wss://<host>/ws/` (`ws://` locally). Send the DRF token as the first frame,
within 10 seconds; it never goes in the URL:

```json
{"type": "auth", "token": "<token>"}
```

Answer: `{"type": "ready", "user": <id>}`. A missing or bad token closes the socket with code
`4401` (`{"type": "error", "code": "invalid_token" | "not_authenticated"}`); silence closes it
with `4408`. After `ready` the only client frame is `{"type": "ping"}` (answer
`{"type": "pong"}`); anything else gets `{"type": "error", "code": "unknown_type"}`.

**Events**: `{"type": "event", "event": "<name>", "topic": "user", "data": {…}}`, sent to the
user's own sockets.

| Event | `data` | Sent to |
|---|---|---|
| `notification.created` | `id, kind, actor, unread_count` | the recipient |
| `notification.read` | `unread_count` | the reader (other devices) |
| `friend_request.created` / `.accepted` / `.removed` | `id, sender, receiver` | both people |
| `message.created` | `conversation, message, sender` | every member |
| `message.updated` | `conversation, message, sender` (+ `edited`, `deleted`): edits, deletes, reactions, poll votes, pins | every member |
| `conversation.updated` | `conversation` (+ `left`): members, title, photo, votes, own settings | members concerned |
| `conversation.read` | `conversation` | the reader only |

The app should debounce re-fetches: one write can send several events (deleting a message
also removes its reactions).

## Content

| Method | Path | Auth | App | Purpose |
|---|---|---|---|---|
| GET | `/api/articles/` | public | yes | Published staff articles plus imdb232 movie news (cached 30 min) |
| GET | `/api/upcoming/` | public | yes | Films not out yet, soonest first (20 at most): published ones typed in by staff (`film_id` null) and ones from Watchmode. Fields `id`, `title`, `poster_url`, `release_date`, `description`, `film_id` |
| GET | `/api/review/get_review` | public | no (legacy) | Old reviews |
| POST | `/api/review/add_review` | token | no (legacy) | Old reviews |
| GET | `/articles/<slug>/`, `/articles/<slug>/body/` | public | web | Article HTML pages |
| GET | `/`, `/join/` | public | web | Landing page |

## Called by the app but missing here

| Path | Called from |
|---|---|
| `/api/debates/invites/`, `/api/debates/<id>/`, `/api/debates/<id>/questions/` | `lib/features/debate/data/api_debate_repository.dart` |
| Points / balance endpoint | `FakePointsGateway` placeholder in the app |
