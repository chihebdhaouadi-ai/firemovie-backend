# Backend architecture

Audited 2026-11-16 on branch `feature/find-film`. Update when apps, models, integrations or
settings change.

## Django apps

| App | Responsibility |
|---|---|
| `config` | Settings, root URLs, unified API exception handler, WSGI/ASGI |
| `accounts` | Custom `User` (balance, bio, avatar, cover, equipped_frame), register/login/profile, admin with progression |
| `films` | `Film` cache of external metadata, `FilmEntry` lists (top5, watched, watchlist), watch challenges and enrollment, catalog search/detail/stills/popular via `movie_source.py`; legacy `/api/film/` endpoints |
| `takes` | Reactions, takes (review, discussion, question, poll, scene, spoiler), votes, polls, threaded comments with stance, comment votes, reputation (`reputation.py`: XP, levels, badges, frames), leaderboard, translation (`translation.py`) |
| `social` | Follows, friend requests, movie suggestions, notifications |
| `articles` | Staff-written articles (admin) and imdb232 movie news (`news_source.py`), API list and HTML pages |
| `upcoming` | Staff-entered upcoming films (admin) |
| `reviews` | Legacy reviews, not used by the current app |
| `landing` | Marketing landing page and `/join/` redirect to the web app |
| `realtime` | Django Channels WebSocket endpoint `/ws/` (token auth, one group per user) and model signals that broadcast notification and inbox events after commit |

## Data model

```
User ─┬─< FilmEntry (film_id, list_type, slot_index)        unique per user/list/film, slot per user
      ├─< FilmReaction (film_id, reaction)                   unique per user/film
      ├─< ChallengeEnrollment (challenge_key)                unique per user/challenge
      ├─< Take (film_id, title, reaction, tag, body, skin, image, spoiler, scene, timecode)
      │      ├─< TakeVote (kind)            unique per user/take
      │      ├─< PollOption ─< PollVote     one vote per user/take
      │      └─< TakeComment (body, stance, parent → TakeComment)
      │             └─< TakeCommentVote     unique per user/comment
      ├─< Follow (follower, following)
      ├─< FriendRequest (sender, receiver, status)
      ├─< MovieSuggestion (sender, recipient, film_* snapshot, comment)
      ├─< Notification (recipient, actor, kind, friend_request?, suggestion?, read)
      └─< Review (legacy)
Person (imdb_id, name, job, photo_url, photo_checked): people suggested or written about; Take.person points here
Film (imdb_id, title, year, overview, runtime, genres, director, poster_url, rating, fetched_at)
Article (title, slug, cover, body, published, published_at)
UpcomingFilm (title, poster, release_date, description, published)
```

Films are referenced by IMDb id string (`tt…`), not by foreign key, so lists and takes work
before a film is cached.

## Authentication and authorization

- DRF `TokenAuthentication`; tokens are created on register/login and never expire.
- Default permission `IsAuthenticated`. Public (`AllowAny`): register, login,
  `/api/articles/`, `/api/upcoming/`, legacy `get_review`.
- Ownership checks live in the views/services (users only change their own lists, votes,
  comments, profile).
- Django admin for staff content and user progression.

## External integrations

| Service | Used for | Setting | Code |
|---|---|---|---|
| RapidAPI online-movie-database | Search, details, where to watch, stills | `RAPIDAPI_KEY` | `films/movie_source.py` |
| OMDb | Detail fallback | `OMDB_API_KEY` | `films/movie_source.py` |
| RapidAPI imdb232 | Movie news feed | `IMDB232_RAPIDAPI_KEY` | `articles/news_source.py` |
| OpenRouter | Translation of takes and comments | `OPENROUTER_API_KEY`, `OPENROUTER_TRANSLATE_MODEL` | `takes/translation.py` |
| Heroku Postgres | Database | `DATABASE_URL` | `dj_database_url` |
| Supabase Storage (S3-compatible) | Render user-uploaded media | `SUPABASE_STORAGE_BUCKET`, `SUPABASE_S3_*` | `django-storages` |
| Bucketeer (S3) | Heroku uploaded media | `BUCKETEER_*` | `django-storages` |

On Render, a private Supabase Storage bucket is accessed through its S3-compatible
endpoint. Django issues signed read URLs; keep the S3 credentials in Render environment
variables and never in the Flutter app. If Supabase settings are partially configured,
Django fails fast instead of silently falling back to Render's ephemeral filesystem.

All outbound calls use `urllib` with timeouts and are cached in Django's cache.

**Reddit:** there is no Reddit integration or synchronization in this codebase.

## Realtime (WebSockets)

