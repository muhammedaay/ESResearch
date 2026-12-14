import { useId, useState } from 'react';
import { Page } from './domain';
const paths = {
  signal: 'M2 12h4l3-8 5 16 3-8h5',
  tree: 'M3 4h18v16H3z M10 4v16 M6 8h1m-1 4h1',
  input: 'M3 4h18v16H3z M14 4v16 M17 8h1m-1 4h1',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  clock: 'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2',
  run: 'M6 3l14 9-14 9z',
  save: 'M4 3h13l4 4v14H3V3zM8 3v6h8V3M7 21v-8h10v8',
  export: 'M12 2v13m-5-5 5 5 5-5M3 15v6h18v-6',
  reset: 'M3 3h18v18H3zM9 3v18m6-18v18M9 15h6',
  down: 'M5 9l7 7 7-7',
  right: 'M9 5l7 7-7 7',
  close: 'M5 5l14 14M5 19 19 5',
  power: 'M12 2v10M7 5a9 9 0 1 0 10 0',
  moon: 'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6',
};
export function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      width="17"
      height="17"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
export function Tabs({
  label,
  names,
  active,
  change,
  children,
}: {
  label: string;
  names: string[];
  active: string;
  change: (s: string) => void;
  children: React.ReactNode;
}) {
  const id = useId();
  return (
    <>
      <div role="tablist" aria-label={label}>
        {names.map((n, i) => (
          <button
            role="tab"
            key={n}
            id={id + i}
            aria-controls={id + 'panel' + i}
            aria-selected={active === n}
            tabIndex={active === n ? 0 : -1}
            onClick={() => change(n)}
            onKeyDown={(e) => {
              const next = (
                {
                  ArrowRight: (i + 1) % names.length,
                  ArrowLeft: (i + names.length - 1) % names.length,
                  Home: 0,
                  End: names.length - 1,
                } as Record<string, number>
              )[e.key];
              if (next !== undefined) {
                e.preventDefault();
                change(names[next]);
                document.getElementById(id + next)?.focus();
              }
            }}
          >
            {n}
          </button>
        ))}
      </div>
      {names.map((n, i) => (
        <div
          role="tabpanel"
          tabIndex={0}
          key={n}
          id={id + 'panel' + i}
          aria-labelledby={id + i}
          hidden={active !== n}
        >
          {(children as React.ReactNode[])[i]}
        </div>
      ))}
    </>
  );
}
export function Split({
  side,
  value,
  resize,
  max,
}: {
  side: 'left' | 'right' | 'output';
  value: number;
  resize: (x: number) => void;
  max: number;
}) {
  const horizontal = side === 'output',
    min = horizontal ? 104 : side === 'left' ? 180 : 260;
  const clamp = (v: number) => resize(Math.round(Math.max(min, Math.min(max, v))));
  return (
    <div
      className={'divider ' + side}
      role="separator"
      tabIndex={0}
      aria-label={'Resize ' + side + ' panel'}
      aria-orientation={horizontal ? 'horizontal' : 'vertical'}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={value}
      onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
      onPointerMove={(e) => {
        if (e.currentTarget.hasPointerCapture(e.pointerId))
          clamp(
            horizontal
              ? e.currentTarget.parentElement!.getBoundingClientRect().bottom - e.clientY
              : side === 'left'
                ? e.clientX
                : innerWidth - e.clientX,
          );
      }}
      onKeyDown={(e) => {
        const dir = horizontal
          ? ['ArrowDown', 'ArrowUp']
          : side === 'left'
            ? ['ArrowLeft', 'ArrowRight']
            : ['ArrowRight', 'ArrowLeft'];
        if (dir.includes(e.key)) {
          e.preventDefault();
          clamp(value + (dir.indexOf(e.key) ? 12 : -12));
        }
      }}
    />
  );
}
export function Explorer({
  pages,
  id,
  go,
  close,
}: {
  pages: Page[];
  id: string;
  go: (s: string) => void;
  close: () => void;
}) {
  const [query, search] = useState(''),
    [fold, toggle] = useState<Record<string, boolean>>({});
  const matches = pages.filter((p) =>
    (p.card.id + ' ' + p.title + ' ' + p.group).toLowerCase().includes(query.toLowerCase().trim()),
  );
  return (
    <nav
      aria-label="Model explorer"
      onKeyDown={(e) => {
        if (
          !['ArrowDown', 'ArrowUp'].includes(e.key) ||
          (e.target instanceof HTMLInputElement && e.key === 'ArrowUp')
        )
          return;
        const buttons = Array.from(e.currentTarget.querySelectorAll('button'));
        e.preventDefault();
        buttons[
          (buttons.indexOf(e.target as HTMLButtonElement) +
            (e.key === 'ArrowDown' ? 1 : -1) +
            buttons.length) %
            buttons.length
        ]?.focus();
      }}
    >
      <div className="strip">
        Model explorer <span className="spacer" />
        {matches.length} / 17
        <button onClick={close} aria-label="Close explorer">
          <Icon name="close" />
        </button>
      </div>
      <div className="find">
        <Icon name="search" />
        <input
          type="search"
          placeholder="Model, ID or family"
          aria-label="Find model"
          value={query}
          onChange={(e) => {
            search(e.target.value);
            toggle({});
          }}
        />
      </div>
      <div className="tree">
        <button onClick={() => go('Overview')}>
          <Icon name="grid" />
          Overview
        </button>
        {!matches.length && <p>No matching models</p>}
        {[...new Set(matches.map((p) => p.group))].map((g) => (
          <section key={g}>
            <button
              className="group"
              onClick={() => toggle({ ...fold, [g]: !fold[g] })}
              aria-expanded={!fold[g]}
            >
              <Icon name={fold[g] ? 'right' : 'down'} />
              {g}
            </button>
            {!fold[g] &&
              matches
                .filter((p) => p.group === g)
                .map((p) => (
                  <button
                    data-model={p.card.id}
                    key={p.card.id}
                    aria-current={id === p.card.id ? 'page' : undefined}
                    onClick={() => go(p.card.id)}
                  >
                    <code>{p.card.id}</code>
                    <span>{p.title}</span>
                  </button>
                ))}
          </section>
        ))}
      </div>
    </nav>
  );
}
