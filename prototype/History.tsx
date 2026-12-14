import { Downloads } from './Downloads';
import { useEffect, useState } from 'react';
import { api, Snapshot, display, human } from './domain';
type List = {
  rows: {
    run: string;
    location: string;
    models: string[];
    mode: string;
    created: string;
    corrupt?: boolean;
  }[];
  total: number;
  inbox: string;
};
type Comparison = { first: Snapshot; second: Snapshot; reasons: string[] };
type Replay = {
  match: boolean;
  exact_science_hash: boolean;
  environment_changes: string[];
  differences: string[];
};
function RecordView({ r }: { r: Snapshot }) {
  return (
    <section>
      <small>{r.input.mode === 'teaching' ? 'Scenario' : 'Historical research'} · stored</small>
      {Object.entries(r.calculation.outputs).map(([k, o]) => (
        <p key={k}>
          <b>
            {k} v{o.model.version}
          </b>{' '}
          · {display(o)}
          <br />
          {human(o.availability)} · {human(o.support)} · {human(o.evidence_class)} ·{' '}
          {human(o.calibration)} {o.reason}
        </p>
      ))}
      <p>Science SHA-256　{r.science_sha256}</p>
      <details>
        <summary>Stored inputs and results</summary>
        <pre>{JSON.stringify(r, null, 2)}</pre>
      </details>
    </section>
  );
}
export function History({ recent = false }: { recent?: boolean }) {
  const [list, set] = useState<List>(),
    [busy, loading] = useState(false),
    [msg, say] = useState(''),
    [code, edit] = useState('');
  const [current, pick] = useState(''),
    [record, open] = useState<Snapshot>(),
    [pair, compare] = useState<Comparison>(),
    [check, replay] = useState<Replay>();
  async function task(fn: () => Promise<void>) {
    loading(true);
    say('');
    try {
      await fn();
    } catch (e) {
      say(String(e));
    } finally {
      loading(false);
    }
  }
  const refresh = async () => set(await api<List>('history'));
  useEffect(() => {
    task(refresh);
  }, []);
  function view(run: string, action: string) {
    task(async () => {
      compare(undefined);
      replay(undefined);
      open(undefined);
      const body = { run, action, other: current || undefined };
      if (action === 'import') {
        await api('inspect', body);
        await refresh();
        say('Imported ' + run);
        return;
      }
      if (action === 'open') {
        open(await api<Snapshot>('inspect', body));
        pick(run);
      }
      if (action === 'compare') compare(await api<Comparison>('inspect', body));
      if (action === 'replay') {
        replay(await api<Replay>('inspect', body));
        pick(run);
      }
    });
  }
  return (
    <section>
      <h2>{recent ? 'Recent runs' : 'Run history'}</h2>
      {!recent && (
        <>
          <p>
            Read-only snapshots · synthetic only. Select Open to set a comparison reference. Only
            Replay recalculates.
          </p>
          <details>
            <summary>Import existing ESResearch record</summary>
            <p>
              Place a canonical synthetic UUID folder containing input.json, result.json and
              report.md inside {list?.inbox} (create that folder if needed). Use a trusted source.
              Hashes do not authenticate authors.
            </p>
            <label>
              Folder UUID
              <input value={code} onChange={(e) => edit(e.target.value)} />
            </label>
            <button disabled={busy || !code} onClick={() => view(code, 'import')}>
              Import run
            </button>
          </details>
        </>
      )}
      <p role="status">{busy ? 'Checking…' : msg}</p>
      {current && <small>Selected · {current}</small>}
      {record && <RecordView r={record} />}
      {check && (
        <section>
          <h3>Replay</h3>
          <p>
            Exact science hash · {check.exact_science_hash ? 'Yes' : 'No'}
            <br />
            Core comparison (relative 1e−12, absolute 0) · {check.match ? 'Match' : 'Mismatch'}
            <br />
            Environment · {check.environment_changes.length ? 'Drift' : 'Unchanged'}
          </p>
          <pre>{JSON.stringify(check, null, 2)}</pre>
        </section>
      )}
      {pair && (
        <>
          <h3>{pair.reasons.length ? 'Comparison warning' : 'Matching conditions'}</h3>
          <p>{pair.reasons.join(' · ')}</p>
          <RecordView r={pair.first} />
          <RecordView r={pair.second} />
        </>
      )}
      {list && !list.total && <p>No saved runs yet. Use Save run after a calculation.</p>}
      {list && list.total > 100 && <p>Showing newest 100 folders of {list.total}.</p>}
      {list?.rows.slice(0, recent ? 3 : 100).map((r) => (
        <section className="runRow" key={r.run}>
          {r.corrupt ? (
            <p role="alert">Integrity failure · {r.run}</p>
          ) : (
            <>
              <b>{r.models.join(' · ')}</b>　
              {r.mode === 'teaching' ? 'Scenario' : 'Historical research'}
              <p>
                {r.created} · {r.run.slice(0, 8)}
              </p>
              <div className="actions">
                <button disabled={busy} onClick={() => view(r.run, 'open')}>
                  Open
                </button>
                {!recent && (
                  <>
                    <button disabled={busy} onClick={() => view(r.run, 'replay')}>
                      Replay
                    </button>
                    <button
                      disabled={busy || !current || current === r.run}
                      onClick={() => view(r.run, 'compare')}
                    >
                      Compare
                    </button>
                  </>
                )}
              </div>
              {!recent && <Downloads target={{ run: r.run, location: r.location }} />}
            </>
          )}
        </section>
      ))}
    </section>
  );
}
