# Changelog

All notable changes to the FilmSage backend. Format:
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org).

## [Unreleased]

### Changed
- `related` in `/api/films/<id>/more/` lists the other parts of a film's story only: prequels, sequels and its series, oldest first (#77). Films by the same people can be `similar`. Migration `films.0009` empties the kept lists, which are read again.
- Sign-in ignores capital letters in the email, and sign-up refuses an email that differs only by them.
- Landing page: the logo's name is drawn in wider letters (Unbounded), also in the intro and sharing picture.
- The landing and article pages use the new name, BFilm, and its bee logo.

### Fixed
- The guest limit on film reads works in production: one count per visitor, directly on Render or through the edge Worker, that a forged `X-Forwarded-For` does not reset. The workers share the counts in Redis (`REDIS_URL`) (#62).
- Coming films are read in the background, a few at a time, so no visitor waits and the feed is not starved. At a source's daily limit the reading stops, what is known stays, and it is tried again two hours later (#58).
- Search and suggestions only list films with a cover that loads and a page with data; well-known films fill the gaps, so "fight" finds Fight Club (#56).
- A film id OMDb has nothing on answers 404 `film_not_found` instead of 502 (#56).

### Added
- `/api/films/<id>/more/`: related and similar films (#75), from Wikidata, read in the background on a film's first visit and kept for 60 days. At most 30 films are read a day, to stay within OMDb's quota. Migration `films.0008`.
- Explore feeds take `?country=` and `?company=`, together with `?person=`, which now covers everyone on a film's cast and crew; `/api/takes/explore/choices/` lists the countries and companies with posts (#73). The facts come from Wikidata (CC0, no key), read in the background for films people post about. Migration `films.0007`.
- Posts can be translated into German, Spanish, Brazilian Portuguese, Japanese and Korean too (#70).
- `POST /api/takes/<id>/translate/`: translates a take's title, text, scene, poll options and comments, a few at a time, for one-tap page translation (#68). 120 requests an hour per member.
- Demo batch: film analysis and nested debates on 87 more films from the Top 250.
- `/api/account/users/<id>/activity`: what someone watched, wrote, commented, liked and listed, by date, for their friends and themselves only, with the films both have watched (#64).
- `/api/upcoming/` lists films that are not out yet from Watchmode, with exact dates, covers and each film's id, kept in the database and read again every 5 days (#58). Migration `upcoming.0002`. Films typed in by staff still show.
- `/api/films/popular/friends/`: films popular with your own friends, with how many of them (#58).
- Free translation of posts and comments with Cloudflare Workers AI, through the edge Worker (#66).
  Texts can be as long as the longest take, 1500 characters instead of 400.
- Cloudflare Worker in `edge/` (#60): caches public reads made without a token, answers CORS
  preflights and keeps the Render instance awake.
- Demo batch (#52): 60 longer posts on 12 more films, with threads of 10 to 21 replies between several
  people. `seed_trending_conversations` on a site that already has the batch adds only what is new.
- `DEMO_BATCH=1` (test deployments only, #50): the next deploy removes the four older demo accounts and
  loads fifty labelled demo accounts that debate 144 films, with collections, follows and made-up
  likes. `seed_trending_conversations --remove` takes them out again.
- `remove_demo_accounts`: removes the four older demo accounts. Previews unless `--confirm`.
- Explore takes and lists can be narrowed to a film (`?film=`) or a person (`?person=`) (#48).
- Challenges people make: public or private, with invitations by chat, joining and leaving, members, activity and search (`/api/challenges/`). Migrations `films.0006` and `messaging.0007`.
- Sign in with Google: `POST /api/account/google` verifies a Google ID token
  (`GOOGLE_CLIENT_IDS`). Connecting to an existing account asks for its password once,
  because registered emails are not verified. Migration `accounts.0005`.
- Topics about a person (app #25): `POST /api/takes/topics/` takes `person_id`, and takes carry
  `person`. Topics can also carry a `video`, which may be what they are
  about. Migrations `films.0005`, `takes.0018`.
- Hot takes are no longer a kind of topic: new ones are saved as discussions and old ones are
  listed with them.
- `GET /api/films/suggest`: films and people for what was typed so far. Film search starts with
  the same films, so unfinished words work.
- Guests can read takes, films and public lists without an account (#36); film reads have a
  rate limit for them (`GUEST_FILMS_RATE`). Usernames that are email addresses are shortened
  for guests and refused for new accounts.
- Explore pages (#35): `GET /api/takes/explore/` and `GET /api/movie-lists/explore/` take `before`
  (an id) for older items, and takes also `tag`. Without them the responses are unchanged.
- Realtime updates over WebSockets (`/ws/`, Django Channels + `channels-redis`): notifications,
  friend and follow requests, chat (new messages, edits, deletes, reactions, read state,
  typing) and comment threads / hearts on takes, topics and movie lists. Token auth in the
  first frame; events are sent after commit and REST stays the source of truth (#25).
- Public profile content endpoint for film shelves, lists and takes.
- Watch challenges carry `participants` and `recent_joins` (last 7 days) for the app's Trending filter.
- Supabase Storage support through its S3-compatible endpoint for durable Render uploads;
  signed URLs serve private media, while local development and Heroku Bucketeer remain supported.
- Authenticated `GET /api/movie-lists/explore/`: the 30 newest public lists
  across all users, with viewer-specific like and save state.
- Movie lists: every list now carries `saves`, how many people saved it (not who).
- Authenticated `/api/challenges/` endpoints expose curated watch-challenge progress;
  joining queues unwatched films and completing a challenge unlocks its profile frame
  (`films.0004`).
- Take creation accepts an optional title and the `wizard_express` card skin; take
  shares retain their skin (`takes.0017`).
- `POST /api/social/notifications/<id>/read` marks one of your notifications read.
- Movie list comments take replies (`parent_id`) and an optional photo (`image`,
  multipart; JPEG/PNG/WebP up to 5 MB). Each comment now returns `parent_id`,
  `image_url`, `is_writer` and `is_mine`. Migration `movielists.0003`.

### Changed
- Realtime is off by default (`REALTIME_ENABLED`, #33): no events are sent and Redis is unused.
  Production goes back to gunicorn (WSGI) and the app polls REST; Procfile and Dockerfile use
  gunicorn again.
- Realtime covers notifications, friend requests and the inbox only. The `take:` / `list:`
  topics, comment/heart/vote events, `follow.*` events and the `typing` relay are removed;
  those frames now get `unknown_type` (#31).
- The server runs as ASGI under uvicorn (`config.asgi`, Procfile and Dockerfile) so it can hold
  WebSockets; production needs `REDIS_URL` (#25).
- `PUT /api/movie-lists/<id>/like/` now accepts a heart on your own list.

### Fixed
- Render instance no longer runs out of memory under uvicorn: at most 4 HTTP requests run at once
  per worker (the rest queue), database connections close after each request, plus
  `MALLOC_ARENA_MAX=2` and worker recycling every ~1000 requests (#29).
- Realtime sockets no longer crash after 5 s: the Redis read timeout (redis-py 8 default 5 s)
  now outlasts channels-redis's 5 s blocking wait; `redis` is pinned (#27).
- A friend request notification no longer sends `friend_request_id` once the
  request is answered, so the app stops offering Accept on accepted requests.
- Messaging app (`/api/messaging/`): direct chats between friends, groups and
  private topics, with unread counts.
- `GET /api/takes/friends/stories/`: friends' takes and comments from the last week
  as story groups.
- Project documentation: README, AGENTS.md, CONTRIBUTING.md, `docs/` (architecture, API,
  tech debt).
- GitHub issue and pull request templates; CI runs on pushes and pull requests.
- Movie news source (imdb232) for the articles feed.
- Comment stance, take tags, poll / scene / spoiler takes (migrations 0007 and 0008).

## [0.1.0] — baseline

First tracked state of the API, as published on `main` before this changelog existed.
