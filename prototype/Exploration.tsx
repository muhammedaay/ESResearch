import { useState } from 'react';
import { api, Snapshot, human, fmt } from './domain';
import { Plot } from './Plot';
export type Axes = Record<string, { low: number; high: number; unit: string; domain: string }>;
export type Series = {
  points: {
    x: number;
    y: number | null;
    availability: string;
    reason: string | null;
    science_sha256: string;
  }[];
  manifest_sha256: string;
  rows: string[][];
  fixed: string[];
  xlabel: string;
  ylabel: string;
  marker?: number[];
};
export type Range = { axis: string; low: string; high: string; count: string };
export function defaults(axes: Axes): Range {
  const axis = Object.keys(axes)[0] || '';
  return {
    axis,
    low: String(axes[axis]?.low ?? 0),
    high: String(axes[axis]?.high ?? 0),
    count: '50',
  };
}
export const evaluateSeries = (rec: Snapshot, range: Range) =>
  api<Series>('scan', { digest: rec.record_sha256, ...range, count: Number(range.count) });
export function Exploration({
  axes,
  dark,
  light,
  range,
  update,
  series,
  busy,
  scan,
}: {
  axes: Axes;
  dark: boolean;
  light: () => void;
  range: Range;
  update: (v: Range) => void;
  series?: Series;
  busy: boolean;
  scan: () => void;
}) {
  const { axis, low, high, count } = range;
  const [table, view] = useState(false);
  const pts = series?.points || [],
    missing = pts.filter((p) => p.y === null).length;
  return (
    <section className="explore">
      <div className="strip">
        {axis ? 'Scenario sweep' : 'Observation record'} <span className="spacer" />
        {axis && (
          <>
            <button onClick={light}>{dark ? 'Light plot' : 'Dark plot'}</button>
            <button disabled={!series} aria-pressed={table} onClick={() => view(!table)}>
              {table ? 'Plot' : 'Table'}
            </button>
          </>
        )}
      </div>
      {axis ? (
        <>
          <fieldset disabled={busy} className="actions sweep">
            <label>
              Parameter
              <select
                aria-label="Parameter"
                value={axis}
                onChange={(e) => {
                  const k = e.target.value;
                  update({ ...defaults({ [k]: axes[k] }), count });
                }}
              >
                {Object.keys(axes).map((k) => (
                  <option key={k} value={k}>
                    {human(k)} ({axes[k].unit})
                  </option>
                ))}
              </select>
            </label>
            {(
              [
                ['From', low, 'low'],
                ['To', high, 'high'],
                ['Points', count, 'count'],
              ] as const
            ).map(([label, v, edit]) => (
              <label key={label}>
                {label}
                <input
                  aria-label={label}
                  value={v}
                  onChange={(e) => {
                    update({ ...range, [edit]: e.target.value });
                  }}
                />
              </label>
            ))}
            <button onClick={scan}>Run sweep</button>
          </fieldset>
        </>
      ) : (
        <p>Recorded entries only · check evidence before interpretation.</p>
      )}
      {series && (
        <>
          {axis ? (
            <>
              <div className="legend">
                <b>● {series.ylabel}</b>
                {series.marker && <b>◆ Applied point</b>}
                <span>
                  {pts.length} samples · {missing} excluded
                </span>
              </div>
              <div hidden={table && missing < pts.length}>
                {missing < pts.length ? (
                  <Plot
                    dark={dark}
                    revision={series}
                    id={series.manifest_sha256}
                    x={pts.map((p) => p.x)}
                    y={pts.map((p) => p.y)}
                    marker={series.marker}
                    xlabel={series.xlabel}
                    ylabel={series.ylabel}
                  />
                ) : (
                  <p>No numerical line. Inspect the reasons below.</p>
                )}
              </div>
              <div hidden={!table && missing < pts.length}>
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>{series.xlabel}</th>
                        <th>{series.ylabel}</th>
                        <th>Availability</th>
                        <th>Science SHA</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pts.map((p, i) => (
                        <tr key={i}>
                          <td title={String(p.x)}>{fmt(p.x)}</td>
                          <td title={String(p.y)}>{p.y === null ? '—' : fmt(p.y)}</td>
                          <td>{p.reason || p.availability}</td>
                          <td title={p.science_sha256}>{p.science_sha256.slice(0, 10)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <table aria-label="Applied observations">
              <tbody>
                {series.rows.map((row, i) => (
                  <tr key={i}>
                    {row.map((x, j) => (
                      <td key={j}>{x}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <details>
            <summary>Fixed inputs · {series.fixed.length}</summary>
            {series.fixed.map((x) => (
              <p key={x}>{x}</p>
            ))}
          </details>
          <code>Manifest SHA-256 · {series.manifest_sha256.slice(0, 12)}</code>
        </>
      )}
      {!axis && !series && (
        <button disabled={busy} onClick={scan}>
          Refresh
        </button>
      )}
      {axis && (
        <p className="note">
          {axes[axis].domain} · 25–100 samples · Hypothetical sweep. Fixed evidence stays unchanged.
          Gaps indicate unavailable values.
        </p>
      )}
    </section>
  );
}
