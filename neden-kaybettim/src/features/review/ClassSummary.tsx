import type { AnalyzedMove, MoveClass } from '@/lib/analysis/types';
import { classColor, classLabel } from './labels';

const order: MoveClass[] = ['best', 'good', 'inaccuracy', 'mistake', 'blunder'];

export function ClassSummary({ moves, focus }: { moves: AnalyzedMove[]; focus: 'w' | 'b' }) {
  const counts = new Map<MoveClass, number>(order.map((kind) => [kind, 0]));
  for (const move of moves) {
    if (move.color !== focus) continue;
    counts.set(move.classification, (counts.get(move.classification) ?? 0) + 1);
  }

  return (
    <div
      className="mx-3 my-1 shrink-0 rounded-md border border-line px-2 py-1 [overflow-anchor:none]"
      aria-label="Hamle türleri"
    >
      <div className="flex flex-wrap gap-1">
        {order.map((kind) => (
          <span
            key={kind}
            className="inline-flex items-center gap-1 rounded-full border border-line bg-sunken px-2 py-0.5 text-xs text-ink"
          >
            <span
              className="inline-block size-2.5 shrink-0 rounded-full"
              style={{ background: classColor[kind] }}
              aria-hidden
            />
            {counts.get(kind) ?? 0} {classLabel[kind]}
          </span>
        ))}
      </div>
    </div>
  );
}
