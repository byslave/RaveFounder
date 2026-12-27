import { describe, expect, it } from 'vitest';
import { readFreeDailyReviews } from './freeDailyReviews';

describe('readFreeDailyReviews', () => {
  it('defaults to 2 when the env variable is missing', () => {
    expect(readFreeDailyReviews(undefined)).toBe(2);
  });

  it('reads FREE_DAILY_REVIEWS when it is a whole number', () => {
    expect(readFreeDailyReviews('1000')).toBe(1000);
  });

  it('falls back to 2 when the env variable is not a whole number', () => {
    expect(readFreeDailyReviews('nope')).toBe(2);
  });
});
