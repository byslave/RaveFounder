'use client';

import { useEffect, useRef, type RefObject } from 'react';
import type { MoveClass } from '@/lib/analysis/types';
import type { ParsedGame } from '@/lib/pgn/parsePgn';
import { classColor, classLabel } from './labels';

type MoveListProps = {
  game: ParsedGame;
  ply: number;
  onPly: (ply: number) => void;
  classes?: Map<number, MoveClass>;
};

export function MoveList({ game, ply, onPly, classes }: MoveListProps) {
  const activeRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLElement>(null);
  const headerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const active = activeRef.current;
    const list = listRef.current;
    if (!active || !list) return;
    const headerHeight = headerRef.current?.offsetHeight ?? 0;
    const top = offsetWithin(active, list);
    const bottom = top + active.offsetHeight;
    if (top < list.scrollTop + headerHeight) {
      list.scrollTop = Math.max(0, top - headerHeight);
    } else if (bottom > list.scrollTop + list.clientHeight) {
      list.scrollTop = bottom - list.clientHeight;
    }
  }, [ply]);

  const rows: { number: number; white: number; black: number | null }[] = [];
  for (let index = 0; index < game.moves.length; index += 2) {
    rows.push({
      number: index / 2 + 1,
      white: index + 1,
      black: index + 1 < game.moves.length ? index + 2 : null,
    });
  }

  return (
    <nav
      ref={listRef}
      className="hamle-listesi relative min-h-0 flex-1 overflow-y-auto overscroll-contain [overflow-anchor:none]"
      aria-label="Hamle listesi"
    >
      <div
        ref={headerRef}
        className="sticky top-0 grid grid-cols-[2.5rem_1fr_1fr] gap-1 border-b border-line bg-sunken px-3 py-2 text-xs uppercase tracking-wide text-muted"
      >
        <span>#</span>
        <span>Beyaz</span>
        <span>Siyah</span>
      </div>
      <div className="px-2 py-2">
        <button
          type="button"
          ref={ply === 0 ? activeRef : undefined}
          className={moveClass(ply === 0)}
          aria-current={ply === 0 ? 'true' : undefined}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => onPly(0)}
        >
          Başlangıç
        </button>
        <ol className="mt-1">
          {rows.map((row) => (
            <li key={row.number} className="grid grid-cols-[2.5rem_1fr_1fr] gap-1">
              <span className="self-center pl-1 text-sm text-muted">{row.number}</span>
              <MoveButton
                game={game}
                ply={row.white}
                active={ply === row.white}
                activeRef={activeRef}
                onPly={onPly}
                moveClassName={classes?.get(row.white) ?? null}
              />
              {row.black === null ? (
                <span />
              ) : (
                <MoveButton
                  game={game}
                  ply={row.black}
                  active={ply === row.black}
                  activeRef={activeRef}
                  onPly={onPly}
                  moveClassName={classes?.get(row.black) ?? null}
                />
              )}
            </li>
          ))}
        </ol>
      </div>
    </nav>
  );
}

function offsetWithin(element: HTMLElement, ancestor: HTMLElement): number {
  let top = 0;
  let node: HTMLElement | null = element;
  while (node && node !== ancestor) {
    top += node.offsetTop;
    node = node.offsetParent instanceof HTMLElement ? node.offsetParent : null;
  }
  return top;
}

function MoveButton({
  game,
  ply,
  active,
  activeRef,
  onPly,
  moveClassName,
}: {
  game: ParsedGame;
  ply: number;
  active: boolean;
  activeRef: RefObject<HTMLButtonElement | null>;
  onPly: (ply: number) => void;
  moveClassName: MoveClass | null;
}) {
  const move = game.moves[ply - 1];
  if (!move) return null;
  const label = moveClassName ? classLabel[moveClassName] : null;

  return (
    <button
      type="button"
      ref={active ? activeRef : undefined}
      className={moveClass(active)}
      style={moveClassName ? { color: classColor[moveClassName] } : undefined}
      aria-current={active ? 'step' : undefined}
      aria-label={label ? `${move.san}, ${label}` : move.san}
      onMouseDown={(event) => event.preventDefault()}
      onClick={() => onPly(ply)}
    >
      {move.san}
    </button>
  );
}

function moveClass(active: boolean): string {
  return [
    'min-h-10 rounded-md px-2 text-left text-sm',
    'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent',
    active
      ? 'bg-[color-mix(in_srgb,var(--accent)_22%,transparent)] font-semibold text-ink'
      : 'text-ink hover:bg-sunken',
  ].join(' ');
}
