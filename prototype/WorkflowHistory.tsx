import { useEffect, useRef, useState } from 'react';
import { api, request, Catalog, Mode, display, human } from './domain';
import type { Workflow } from './Studio';
import { browserDownload } from './Downloads';

type Item = {
  workflow: string;
  id: string;
  created: string;
  revision: number;
  mat: string;
  mode: Mode;
  digest: string;
  corrupt?: boolean;
};
type Replay = { workflow: string; exact: boolean; environment_drift: boolean; results: object };
export function WorkflowHistory({
  cat,
  close,
  duplicate,
  mode,
}: {
  cat: Catalog;
  close: () => void;
  duplicate: (w: Workflow) => void;
  mode: Mode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [list, set] = useState<{ rows: Item[]; total: number }>(),
    [w, view] = useState<Workflow>(),
    [replay, show] = useState<Replay>(),
    [notice, msg] = useState(''),
    [busy, wait] = useState(false);
  useEffect(() => {
    dialog.current?.showModal();
    api<{ rows: Item[]; total: number }>('g1-history')
      .then(set)
      .catch((e) => msg(String(e)));
  }, []);
  async function run(workflow: string, action: string) {
    wait(true);
    msg('');
    show(undefined);
    try {
      const r = await request('g1-saved', { workflow, action });
      if (action === 'open') {
        view(await r.json());
        dialog.current?.scrollTo(0, 0);
      } else if (action === 'replay') show(await r.json());
      else msg('Sent to browser · ' + (await browserDownload(r)));
    } catch (e) {
      msg(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <dialog className="workArchive" aria-label="Workflow history" ref={dialog} onCancel={close}>
      <div className="strip">
        Workflow history · synthetic only
        <span className="spacer" />
        <button onClick={close}>Close history</button>
      </div>
      <div className="gArchive">
        {w ? (
          <>
            <h2>
              Read only · {w.scenario.id} · r{w.scenario.revision}
            </h2>
            <p>
              {w.created} · {w.scenario.mat} · {w.digest.slice(0, 16)}
            </p>
            <div className="actions">
              <button
                disabled={busy}
                onClick={() => {
                  view(undefined);
                  show(undefined);
                  msg('');
                }}
              >
                Back to list
              </button>
              {['replay', 'zip', 'md'].map((a, i) => (
                <button disabled={busy} key={a} onClick={() => run(w.workflow, a)}>
                  {['Replay workflow', 'Download workflow ZIP', 'Download summary'][i]}
                </button>
              ))}
              <button disabled={busy || w.scenario.mode !== mode} onClick={() => duplicate(w)}>
                Duplicate as new draft
              </button>
            </div>
            {w.scenario.mode !== mode && <p>Archived evidence is read only.</p>}
            {replay && (
              <details>
                <summary>
                  {replay.exact ? 'Exact scientific match · 13/13' : 'Scientific drift'} ·{' '}
                  {replay.environment_drift ? 'Environment changed' : 'Same environment'}
                </summary>
                <pre>{JSON.stringify(replay.results, null, 2)}</pre>
              </details>
            )}
            <p role="status">{busy ? 'Checking…' : notice}</p>
            <details>
              <summary>Applied scenario and transfers</summary>
              <pre>{JSON.stringify([w.scenario, w.transfers], null, 2)}</pre>
            </details>
            {w.models.map((m) => {
              const r = w.records[m],
                o = r.calculation.outputs[m];
              return (
                <details key={m}>
                  <summary>
                    {m} · {cat.pages[m].title} · {display(o)} · {human(o.availability)}
                  </summary>
                  <p>
                    {o.reason} {o.model.assumptions}
                  </p>
                  <p>{[o.support, o.evidence_class, o.calibration].map(human).join(' · ')}</p>
                  <pre>{JSON.stringify(r, null, 2)}</pre>
                </details>
              );
            })}
          </>
        ) : (
          <>
            <h2>Saved workflows</h2>
            <p>Read-only snapshots · newest 100 · {list?.total ?? '…'} total</p>
            <p role="status">{busy ? 'Checking…' : notice}</p>
            {list?.rows.map((item) => (
              <div className="gHistoryRow" key={item.workflow}>
                {item.corrupt ? (
                  <b className="error">Integrity check failed · {item.workflow}</b>
                ) : (
                  <>
                    <button disabled={busy} onClick={() => run(item.workflow, 'open')}>
                      Open workflow
                    </button>
                    <span>
                      <b>
                        {item.id} · r{item.revision}
                      </b>
                      　{item.mat}
                      <br />
                      {item.created} · {item.digest.slice(0, 16)}
                    </span>
                  </>
                )}
              </div>
            ))}
          </>
        )}
      </div>
    </dialog>
  );
}
