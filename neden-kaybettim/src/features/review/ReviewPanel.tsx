'use client';

import { useEffect, useState, useSyncExternalStore } from 'react';
import type { Arrow } from 'react-chessboard';
import { losingSide } from '@/lib/analysis/report';
import { formatEval, whiteWinPercent } from '@/lib/analysis/score';
import type { AnalyzedMove, PositionEval } from '@/lib/analysis/types';
import { fenAt, kingInCheck, moveAt, type ParsedGame } from '@/lib/pgn/parsePgn';
import { BoardView } from './BoardView';
import { ClassSummary } from './ClassSummary';
import { CoachBubble } from './CoachBubble';
import { playerName, resultLabel, sideLabel } from './copy';
import { EvalBar } from './EvalBar';
import { EvalGraph } from './EvalGraph';
import { Insight } from './Insight';
import { MoveList } from './MoveList';
import { useAnalysis } from './useAnalysis';
import { useMaia } from './useMaia';
import { readRating, serverRating, subscribeRating, writeRating } from './ratingStore';

type ReviewPanelProps = {
  game: ParsedGame;
  reviewKey: string;
  ply: number;
  orientation: 'white' | 'black';
  onPly: (ply: number) => void;
  onFlip: () => void;
  onClose: () => void;
};

export function ReviewPanel({
  game,
  reviewKey,
  ply,
  orientation,
  onPly,
  onFlip,
  onClose,
}: ReviewPanelProps) {
  const total = game.moves.length;
  const { state, retry, stop } = useAnalysis(game, reviewKey);
  const analyzed = state.phase === 'running' || state.phase === 'ready' ? state.moves : [];
  const [focus, setFocus] = useState<'w' | 'b'>(() => losingSide(game.result));
  const rating = useSyncExternalStore(subscribeRating, readRating, serverRating);
  const maia = useMaia(game, analyzed, focus, rating, state.phase === 'ready');
  const played = analyzed.find((move) => move.ply === ply) ?? null;
  const decision =
    played &&
    played.bestMoveUci &&
    played.classification !== 'best' &&
    played.classification !== 'good'
      ? played
      : null;
  const fen = decision ? decision.fenBefore : fenAt(game, ply);
  const move = decision ? null : moveAt(game, ply);
  const kingSquare = kingInCheck(fen);
  const arrows: Arrow[] = decision?.bestMoveUci
    ? [
        {
          startSquare: decision.bestMoveUci.slice(0, 2),
          endSquare: decision.bestMoveUci.slice(2, 4),
          color: 'rgba(125, 154, 120, 0.95)',
        },
      ]
    : [];
  const shownEval = decision ? decision.evalBefore : evalAt(analyzed, ply);
  const whitePercent = shownEval ? whiteWinPercent(shownEval.centipawns, shownEval.mateIn) : null;
  const atStart = ply <= 0;
  const atEnd = ply >= total;

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target;
      if (target instanceof HTMLElement) {
        const tag = target.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA' || target.isContentEditable) return;
      }

      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        onPly(Math.max(0, ply - 1));
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        onPly(Math.min(total, ply + 1));
      } else if (event.key === 'Home') {
        event.preventDefault();
        onPly(0);
      } else if (event.key === 'End') {
        event.preventDefault();
        onPly(total);
      } else if (event.key === 'f' || event.key === 'F') {
        onFlip();
      }
    }

    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onFlip, onPly, ply, total]);

  const announcement = decision
    ? `Karar anı. Motor ${decision.bestMoveSan ?? 'başka bir hamle'} oynardı. Oynanan hamle ${decision.san}.`
    : move
      ? `${sideLabel(move.color)} hamlesi: ${move.san}`
      : 'Başlangıç konumu';

  const meta = [game.event, game.site, game.date].filter((part) => part.length > 0);
  const classes = new Map(analyzed.map((item) => [item.ply, item.classification]));
  const runningLabel = progressLabel(state);

  return (
    <div className="mx-auto flex h-full min-h-0 w-full max-w-6xl flex-col gap-3 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(300px,400px)] lg:grid-rows-[minmax(0,1fr)] lg:gap-6">
      <section
        className="flex shrink-0 flex-col gap-2 lg:col-start-1 lg:h-full lg:min-h-0 lg:overflow-clip lg:[overflow-anchor:none]"
        aria-label="Tahta"
      >
        <div className="flex flex-col gap-2 lg:min-h-0 lg:flex-1">
          <div className="flex items-stretch gap-2">
            <EvalBar
              whitePercent={whitePercent}
              orientation={orientation}
              caption={
                shownEval
                  ? `Beyazın puanı ${formatEval(shownEval)}. Kazanma şansı yüzde ${Math.round(whitePercent ?? 50)}.`
                  : 'Puan henüz yok'
              }
            />
            <div className="min-w-0 flex-1">
              <BoardView
                fen={fen}
                orientation={orientation}
                lastFrom={move?.from ?? null}
                lastTo={move?.to ?? null}
                kingSquare={kingSquare}
                arrows={arrows}
              />
            </div>
          </div>
          <div className="h-24 shrink-0 overflow-y-auto [overflow-anchor:none]" role="status">
            {decision ? (
              <p className="text-sm leading-6 text-ink">
                Yeşil ok, motorun bu konumda oynayacağı hamle
                {decision.bestMoveSan ? ` (${decision.bestMoveSan})` : ''}. Oynanan hamle{' '}
                {decision.san}. Tahta, kararın verildiği ana döndü.
              </p>
            ) : (
              <p className="text-sm leading-6 text-muted">
                Hatalı hamlede yeşil ok, motorun oynayacağı hamleyi gösterir.
              </p>
            )}
          </div>
          <MoveNav
            ply={ply}
            total={total}
            atStart={atStart}
            atEnd={atEnd}
            onPly={onPly}
            bordered={false}
          />
          <div className="flex flex-wrap gap-2">
            <Control
              label={orientation === 'white' ? 'Siyahın gözünden' : 'Beyazın gözünden'}
              disabled={false}
              onClick={onFlip}
              pressed={orientation === 'black'}
            />
            {state.phase === 'running' ? (
              <Control label="Durdur" disabled={false} onClick={stop} />
            ) : null}
          </div>
          <p className="hidden h-12 text-sm leading-6 text-muted lg:block">
            Ok tuşları hamleyi değiştirir. F tahtayı çevirir. Hatalı hamlede tahta karar anına
            döner.
          </p>
        </div>
        <p className="sr-only" aria-live="polite">
          {announcement}
        </p>
      </section>

      <section className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-md border border-line bg-raised [overflow-anchor:none] lg:col-start-2 lg:h-full">
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-line px-4 py-3">
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">
              {playerName(game.white, 'white')}
              <span className="font-normal text-muted"> · </span>
              {playerName(game.black, 'black')}
            </p>
            {meta.length > 0 ? (
              <p className="mt-1 truncate text-xs text-muted">{meta.join(' · ')}</p>
            ) : null}
          </div>
          <div className="flex shrink-0 flex-col items-end gap-2">
            <p className="text-right">
              <span className="block font-display text-xl leading-none">{game.result}</span>
              <span className="mt-1 block text-xs text-muted">{resultLabel(game.result)}</span>
            </p>
            <button
              type="button"
              onClick={onClose}
              className="inline-flex min-h-9 items-center rounded-md border border-line px-2 text-xs text-ink hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            >
              Başka parti yapıştır
            </button>
          </div>
        </div>

        {game.extraGamesOmitted ? (
          <p
            className="shrink-0 border-b border-line px-4 py-3 text-sm leading-6 text-muted"
            role="status"
          >
            Birden fazla parti yapıştırdın. Şimdilik yalnız ilkini açtım.
          </p>
        ) : null}

        <CoachBubble
          move={played}
          ply={ply}
          pending={state.phase === 'starting' || state.phase === 'running'}
        />

        {state.phase === 'limited' || state.phase === 'error' ? (
          <div className="shrink-0 border-b border-line px-4 py-3">
            <p role="alert" className="text-sm leading-6 text-danger">
              {state.message}
            </p>
            {state.phase === 'error' ? (
              <button
                type="button"
                onClick={retry}
                className="mt-2 inline-flex min-h-10 items-center rounded-md border border-line px-3 text-sm hover:border-accent"
              >
                Yeniden dene
              </button>
            ) : null}
          </div>
        ) : null}

        {analyzed.length > 0 ? (
          <Insight
            moves={analyzed}
            focus={focus}
            result={game.result}
            ply={ply}
            rating={rating}
            maia={maia}
            onPly={onPly}
            onFocus={setFocus}
            onRating={writeRating}
            runningLabel={runningLabel}
          />
        ) : runningLabel ? (
          <p className="shrink-0 border-b border-line px-4 py-3 text-sm text-muted" role="status">
            {runningLabel}
          </p>
        ) : null}

        {analyzed.length > 0 ? <ClassSummary moves={analyzed} focus={focus} /> : null}

        <div className="mx-3 mb-2 flex min-h-28 flex-1 flex-col overflow-hidden rounded-md border border-line bg-sunken [overflow-anchor:none]">
          <MoveList game={game} ply={ply} onPly={onPly} classes={classes} />
        </div>

        {analyzed.length > 0 ? (
          <div className="h-16 shrink-0 overflow-hidden border-t border-line px-3 py-1">
            <EvalGraph moves={analyzed} ply={ply} onPly={onPly} />
          </div>
        ) : null}

        <p className="shrink-0 border-t border-line px-4 py-2 text-xs leading-5 text-muted">
          <a
            className="underline decoration-line underline-offset-2 hover:text-ink"
            href="https://github.com/official-stockfish/Stockfish"
          >
            Stockfish
          </a>{' '}
          ve Maia, GPL-3.0. Küçük hata 10, hata 20, büyük hata 30.
        </p>

        <MoveNav ply={ply} total={total} atStart={atStart} atEnd={atEnd} onPly={onPly} />
      </section>
    </div>
  );
}

