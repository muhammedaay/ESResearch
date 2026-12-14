import { GTree } from './GTree';
import { physical } from './domain';
import { DesignHistory, RecordDetail } from './DesignHistory';
import { browserDownload } from './Downloads';
import { request, human } from './domain';
import { Case } from './Layers';
import { Analysis, Applied, CaseControls, ResultGrid, stageFor } from './Cases';
import { useEffect, useRef, useState, ComponentProps } from 'react';
import { api, Mode } from './domain';
import { Studio } from './Studio';
import { Split, Icon } from './Instrument';
import {
  Design,
  Layer,
  Library,
  Profile,
  Source,
  Row,
  LayerControls,
  StackDrawing,
  Evidence,
  id,
  opposite,
} from './Layers';
import './membrane.css';
type Props = Omit<ComponentProps<typeof Studio>, 'copy'>;
type State = {
  d: Design;
  profile: Profile;
  s: Library;
  index: number;
  dirty: boolean;
  w?: Applied;
  saved?: boolean;
};
const stages = [
  'Layer Builder',
  'Layer Evidence',
  'Capillary Analysis',
  'Pressure Tests',
  'Directional Transport',
  'Results',
];
const send = <T,>(body: object) => api<T>('g2', body);
export function Membrane(props: Props) {
  const { active, mode, cat, narrow, collapse } = props;
  const [data, store] = useState<Partial<Record<Mode, State>>>({});
  const [stage, setStage] = useState(0),
    [error, fail] = useState(''),
    [busy, wait] = useState(false),
    [message, msg] = useState(''),
    [source, origin] = useState(''),
    [rows, list] = useState<Row[]>();
  const [pending, preview] = useState<Source>();
  const panel = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (pending && active) panel.current?.showModal();
  }, [pending, active]);
  const epoch = useRef(0),
    main = useRef<HTMLElement>(null),
    ins = useRef<HTMLDivElement>(null);
  const state = data[mode];
  const [archive, history] = useState(false),
    [drawer, open] = useState(''),
    [detail, review] = useState<Case>();
  const [selected, choose] = useState('');
  useEffect(() => {
    if (!active || archive) return;
    const key = (e: KeyboardEvent) => {
      if (pending) return;
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && state?.d.layers.length && !busy) {
        e.preventDefault();
        apply();
      }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });
  function put(next: State) {
    epoch.current++;
    wait(false);
    review(undefined);
    fail('');
    msg('');
    store((prev) => ({ ...prev, [mode]: next }));
  }
  async function task<T>(body: object, done: (v: T) => void) {
    const n = ++epoch.current;
    wait(true);
    fail('');
    msg('');
    try {
      const r = await send<T>(body);
      if (n === epoch.current) done(r);
    } catch (e) {
      if (n === epoch.current) fail(String(e));
    } finally {
      if (n === epoch.current) wait(false);
    }
  }
  useEffect(() => {
    epoch.current++;
    wait(false);
    review(undefined);
    fail('');
    msg('');
    preview(undefined);
    list(undefined);
    if (active && !state)
      task<Profile>({ action: 'profile', mode }, (profile) => {
        put({
          profile,
          d: { ...profile.draft, layers: [], cases: [] },
          s: Object.fromEntries(profile.samples.map((x) => [x.digest, x])),
          index: 0,
          dirty: true,
        });
      });
    return () => {
      epoch.current++;
    };
  }, [mode, active]);
  function nav(i: number) {
    review(undefined);
    open('');
    setStage(i);
    collapse();
    main.current?.focus();
    main.current?.scrollTo(0, 0);
    ins.current?.scrollTo(0, 0);
  }
  if (!active) return null;
  if (!state) return <p role="status">{error || 'Opening G2…'}</p>;
  const { profile, d, s, index, dirty } = state,
    l = d.layers[index];
  const w = dirty ? undefined : state.w;
  const relevant = d.cases.filter((v) => stageFor(v.model) === stage);
  const c = relevant.find((v) => v.id === selected) || relevant[0];
  function change(v?: Case, add = false) {
    const cases = add
      ? [...d.cases, v!]
      : d.cases.flatMap((t) => (t.id === c?.id ? (v ? [v] : []) : [t]));
    put({ ...state!, d: { ...d, revision: d.revision + 1, cases }, dirty: true, saved: false });
    if (v) choose(v.id);
    if (add) ins.current?.scrollTo(0, 0);
  }
  function inspect(v: Case) {
    review(v);
    collapse();
    open('');
  }
  function edit(layers: Layer[], i = index, sources = s) {
    const live = new Set(layers.map((v) => v.mat));
    let cases = d.cases.filter((c) => c.target === 'stack' || live.has(c.target));
    const identity = (arr: Layer[]) => JSON.stringify(arr.map(({ label, ...rest }) => rest));
    if (
      identity(layers) !== identity(d.layers) &&
      cases.some((v) => v.target === 'stack' && (v.parent || Object.keys(v.inputs).length))
    ) {
      if (
        !confirm(
          'Apply independent pressure cases to the revised stack? This clears paired conditions and the hypothetical common parent.',
        )
      )
        return;
      cases = cases.map((v) => (v.parent ? { ...v, parent: '', inputs: {}, context: {} } : v));
    }
    put({
      ...state!,
      d: { ...d, layers, cases, revision: d.revision + 1 },
      dirty: true,
      s: sources,
      index: Math.max(0, Math.min(i, layers.length - 1)),
    });
  }
  function pick(i: number) {
    put({ ...state!, index: i });
    ins.current?.scrollTo(0, 0);
  }
  function add(v: Layer, sources = s) {
    edit([...d.layers, v], d.layers.length, sources);
    list(undefined);
  }
  function update(v?: Layer) {
    if (!v && !confirm('Remove this layer and its associated cases?')) return;
    edit(d.layers.flatMap((x, i) => (i !== index ? [x] : v ? [v] : [])));
  }
  function move(a: number, b: number) {
    const layers = [...d.layers];
    layers.splice(b, 0, ...layers.splice(a, 1));
    edit(layers, b);
  }
  function flip() {
    edit(
      [...d.layers].reverse().map((v) => ({ ...v, up: opposite(v.up) })),
      d.layers.length - index - 1,
    );
  }
  function load(o: string) {
    origin(o);
    list(undefined);
    task<Row[]>({ action: 'list', mode, origin: o }, list);
  }
  function select(r: Row) {
    task<Source>({ action: 'select', mode, origin: source, uid: r.uid, digest: r.digest }, preview);
  }
  function acceptLayer(v: Source) {
    add(
      {
        kind: 'g1',
        mat: v.handoff.mat,
        digest: v.digest,
        label: String(
          v.handoff.evidence.material?.entry?.value || 'Layer ' + (d.layers.length + 1),
        ).slice(0, 40),
        up: 'A',
      },
      { ...s, [v.digest]: v },
    );
  }
  function replace(example: boolean, tests = false) {
    if (
      (d.layers.length || d.cases.length) &&
      !confirm('Replace the current stack and conditions? Unsaved changes will be lost.')
    )
      return;
    put({
      profile,
      d: {
        ...profile.draft,
        id: 'SYN-stack-' + id(),
        layers: example ? profile.draft.layers : [],
        cases: tests ? profile.examples : [],
      },
      index: 0,
      s,
      dirty: true,
    });
    nav(0);
  }
  function apply() {
    task<Applied>(
      {
        action: 'apply',
        draft: {
          ...d,
          layers: d.layers.map((l) => (l.evidence ? { ...l, evidence: physical(l.evidence) } : l)),
          cases: d.cases.map((c) => ({
            ...c,
            inputs: physical(c.inputs),
            context: physical(c.context),
          })),
        },
      },
      (w) => {
        put({ ...state!, w, dirty: false, saved: false });
        collapse();
      },
    );
  }
  async function save(action: string) {
    if (!w || busy) return;
    const n = ++epoch.current;
    wait(true);
    fail('');
    msg('');
    try {
      const response = await request('g2', { action, digest: w.digest });
      if (n !== epoch.current) return;
      if (action === 'save') {
        const saved = (await response.json()).saved;
        if (n === epoch.current) {
          put({ ...state!, saved: true });
          msg('Saved · ' + saved);
        }
      } else {
        const name = await browserDownload(response);
        if (n === epoch.current) msg('Sent to browser · ' + name);
      }
    } catch (e) {
      if (n === epoch.current) fail(String(e));
    } finally {
      if (n === epoch.current) wait(false);
    }
  }
  const status = (dirty ? (state.w ? 'Stale' : 'Draft') : 'Applied') + ' · r' + d.revision;
  return (
    <>
      {archive && (
        <DesignHistory
          mode={mode}
          close={() => history(false)}
          duplicate={(v) => {
            if (
              v.scenario.mode !== mode ||
              !confirm(
                'Replace this draft with a new scenario? Supplied values become provisional assumptions.',
              )
            )
              return;
            put({
              profile,
              d: { ...structuredClone(v.scenario), revision: 1, id: 'SYN-stack-' + id() },
              s: { ...s, ...v.sources },
              index: 0,
              dirty: true,
            });
            history(false);
            nav(0);
          }}
        />
      )}
      <dialog
        ref={panel}
        className="confirm06"
        aria-label="G1 mat preview"
        onClose={() => preview(undefined)}
        onKeyDown={(e) => e.stopPropagation()}
      >
        {pending && (
          <>
            <small>G1 → G2　/　FROZEN MAT · 1.0.0</small>
            <h2>Add a conceptual layer with A up?</h2>
            <p className="scope06" style={{ overflowWrap: 'anywhere' }}>
              {pending.handoff.mat} · {pending.digest}
            </p>
            {Object.entries(pending.handoff.evidence).map(
              ([k, { entry }]) =>
                entry &&
                entry.value != null &&
                !Array.isArray(entry.value) && (
                  <div key={k}>
                    {human(k)} · {String(entry.value)} {entry.unit} · {entry.origin}
                  </div>
                ),
            )}
            <p>
              Only the selected synthetic mat is linked. Missing observations stay unavailable.
              Stacking does not establish composite performance.
            </p>
            <footer>
              <button onClick={() => panel.current?.close()}>Cancel</button>
              <button
                className="primary"
                onClick={() => {
                  panel.current?.close();
                  acceptLayer(pending);
                }}
              >
                Add layer
              </button>
            </footer>
          </>
        )}
      </dialog>
      <div className="commands gTools g2tools">
        <button onClick={() => replace(false)}>New stack</button>
        <button
          title="Restore two illustrative G1 layers without test inputs"
          onClick={() => replace(true)}
        >
          Example layers
        </button>
        <button onClick={() => replace(true, true)}>Load test example</button>
        <button className="primary" disabled={busy || !l} onClick={apply}>
          <Icon name="run" />
          Apply / Calculate
        </button>
        <button
          disabled={!dirty || !state.w || busy}
          onClick={() => {
            if (state.w && confirm('Discard changes since last apply?'))
              put({ ...state, d: state.w.scenario, index: 0, dirty: false });
          }}
        >
          Reset draft
        </button>
        <button disabled={!w || busy || state.saved} onClick={() => save('save')}>
          {state.saved && !dirty ? 'Saved' : 'Save design'}
        </button>
        <button disabled={busy} onClick={() => history(true)}>
          Design history
        </button>
        <button disabled={!w || busy} onClick={() => save('md')}>
          Export summary
        </button>
        <button disabled={!w || busy} onClick={() => save('zip')}>
          Export ZIP
        </button>
        <span className="spacer" />
        <strong className={dirty ? 'caution' : 'ok'}>{status}</strong>
      </div>
      {error && (
        <div role="alert">
          {error}
          <button onClick={() => fail('')}>Dismiss</button>
        </div>
      )}
      <div className="workspace studio membrane">
        <nav
          aria-label="Membrane explorer"
          hidden={!props.left}
          className="side first gNav"
          style={{ width: narrow ? undefined : props.lw }}
        >
          <div className="strip">
            G-Series
            <span className="spacer" />
            <button aria-label="Close membrane explorer" onClick={() => props.showLeft(false)}>
              ×
            </button>
          </div>
          <GTree active="G2" go={props.switchG}>
            {stages.map((title, i) => (
              <button
                key={title}
                aria-current={i === stage ? 'page' : undefined}
                onClick={() => nav(i)}
                onKeyDown={(e) => {
                  if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
                    e.preventDefault();
                    const j =
                      (i + (e.key === 'ArrowDown' ? 1 : -1) + stages.length) % stages.length;
                    nav(j);
                    e.currentTarget.parentElement!.querySelectorAll('button')[j].focus();
                  }
                }}
              >
                <code>0{i + 1}</code>
                <span>
                  {title}
                  <small>
                    {
                      [
                        'Stack & faces',
                        'Layer properties',
                        'Signed pressure',
                        'Head & ramp',
                        'Sibling coupons',
                        'Applied cases',
                      ][i]
                    }
                  </small>
                </span>
              </button>
            ))}
          </GTree>
          <div className="gMeta">
            <b>Scenario</b>
            <br />
            Conceptual stack · no fabrication assumed.
          </div>
        </nav>
        {props.left && !narrow && (
          <Split side="left" value={props.lw} max={props.lmax} resize={props.leftSize} />
        )}
        <main ref={main} tabIndex={-1}>
          {detail ? (
            <RecordDetail
              {...{ c: detail, w, cat, back: () => review(undefined), library: props.library }}
            />
          ) : (
            <div className="gCanvas">
              <div className="tag">G2　/　Membrane Design Studio　/　Scenario</div>
              <h1>{stages[stage]}</h1>
              {dirty && state.w && (
                <p className="gReason">
                  Revision {state.w.scenario.revision} is stale. Apply to refresh results.
                </p>
              )}
              {stage === 5 ? (
                <ResultGrid {...{ w, inspect }} />
              ) : stage >= 2 ? (
                <Analysis
                  {...{ c, d, w, choose, stage, dark: !props.paper, invert: props.invert, inspect }}
                />
              ) : stage === 0 ? (
                <StackDrawing {...{ d, s, index, pick, move, flip }} />
              ) : l ? (
                <Evidence
                  l={w?.scenario.layers[index] || l}
                  s={s}
                  select={(m) => props.library(m)}
                />
              ) : (
                <button onClick={() => nav(0)}>Select a layer first</button>
              )}
            </div>
          )}
        </main>
        {props.right && !narrow && (
          <Split side="right" value={props.rw} max={props.rmax} resize={props.rightSize} />
        )}
        <aside
          className="side"
          hidden={!props.right}
          style={{ width: narrow ? undefined : props.rw }}
        >
          <div className="strip">
            Design inspector
            <span className="spacer" />
            <button aria-label="Close design inspector" onClick={() => props.showRight(false)}>
              ×
            </button>
          </div>
          <div className="gInspect" ref={ins}>
            <div className="insstate">{status} · Scenario</div>
            {stage === 5 ? (
              <div className="pad">
                <b>{d.cases.length} cases</b>
                {d.cases.map((v) => (
                  <p key={v.id}>
                    <button
                      onClick={() => {
                        choose(v.id);
                        nav(stageFor(v.model));
                      }}
                    >
                      {v.model} · {v.condition}
                    </button>
                  </p>
                ))}
              </div>
            ) : stage >= 2 ? (
              <CaseControls
                {...{
                  c,
                  d,
                  cat,
                  stage,
                  add: (v) => change(v, true),
                  change: (v) => change(v),
                  choose,
                }}
              />
            ) : (
              <LayerControls
                {...{
                  profile,
                  pick,
                  d,
                  s,
                  index,
                  add,
                  update,
                  cat,
                  load,
                  rows,
                  source,
                  select,
                  busy,
                }}
              />
            )}
          </div>
        </aside>
      </div>
      <section className="output">
        {drawer && <Split side="output" value={props.dh} max={props.dmax} resize={props.depth} />}
        <div className="bar">
          {['All results', 'Qualifications', 'Citations', 'History & files'].map((k) => (
            <button
              key={k}
              aria-expanded={drawer === k}
              onClick={() => {
                collapse();
                open(drawer === k ? '' : k);
              }}
            >
              {k}
            </button>
          ))}
        </div>
        {drawer && (
          <div className="drawer" style={{ height: props.dh }}>
            {drawer === 'All results' ? (
              <ResultGrid {...{ w, inspect }} />
            ) : drawer === 'History & files' ? (
              <div className="actions">
                <button disabled={busy} onClick={() => history(true)}>
                  Open history
                </button>
                <button disabled={!w || busy} onClick={() => save('zip')}>
                  Complete ZIP
                </button>
                <button disabled={!w || busy} onClick={() => save('md')}>
                  Markdown
                </button>
              </div>
            ) : drawer === 'Citations' ? (
              <>
                {d.cases.length === 0 && <p>Add a test case to inspect sources.</p>}
                {d.cases.map((v) => (
                  <p key={v.id}>
                    <button onClick={() => inspect(v)}>
                      {v.model} · {v.condition}
                    </button>{' '}
                    {cat.pages[v.model].card.reference}
                  </p>
                ))}
              </>
            ) : !w ? (
              'Apply to review warnings.'
            ) : (
              w.scenario.cases.map((v) => {
                const o = w.records[v.id]?.calculation.outputs[v.model];
                return (
                  <p key={v.id}>
                    {v.model} · {v.condition} ·{' '}
                    {o
                      ? [o.reason, o.support, o.calibration, ...o.warnings, ...o.limitations]
                          .filter(Boolean)
                          .map((x) => human(x!))
                          .join(' · ')
                      : w.blocked[v.id]}
                  </p>
                );
              })
            )}
          </div>
        )}
      </section>
      <footer>
        <span>G2 · Core 0.1.1</span>
        <span>
          {d.layers.length} layers · {d.cases.length} conditions
        </span>
        <span>Scenario</span>
        <span role="status">{busy ? 'Working…' : message || status}</span>
      </footer>
    </>
  );
}
