import { Reader } from './Methods';
import { Calculate, Feedback } from './Controls';
import { useState, ReactNode } from 'react';
export function GTree({
  active,
  go,
  children,
}: {
  active: string;
  go: (s: string) => void;
  children: ReactNode;
}) {
  const [open, toggle] = useState(true);
  return (
    <>
      <Reader
        label="Model methods"
        group={active}
        id={active === 'G1' ? 'M01.loading' : 'M11.entry'}
      />
      {['G1', 'G2'].map((s, i) => (
        <div key={s} className="branch">
          <button
            className="gTitle"
            aria-expanded={s === active && open}
            onClick={() => (s === active ? toggle(!open) : go(s))}
          >
            <b>
              {s === active && open ? '▾' : '▸'} {s}
            </b>{' '}
            {i ? 'Membrane' : 'Electrospinning'}
          </button>
          {s === active && open && <div className="steps">{children}</div>}
        </div>
      ))}
    </>
  );
}