function progressLabel(state: ReturnType<typeof useAnalysis>['state']): string | null {
  if (state.phase === 'starting') return 'İnceleme hakkı kontrol ediliyor…';
  if (state.phase === 'running') return `Motor bakıyor: ${state.done} / ${state.total} konum`;
  if (state.phase === 'ready' && state.stopped)
    return 'İnceleme durdu. Şu ana kadarki hatalar duruyor.';
  if (state.phase === 'ready' && state.remaining !== null) {
    return state.remaining === 0
      ? 'İnceleme bitti. Bugünkü ücretsiz hakların doldu.'
      : `İnceleme bitti. Bugün ${state.remaining} ücretsiz hakkın kaldı.`;
  }
  if (state.phase === 'ready') return 'İnceleme bitti.';
  return null;
}

function evalAt(moves: AnalyzedMove[], ply: number): PositionEval | null {
  if (moves.length === 0) return null;
  if (ply <= 0) return moves[0]?.evalBefore ?? null;
  return moves.find((move) => move.ply === ply)?.evalAfter ?? null;
}

function MoveNav({
  ply,
  total,
  atStart,
  atEnd,
  onPly,
  bordered = true,
}: {
  ply: number;
  total: number;
  atStart: boolean;
  atEnd: boolean;
  onPly: (ply: number) => void;
  bordered?: boolean;
}) {
  return (
    <div
      className={[
        'flex shrink-0 items-center justify-center gap-2 px-3 py-2',
        bordered ? 'border-t border-line' : '',
      ].join(' ')}
      role="group"
      aria-label="Hamle gezgini"
    >
      <NavButton label="Başa" disabled={atStart} onClick={() => onPly(0)}>
        |‹
      </NavButton>
      <NavButton label="Önceki" disabled={atStart} onClick={() => onPly(ply - 1)}>
        ‹
      </NavButton>
      <NavButton label="Sonraki" disabled={atEnd} onClick={() => onPly(ply + 1)}>
        ›
      </NavButton>
      <NavButton label="Sona" disabled={atEnd} onClick={() => onPly(total)}>
        ›|
      </NavButton>
      <p className="min-w-14 text-center text-sm text-muted">
        {ply} / {total}
      </p>
    </div>
  );
}

function NavButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string;
  disabled: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
      className="inline-flex size-11 items-center justify-center rounded-md border border-line bg-raised text-lg text-ink hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-40"
    >
      {children}
    </button>
  );
}

function Control({
  label,
  disabled,
  onClick,
  pressed,
}: {
  label: string;
  disabled: boolean;
  onClick: () => void;
  pressed?: boolean;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-pressed={pressed}
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
      className="inline-flex min-h-11 items-center justify-center rounded-md border border-line bg-raised px-3 text-sm font-medium text-ink hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-40"
    >
      {label}
    </button>
  );
}
