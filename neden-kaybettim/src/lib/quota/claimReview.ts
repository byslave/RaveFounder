import type { PlayerPlan } from '@/config/analysis';
import { sql } from '@/lib/db';

export type ClaimResult = {
  allowed: boolean;
  plan: PlayerPlan;
  remaining: number | null;
  limit: number | null;
};

export async function claimReview(playerId: string): Promise<ClaimResult> {
  await sql('insert into players (id) values ($1) on conflict (id) do nothing', [playerId]);
  const players = await sql<{ plan: string }>('select plan from players where id = $1', [playerId]);
  const plan: PlayerPlan = players[0]?.plan === 'paid' ? 'paid' : 'free';
  // Daily review limits stay off until they are added back on purpose.
  return {
    allowed: true,
    plan,
    remaining: null,
    limit: null,
  };
}
