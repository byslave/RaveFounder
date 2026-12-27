import { formatEval } from '@/lib/analysis/score';
import type { AnalyzedMove } from '@/lib/analysis/types';
import { classColor } from './labels';

export function CoachBubble({
  move,
  ply,
  pending,
}: {
  move: AnalyzedMove | null;
  ply: number;
  pending: boolean;
}) {
  const text = coachText(move, ply, pending);
  const evalText = move ? formatEval(move.evalAfter) : null;

  return (
    <div className="flex h-24 shrink-0 items-start gap-2 px-3 py-2 [overflow-anchor:none]">
      <CoachMark />
      <div className="relative min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-line bg-sunken px-3 py-2">
        <div className="flex items-start justify-between gap-2">
          <p className="text-sm font-medium leading-5 text-ink">
            {move ? (
              <span
                className="mr-1.5 inline-block size-2.5 rounded-full align-middle"
                style={{ background: classColor[move.classification] }}
                aria-hidden
              />
            ) : null}
            {headline(move, ply, pending)}
          </p>
          {evalText ? <span className="shrink-0 text-xs text-muted">{evalText}</span> : null}
        </div>
        <p className="mt-1 line-clamp-2 text-sm leading-5 text-muted">{text}</p>
      </div>
    </div>
  );
}

function headline(move: AnalyzedMove | null, ply: number, pending: boolean): string {
  if (pending && !move) return 'Hamleye bakılıyor';
  if (ply <= 0 || !move) return 'Başlangıç';
  if (move.classification === 'best') return `${move.san} en iyi hamle`;
  if (move.classification === 'good') return `${move.san} iyi hamle`;
  if (move.classification === 'inaccuracy') return `${move.san} küçük hata`;
  if (move.classification === 'mistake') return `${move.san} hata`;
  return `${move.san} büyük hata`;
}

function coachText(move: AnalyzedMove | null, ply: number, pending: boolean): string {
  if (pending && !move) return 'İnceleme bitince bu hamlenin notu burada durur.';
  if (ply <= 0 || !move)
    return 'Bir hamle seç. Hatalıysa nedenini, değilse en iyi hamle olduğunu yazarım.';
  if (move.classification === 'best') return 'Bu, motorun da ilk tercihiydi.';
  if (move.classification === 'good') return 'İyi bir hamle. Puan pek değişmedi.';
  const better = move.bestMoveSan ? ` Daha iyisi ${move.bestMoveSan} idi.` : '';
  if (move.classification === 'inaccuracy') return `Küçük bir hata.${better}`;
  if (move.classification === 'mistake') return `Bu hamle puan kaybettirdi.${better}`;
  return `Büyük hata. Kazanma şansı belirgin düştü.${better}`;
}

function CoachMark() {
  return (
    <svg viewBox="0 0 48 48" className="mt-1 size-11 shrink-0" role="img" aria-label="Anlatıcı">
      <circle cx="24" cy="24" r="23" fill="#2a3140" stroke="#c4a574" strokeWidth="2" />
      <circle cx="24" cy="20" r="9" fill="#e7d3b0" />
      <path d="M12 40c2-8 8-12 12-12s10 4 12 12" fill="#c4a574" />
      <circle cx="21" cy="19" r="1.3" fill="#1c1915" />
      <circle cx="27" cy="19" r="1.3" fill="#1c1915" />
      <path d="M21 24c1.2 1.4 4.8 1.4 6 0" fill="none" stroke="#1c1915" strokeWidth="1.4" />
    </svg>
  );
}
