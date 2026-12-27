import { Studio } from '@/features/review/Studio';
import { readFreeDailyReviews } from '@/lib/quota/freeDailyReviews';

export default function Home() {
  return <Studio freeDailyReviews={readFreeDailyReviews()} />;
}
