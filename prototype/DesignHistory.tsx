import { useEffect, useState, useRef } from 'react';
import { Catalog, api, Mode, request, human, display } from './domain';
import { browserDownload } from './Downloads';
import { Applied, ResultGrid } from './Cases';
import { Case } from './Layers';
import { Article } from './Article';
import { Literature } from './Literature';
import { Tabs } from './Instrument';

type Item = {
  uid: string;
  id: string;
  created: string;
  revision: number;
  layers: number;
  count: number;
  corrupt?: boolean;
};
type Replay = { exact: boolean; environment_drift: boolean; results: Record<string, unknown> };
type Match = { reasons: string[]; results: unknown[] };
export function RecordDetail({
  c,
  w,
  cat,
  back,
  library,
}: {
  c: Case;
  w?: Applied;
  cat: Catalog;
  back: () => void;
  library: (id: string) => void;
}) {
  const [tab, set] = useState('Record'),
    page = cat.pages[c.model],
    r = w?.records[c.id],
    o = r?.calculation.outputs[c.model];
  return (
    <div className="model">
      <div className="strip">
        <button onClick={back}>← Back to G2</button>
        {c.model} · v{page.card.version} · Read only
      </div>
      <Tabs
        names={['Record', 'Derivation', 'Literature']}
        active={tab}
        change={set}
        label="Model detail"
      >
        <article>
          <h1>{page.title}</h1>
          <p>
            {c.condition} · {c.target} · face {c.face} · {c.id}
          </p>
          {o && r ? (
            <>
              <h2>{display(o)}</h2>
              <b>
                {[o.availability, o.support, o.evidence_class, o.calibration]
                  .map(human)
                  .join(' · ')}
              </b>
              <p>{o.model.assumptions}</p>
              {[o.reason, ...o.warnings, ...o.limitations].filter(Boolean).map((v, i) => (
                <p key={i}>{human(v!)}</p>
              ))}
              <h3>Dependencies</h3>
              {Object.entries(o.dependencies).map(([k, e]) => (
                <p key={k}>
                  {human(k)} · {e.source || 'Missing'} · {e.origin || '—'} / {e.verification || '—'}
                </p>
              ))}
              <p>Science SHA-256 · {r.science_sha256}</p>
              <details>
                <summary>Full canonical record</summary>
                <pre>{JSON.stringify(r, null, 2)}</pre>
              </details>
            </>
          ) : (
            <p>{w?.blocked[c.id] || 'Apply this case to inspect its record.'}</p>
          )}
          <details>
            <summary>Association and test evidence</summary>
            <pre>{JSON.stringify(c, null, 2)}</pre>
          </details>
        </article>
        <article>
          <h1>{page.title}</h1>
          <Article card={page.card} />
          <Article card={page.card} detail />
        </article>
        <Literature card={page.card} find={library} />
      </Tabs>
    </div>
  );
}

export function DesignHistory({
  mode,
  close,
  duplicate,
}: {
  mode: Mode;
  close: () => void;
  duplicate: (w: Applied) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [rows, list] = useState<Item[]>([]),
    [w, view] = useState<Applied>(),
    [other, choose] = useState(''),
    [note, say] = useState(''),
    [report, show] = useState<unknown>(),
    [busy, wait] = useState(false),
    [error, fail] = useState('');
  async function run(task: () => Promise<void>) {
    wait(true);
    fail('');
    say('');
    show(undefined);
    try {
      await task();
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    run(async () => list(await api<Item[]>('g2', { action: 'history', mode })));
    return () => el.close();
  }, []);
  function action(action: string) {
    if (!w) return;
    const uid = w.uid;
    run(async () => {
      if (action === 'replay') {
        const r = await api<Replay>('g2', { action, uid });
        say(
          Object.keys(r.results).length +
            ' requests · ' +
            (r.exact ? 'Exact replay' : 'Science differs') +
            ' · ' +
            (r.environment_drift ? 'Environment changed' : 'Same environment'),
        );
        show(r);
      } else if (action === 'compare') {
        const m = await api<Match>('g2', { action, uid, other });
        say(
          m.reasons.join(' · ') ||
            (m.results.length
              ? m.results.length + ' comparable cases · inspect values and differences'
              : 'No cases to compare'),
        );
        show(m);
      } else
        say('Sent to browser · ' + (await browserDownload(await request('g2', { action, uid }))));
    });
  }
  return (
    <dialog className="workArchive" ref={dialog} onCancel={close} aria-label="Design history">
      <div className="strip">
        G2 · Design history
        <span className="spacer" />
        <button onClick={close}>Close</button>
      </div>
      <div className="gArchive">
        {busy && <p role="status">Checking archive…</p>}
        {error && <p role="alert">{error}</p>}
        {!w ? (
          <>
            {!busy && !rows.length && <p>No saved designs.</p>}
            {rows.map((row) => (
              <div key={row.uid} className="gHistoryRow">
                <button
                  disabled={row.corrupt || busy}
                  onClick={() =>
                    run(async () =>
                      view(await api<Applied>('g2', { action: 'open', uid: row.uid })),
                    )
                  }
                >
                  {row.corrupt ? 'Rejected' : 'Open'}
                </button>
                <span>
                  {row.corrupt
                    ? row.uid
                    : row.id +
                      ' · r' +
                      row.revision +
                      ' · ' +
                      row.layers +
                      ' layers · ' +
                      row.count +
                      ' cases'}
                  <br />
                  {row.created}
                </span>
              </div>
            ))}
          </>
        ) : (
          <>
            <h2>
              {w.scenario.id} · r{w.scenario.revision} · Read only
            </h2>
            <p>
              {w.uid} · {w.created}
            </p>
            <fieldset disabled={busy} className="actions">
              <button
                onClick={() => {
                  view(undefined);
                  say('');
                  show(undefined);
                  choose('');
                }}
              >
                All designs
              </button>
              <button onClick={() => action('replay')}>Replay</button>
              <button onClick={() => duplicate(w)}>Duplicate as draft</button>
              <button onClick={() => action('download-zip')}>Download ZIP</button>
              <button onClick={() => action('download-md')}>Download summary</button>
              <select
                aria-label="Compare with"
                value={other}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="">Choose another design…</option>
                {rows
                  .filter((row) => !row.corrupt && row.uid !== w.uid)
                  .map((row) => (
                    <option key={row.uid} value={row.uid}>
                      {row.id} · r{row.revision} · {row.uid.slice(0, 8)}
                    </option>
                  ))}
              </select>
              <button disabled={!other} onClick={() => action('compare')}>
                Compare
              </button>
            </fieldset>
            <p role="status">{note}</p>
            {!!report && (
              <details>
                <summary>Inspection details</summary>
                <pre>{JSON.stringify(report, null, 2)}</pre>
              </details>
            )}
            <ResultGrid
              w={w}
              inspect={(c) => {
                show({ case: c, record: w.records[c.id], reason: w.blocked[c.id] });
                say(c.model + ' · see Inspection details');
              }}
            />
            <details>
              <summary>Ordered layers and cases</summary>
              <pre>{JSON.stringify(w.scenario, null, 2)}</pre>
            </details>
            <details>
              <summary>Frozen source evidence</summary>
              <pre>{JSON.stringify(w.sources, null, 2)}</pre>
            </details>
          </>
        )}
      </div>
    </dialog>
  );
}