- **Off by default (#33).** `REALTIME_ENABLED` (env, default false) gates every broadcast and
  signal handler (`realtime.events.realtime_only`), and the Redis layer is used only when it is
  on. Production runs WSGI under gunicorn again (uvicorn ran the 512 MB instance out of
  memory). Everything below applies when it is turned on.
- Served over ASGI: `uvicorn config.asgi:application --workers 2` (Procfile, Dockerfile).
  `config/asgi.py` routes HTTP to Django and `/ws/` to `realtime.consumers.RealtimeConsumer`.
  Sync views still run as before (one at a time per worker, like the old gunicorn sync workers).
- Memory on the 512 MB Render instance (#29): Django's ASGI handler gives every request its
  own thread, so a burst from the app ran dozens of views at once, each with its own database
  connection, and the instance was OOM-killed. `realtime.http_limit.HttpConcurrencyLimit`
  (wired in `config/asgi.py`) lets at most `HTTP_CONCURRENCY` (default 4) HTTP requests run
  per worker; the rest wait. WebSockets are not limited. `DB_CONN_MAX_AGE` defaults to 0
  because a kept-open connection on a per-request thread is never reused. In addition Render sets `MALLOC_ARENA_MAX=2`, and uvicorn's env options
  (`UVICORN_LIMIT_MAX_REQUESTS=1000`, `UVICORN_LIMIT_MAX_REQUESTS_JITTER=200`,
  `UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN=10`) recycle each worker after about 1000 requests;
  uvicorn's supervisor starts a fresh one and clients reconnect.
- Channel layer: `channels_redis` when `REDIS_URL` is set (required in production so both
  workers share groups); the in-memory layer otherwise and always in tests.
- Scope (#31): notifications, friend requests and the inbox only. Comments, hearts, votes,
  typing and follows are REST only. One group per user, `user.<id>`, joined after auth.
- `realtime/signals.py` listens to `post_save` / `post_delete` of the social and messaging
  models and calls `realtime/events.py`, which sends in
  `transaction.on_commit`. Channel-layer errors are logged and never fail the write.
  `QuerySet.update()` sends no signal: `social.views` pushes `notification.read` itself.
- Events carry ids and counts only; the app re-fetches through REST. Protocol in `docs/api.md`.

## Guest limit

`GuestFilmThrottle` (`config/guests.py`) allows guests `GUEST_FILMS_RATE` film reads per visitor (#62).

- **Who the visitor is.** Not DRF's default, the whole `X-Forwarded-For`: it changes per request on
  Render and a visitor can start it. On Render (`BEHIND_CLOUDFLARE`) it is `CF-Connecting-IP`, which
  Cloudflare sets. Every Worker calls from `2a06:98c0:3600::103`; only when `CF-Worker` is also our
  zone (`EDGE_WORKER_ZONE`) is the first `X-Forwarded-For` address used, which our Worker sets.
  Other Workers share one count. Elsewhere it is the connection's address, so behind another
  proxy all guests would share one count.
- **IPv6** addresses in the same /64 are one visitor.
- **Shared counts.** The `guest_limits` cache is Redis when `REDIS_URL` is set, so all workers share
  it. If Redis fails, each process counts for itself and logs a warning.
- If the Worker moves to another domain, change `EDGE_WORKER_ZONE`, or its visitors share one count.
## Edge Worker (Cloudflare)

`edge/` is a Cloudflare Worker, `bfilm-api`, in front of the API at
`https://bfilm-api.chiheb-dhaouadi.workers.dev`. Release builds of the app use it (#60).

- **Two parts.** The gateway sees every request and is never cached. `PublicReads` is cached, and
  only gets GETs without a token, cookie or range, on the routes in `edge/src/policy.ts`.
  Everything else goes straight to Django with its token.
- **How long.** Posts and lists 1 minute, shelves, search and news 10 minutes, film and person pages
  1 hour, genres, services and countries 1 day, photos 30 days. An old copy may be served once
  more while a new one is fetched, or while Django is down. Only 200 answers in JSON or images are kept.
- **A new guest-readable endpoint** is not cached until it is added to `policy.ts`. Add one only if
  every guest gets the same answer.
- **Guest limits.** The Worker sets `X-Forwarded-For` to the visitor's address for `GuestFilmThrottle`.
- **CORS.** Preflights are answered at the edge. A new custom request header must be added to
  `PREFLIGHT_HEADERS`.
- **Translation** (#66, `edge/src/translate.ts`). `translate/` goes to Django first, which checks the
  member and the text. Without an OpenRouter key Django answers 503 `translation_unavailable`, and the
  Worker then translates with Workers AI (Gemma 4 26B). Translations are cached for 30 days and
  shared, keyed by a hash of text and language. `TranslationQuota`, a Durable Object, lets each member
  ask for 200 new ones a day. For "Translate all" (`<id>/translate/`, #68) Django sends the page's
  words with the 503, and the Worker translates them six at a time. The free allowance is 10,000 neurons a day, about
  4,000 short posts; past it the answer is 502 `translation_failed` until 00:00 UTC, never a bill.
- **Keep awake.** A cron calls `/join/` (no database) every 10 minutes, except 02:00 to 04:59 UTC,
  which leaves room in Render's 750 free hours a month. In that pause Render may sleep.
- Admin and the landing page are redirected to Render. WebSockets (`/ws/`) do not go through the Worker.

## Background work

None. There is no Celery, cron, scheduler or management command. External data is fetched
on request and cached in `LocMemCache` (per process; with 2 uvicorn workers each has its
own cache).

## Security review (2026-11-16)

| Finding | Severity | Notes |
|---|---|---|
| No rate limiting on login, register, translate | High | Brute force; translate spends paid OpenRouter credit |
| `DJANGO_DEBUG` defaults to `True` when unset | High | A misconfigured deploy runs in debug; production must set it |
| Tokens never expire, no logout/revoke endpoint | Medium | |
| `CORS_ALLOW_ALL_ORIGINS = True` | Low | Token auth (no cookies) limits the impact |
| `ALLOWED_HOSTS='*'` in debug | Low | Debug only |
| Login loops over every user with the email | Low | Email is not unique on `User` |
| Upload validation (avatar, cover, take images) | Check | Confirm size and content-type limits |
| Leaked client token in the Flutter repo history | High | Rotate token `2aa9f4…` in admin |

`manage.py check --deploy` with debug settings reports the 6 expected debug warnings; run it
with production variables before releasing.
