/** Which reads are the same for everyone without an account, and for how long. */

const MINUTE = 60;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** What people write: short, so a deleted or edited post leaves quickly. */
const COMMUNITY = `public, max-age=${MINUTE}, stale-while-revalidate=${MINUTE}, stale-if-error=${HOUR}`;
/** Film data from outside services, which changes rarely. */
const FILMS = `public, max-age=${HOUR}, stale-while-revalidate=${DAY}, stale-if-error=${DAY}`;
const SHELVES = `public, max-age=${10 * MINUTE}, stale-while-revalidate=${HOUR}, stale-if-error=${DAY}`;
const CHOICES = `public, max-age=${DAY}, stale-while-revalidate=${DAY}, stale-if-error=${DAY}`;
const PHOTOS = `public, max-age=${30 * DAY}, immutable`;

const RULES: ReadonlyArray<readonly [RegExp, string]> = [
  [/^\/api\/takes\/(explore|top|topics\/trending)\/$/, COMMUNITY],
  [/^\/api\/takes\/films\/[^/]+\/(summary|takes)\/$/, COMMUNITY],
  [/^\/api\/takes\/takes\/\d+\/$/, COMMUNITY],
  [/^\/api\/movie-lists\/explore\/$/, COMMUNITY],
  [/^\/api\/movie-lists\/\d+\/(comments\/)?$/, COMMUNITY],
  [/^\/api\/films\/(popular|browse)\/$/, SHELVES],
  [/^\/api\/films\/(search|suggest)$/, SHELVES],
  [/^\/api\/(articles|upcoming)\/$/, SHELVES],
  [/^\/api\/films\/(genres|providers|countries)\/$/, CHOICES],
  [/^\/api\/films\/tt\d{1,10}\/(stills\/)?$/, FILMS],
  [/^\/api\/films\/people\/(nm)?\d{1,10}\/$/, FILMS],
  [/^\/api\/films\/people\/photo\/[A-Za-z0-9]{10,64}\.(jpg|png)$/, PHOTOS],
];

export function cacheControlFor(path: string): string | null {
  return RULES.find(([pattern]) => pattern.test(path))?.[1] ?? null;
}

/** Only a plain read with nothing that says who is asking may use the shared cache. */
export function isPublicRead(request: Request): boolean {
  const { headers } = request;
  return (
    request.method === "GET" &&
    !headers.has("Authorization") &&
    !headers.has("Cookie") &&
    !headers.has("Range") &&
    !headers.has("Upgrade") &&
    cacheControlFor(new URL(request.url).pathname) !== null
  );
}
