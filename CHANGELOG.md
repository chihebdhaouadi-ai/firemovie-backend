# Changelog

All notable changes to the FilmSage backend. Format:
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow
[Semantic Versioning](https://semver.org).

## [Unreleased]

### Changed
- The landing and article pages use the new name, BFilm, and its bee logo.

### Added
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
- `PUT /api/movie-lists/<id>/like/` now accepts a heart on your own list.

### Fixed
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
