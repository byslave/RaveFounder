const DEFAULT_FREE_DAILY_REVIEWS = 2;

/** Server-side free daily review limit. Missing or invalid env falls back to 2. */
export function readFreeDailyReviews(
  raw: string | undefined = process.env.FREE_DAILY_REVIEWS,
): number {
  if (raw === undefined || raw.trim() === '') return DEFAULT_FREE_DAILY_REVIEWS;
  const parsed = Number(raw);
  if (!Number.isInteger(parsed) || parsed < 0) return DEFAULT_FREE_DAILY_REVIEWS;
  return parsed;
}
