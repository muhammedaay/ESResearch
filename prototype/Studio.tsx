import { GTree } from './GTree';
import { submit, original, jet } from './Scenario';
import { WorkflowHistory } from './WorkflowHistory';
import { browserDownload } from './Downloads';
import { request } from './domain';
import { useEffect, useRef, useState } from 'react';
import { api, Catalog, Mode, Inputs, Entry, Snapshot, Output, human, fmt, display } from './domain';
import { Scenario, Profile, blank, ScenarioEditor, labels, stages, groups } from './Scenario';
import { ProcessDrawing, reading } from './ProcessDrawing';
import { Article } from './Article';
import { Literature } from './Literature';
import { Tabs, Icon, Split } from './Instrument';
import { Exploration, Axes, defaults, evaluateSeries, Series } from './Exploration';
import './studio.css';

type Proposal = {
  model: string;
  declaration: string;
  entry: Entry;
  run: string;
  record_sha256: string;
  science_sha256: string;
  support: string;
  limitations: string[];
  warnings: string[];
};
export type Workflow = {
  workflow: string;
  created: string;
  digest: string;
  balance?: {
    mass: number;
    complete: boolean;
    solvent: number;
    missing: number;
    rows: { label: string; role: string; mass?: Inputs[string]; volume?: Inputs[string] }[];
  };
  scenario: Scenario;
  models: string[];
  records: Record<string, Snapshot>;
  axes: Record<string, Axes>;
  errors: Record<string, string>;
  failures: Record<string, Record<string, string>>;
  offers: Record<string, Proposal>;
  transfers: Record<string, Proposal>;
};
type State = { applied?: Scenario; draft: Scenario; w?: Workflow; dirty: boolean; saved?: boolean };
type Props = {
  switchG: (s: string) => void;
  cat: Catalog;
  mode: Mode;
  active: boolean;
  paper: boolean;
  invert: () => void;
  library: (q: string) => void;
  copy: (id: string, inputs: Inputs) => void;
  narrow: boolean;
  left: boolean;
  right: boolean;
  showLeft: (v: boolean) => void;
  showRight: (v: boolean) => void;
  lw: number;
  rw: number;
  leftSize: (x: number) => void;
  rightSize: (x: number) => void;
  lmax: number;
  rmax: number;
  dh: number;
  dmax: number;
  depth: (x: number) => void;
  collapse: () => void;
};
const warnings = (w: Workflow) =>
  w.models.flatMap((m) => {
    const o = w.records[m]?.calculation.outputs[m];
    return (o ? [o.reason, ...o.warnings, ...o.limitations] : Object.values(w.failures[m]))
      .filter(Boolean)
      .map((x) => m + ' · ' + human(x!));
  });
const title = (cat: Catalog, m: string) =>
  (
    ({
      'M01.loading': 'Added-solvent loading',
      'M01.wt': 'Closed charge · wt%',
      'M01.wv': 'Final concentration',
      'M05.field': 'Mean field magnitude',
      'M07.basis': 'Net basis weight',
      'M07.thickness': 'Scenario thickness',
    }) as Record<string, string>
  )[m] || cat.pages[m].title;
function value(m: string, o: Output) {
  if (typeof o.value === 'number' && m === 'M01.loading') return [fmt(o.value), 'mg/mL'];
  if (typeof o.value === 'number' && m === 'M01.wt') return [fmt(o.value), 'wt%'];
  if (typeof o.value === 'number' && m === 'M05.field') return [fmt(o.value / 1000), 'kV/m'];
  if (typeof o.value === 'number' && m === 'M07.thickness') return [fmt(o.value * 1e6), 'µm'];
  return [o.value === null ? '—' : display(o).slice(0, -o.unit.length - 1), o.unit];
}
function Results({
  cat,
  w,
  models,
  inspect,
}: {
  cat: Catalog;
  w?: Workflow;
  models: string[];
  inspect: (m: string) => void;
}) {
  return (
    <div className="scroll gResults">
      <table aria-label="Process results">
        <thead>
          <tr>
            {['Result', 'Value', 'Unit', 'Availability', 'Evidence', 'Model'].map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {models.map((m) => {
            const o = w?.records[m]?.calculation.outputs[m];
            const [v, u] = o ? value(m, o) : ['—', cat.pages[m].card.unit];
            return (
              <tr key={m}>
                <td>
                  <button className="plain" onClick={() => inspect(m)}>
                    {title(cat, m)}
                  </button>
                </td>
                <td>
                  <b>{v}</b>
                </td>
                <td>{u}</td>
                <td className={o?.availability === 'available' ? 'ok' : 'caution'}>
                  {m === 'M05.ratio' &&
                  w &&
                  !Object.keys(w.scenario.inputs).some(
                    (k) => k.startsWith('ref_') || k.startsWith('test_'),
                  )
                    ? 'Optional · not run'
                    : o
                      ? human(o.availability)
                      : w
                        ? 'Input error'
                        : 'Draft'}
                </td>
                <td>
                  {o ? human(o.evidence_class) : '—'}
                  <br />
                  <small>{o && human(o.support)}</small>
                </td>
                <td>
                  <button onClick={() => inspect(m)}>{m}</button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
function CheckLog({ rec }: { rec?: Snapshot }) {
  const checks = rec?.input.inputs.checks;
  if (!rec || !checks || !Array.isArray(checks.value)) return null;
  return (
    <details>
      <summary>
        Recorded checks · {checks.value.length} · {human(checks.verification)}
      </summary>
      {checks.value.map(({ at, outcome }, i) => (
        <p key={i}>
          {at} · {reading(rec.input.inputs, at)} · {rec.calculation.normalized[at]?.value ?? '—'} s
          · {human(outcome)}
        </p>
      ))}
      <p>Readiness requires a later confirming pass. Missing checks add no bound.</p>
    </details>
  );
}
function Review({
  cat,
  w,
  m,
  back,
  copy,
  library,
  canCopy,
}: {
  cat: Catalog;
  w?: Workflow;
  m: string;
  back: () => void;
  copy: Props['copy'];
  library: Props['library'];
  canCopy: boolean;
}) {
  const [tab, set] = useState('Record');
  const rec = w?.records[m],
    o = rec?.calculation.outputs[m],
    page = cat.pages[m];
  return (
    <div className="model">
      <div className="strip">
        <button onClick={back}>← Back to G1</button> {m} · v{page.card.version} · Read only
      </div>
      <Tabs
        label="Applied model"
        names={['Record', 'Derivation', 'Literature']}
        active={tab}
        change={set}
      >
        <article>
          <h1>{page.title}</h1>
          {o && rec ? (
            <>
              <h2>{display(o)}</h2>
              <b>
                {[o.availability, o.support, o.evidence_class, o.calibration]
                  .map(human)
                  .join(' · ')}
              </b>
              {o.reason && <p className="caution">{human(o.reason)}</p>}
              <p>{o.model.assumptions}</p>
              <p>{o.model.reference}</p>
              {[...o.warnings, ...o.limitations].map((x, i) => (
                <p key={i}>{human(x)}</p>
              ))}
              <p>
                {Object.entries(o.qualifiers)
                  .map(([k, v]) => human(k) + ' · ' + human(String(v)))
                  .join(' / ')}
              </p>
              <h3>Consulted sources</h3>
              {Object.entries(o.dependencies).map(([k, e]) => (
                <p key={k}>
                  {labels[k] || k} · {e.source || 'Missing'} · {e.origin || '—'} / {e.verification}
                </p>
              ))}
              <button disabled={!canCopy} onClick={() => copy(m, rec.input.inputs)}>
                Copy to M-Series draft…
              </button>
              <details>
                <summary>Canonical input</summary>
                <pre>{JSON.stringify(rec.input, null, 2)}</pre>
              </details>
              <details>
                <summary>Complete record · {rec.record_sha256.slice(0, 12)}</summary>
                <pre>{JSON.stringify(rec, null, 2)}</pre>
              </details>
            </>
          ) : (
            <p>{w ? JSON.stringify(w.failures[m]) : 'Apply a scenario to inspect its record.'}</p>
          )}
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
function Chart({
  rec,
  axes,
  dark,
  invert,
}: {
  rec: Snapshot;
  axes: Axes;
  dark: boolean;
  invert: () => void;
}) {
  const [range, update] = useState(() => defaults(axes)),
    [series, show] = useState<Series>(),
    [busy, loading] = useState(false),
    [error, fail] = useState('');
  async function scan() {
    loading(true);
    fail('');
    try {
      show(await evaluateSeries(rec, range));
    } catch (e) {
      fail(String(e));
    } finally {
      loading(false);
    }
  }
  useEffect(() => {
    scan();
  }, []);
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <Exploration
        axes={axes}
        dark={dark}
        light={invert}
        range={range}
        series={series}
        busy={busy}
        update={(v) => {
          update(v);
          show(undefined);
        }}
        scan={scan}
      />
    </>
  );
}
function Consent({
  offer,
  accept,
  target,
  disabled,
}: {
  offer: Proposal;
  accept: () => void;
  target: string;
  disabled: boolean;
}) {
  const [yes, confirm] = useState(false);
  return (
    <section className="gOffer">
      <b>
        {offer.model} → {labels[target]}
      </b>
      <p>
        {reading({ [target]: offer.entry }, target)} · derived / provisional ·{' '}
        {human(offer.support)}
      </p>
      <details>
        <summary>Source record · {offer.record_sha256.slice(0, 12)}</summary>
        <pre>{JSON.stringify(offer, null, 2)}</pre>
      </details>
      <label>
        <input type="checkbox" checked={yes} onChange={(e) => confirm(e.target.checked)} />{' '}
        {offer.declaration}
      </label>
      <button disabled={!yes || disabled} onClick={accept}>
        Accept transfer · {target === 'dry_mass' ? 'net mass' : 'feed solids'}
      </button>
    </section>
  );
}
const summaries = [
  ['polymer_mass', 'charged_volume', 'final_volume'],
  ['rotation_rate', 'observation_end', 'rule'],
  ['voltage', 'gap', 'pump_setting'],
  ['feed_flow', 'capture', 'dry_mass'],
];
export function Studio(props: Props) {
  const { mode, active, cat, narrow, showLeft, showRight, collapse } = props;
  const [archive, history] = useState(false);
  const [p, profile] = useState<Profile>(),
    [states, store] = useState<Partial<Record<Mode, State>>>({});
  const [stage, select] = useState(0),
    [model, inspect] = useState(''),
    [drawer, open] = useState(''),
    [axis, choose] = useState('');
  const [busy, loading] = useState(false),
    [message, msg] = useState(''),
    [error, fail] = useState('');
  const epoch = useRef(0),
    main = useRef<HTMLElement>(null),
    inspector = useRef<HTMLDivElement>(null);
  const state = states[mode],
    d = state?.draft,
    w = state?.w,
    dirty = state?.dirty;
  const fresh = !!w && !dirty && !Object.keys(w.errors).length && !Object.keys(w.failures).length;
  function reset(draft: Scenario) {
    return { draft, dirty: true };
  }
  useEffect(() => {
    if (!active || p) return;
    let live = true;
    api<Profile>('g1-profile')
      .then((x) => {
        if (live) {
          profile(x);
          store({
            teaching: reset(blank('teaching', x.version)),
          });
        }
      })
      .catch((e) => fail(String(e)));
    return () => {
      live = false;
    };
  }, [active, p]);
  useEffect(() => {
    epoch.current++;
    loading(false);
    msg('');
    fail('');
    inspect('');
    open('');
    choose('');
  }, [active, mode]);
  useEffect(() => {
    main.current?.scrollTo(0, 0);
    inspector.current?.scrollTo(0, 0);
  }, [stage, model]);
  function put(next: State) {
    epoch.current++;
    loading(false);
    fail('');
    msg('');
    store((prev) => ({ ...prev, [mode]: next }));
  }
  function change(next: Scenario) {
    if (!state) return;
    put({
      ...state,
      draft: { ...next, revision: state.dirty ? next.revision : next.revision + 1 },
      dirty: true,
    });
  }
  function navigate(i: number) {
    if (i === 5 && d && w && !dirty && !Object.keys(d.inputs).some((k) => k.startsWith('ref_'))) {
      const values = jet(w.scenario, 'ref');
      if (Object.keys(values).length) change({ ...d, inputs: { ...d.inputs, ...values } });
    }
    select(i);
    inspect('');
    open('');
    choose('');
    collapse();
    main.current?.focus();
  }
  async function execute(task: () => Promise<() => void>) {
    const token = ++epoch.current;
    loading(true);
    msg('');
    fail('');
    try {
      const finish = await task();
      if (token === epoch.current) finish();
    } catch (e) {
      if (token === epoch.current) fail(String(e));
    } finally {
      if (token === epoch.current) loading(false);
    }
  }
  function apply(target?: string) {
    if (!d || busy) return;
    if (
      !target &&
      !dirty &&
      w &&
      Object.keys(w.transfers).length &&
      !window.confirm(
        'Reapply without the accepted transfers? Review and confirm them again afterwards.',
      )
    )
      return;
    execute(async () => {
      const next = await api<Workflow>(
        target ? 'g1-transfer' : 'g1-apply',
        target ? { target, confirmed: true, digest: w?.digest } : submit(d),
      );
      return () => {
        put({ applied: d, draft: d, w: next, dirty: false });
        inspect('');
        collapse();
        open('');
        msg(target ? 'Transfer applied · derived' : 'Applied · r' + d.revision);
      };
    });
  }
  useEffect(() => {
    if (!active || archive) return;
    function key(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        apply();
      }
      if (e.key === 'Escape') {
        collapse();
        open('');
        inspect('');
      }
    }
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });
  if (!active) return null;
  if (!p || !state || !d) return <p role="status">{error || 'Opening G1…'}</p>;
  const all = p.models,
    sectionModels = (n: number) =>
      n === 4
        ? all
        : n === 5
          ? ['M05.ratio']
          : n === 2
            ? ['M05.field']
            : all.filter((m) => groups[n].includes(m.slice(0, 3))),
    models = sectionModels(stage);
  const available = (ids: string[]) =>
    ids.filter((m) => w?.records[m]?.calculation.outputs[m].availability === 'available').length;
  const status = dirty
    ? w
      ? 'Stale · showing r' + w.scenario.revision
      : 'Draft · apply to calculate'
    : fresh
      ? 'Applied · r' + d.revision
      : 'Applied with input errors';
  const draws = w?.scenario.inputs || {};
  const gaps = w
    ? models
        .map((m) => {
          const missing = p.roles[m].filter(
            (k) =>
              !['closed_charge', 'complete_inventory'].includes(k) &&
              !k.startsWith('?') &&
              !k.includes('*') &&
              !draws[k] &&
              !w.transfers[k],
          );
          return { m, missing };
        })
        .filter(
          (x) =>
            (x.m !== 'M05.ratio' || stage === 5) &&
            x.missing.length &&
            w.records[x.m]?.calculation.outputs[x.m].availability === 'blocked',
        )
    : [];
  const axes = models.filter((m) => Object.keys(w?.axes[m] || {}).length);
  const chart = axes.includes(axis) ? axis : axes[0];
  const accepted = Object.keys(w?.transfers || {});
  const issues = w ? warnings(w) : [];
  function replace(example: boolean) {
    if (
      (w ||
        Object.keys(d!.inputs).length ||
        Object.keys(d!.context).length ||
        (['batch', 'lot', 'run', 'mat'] as const).some((k) => !d![k].endsWith(d!.id.slice(4)))) &&
      !window.confirm('Replace this scenario draft? Unsaved changes will be lost.')
    )
      return;
    const draft = blank(mode, p!.version);
    put(reset(example ? { ...draft, ...structuredClone(p!.sample) } : draft));
    navigate(0);
  }
  function save(action: string) {
    if (!fresh || busy || !w || !state) return;
    execute(async () => {
      const response = await request('g1-applied', { digest: w.digest, action });
      if (action === 'save') {
        const { saved } = await response.json();
        return () => {
          put({ ...state, saved: true });
          msg('Saved · ' + saved);
        };
      }
      const name = await browserDownload(response);
      return () => msg('Sent to browser · ' + name);
    });
  }
  const table = (
    <Results
      cat={cat}
      w={w}
      models={models}
      inspect={(m) => {
        inspect(m);
        collapse();
        open('');
      }}
    />
  );
  return (
    <>
      {archive && (
        <WorkflowHistory
          mode={mode}
          cat={cat}
          close={() => history(false)}
          duplicate={(source) => {
            if (
              source.scenario.mode !== mode ||
              !window.confirm(
                'Copy supplied quantities as provisional assumptions? Derived values and transfers must be regenerated. The original stays read only.',
              )
            )
              return;
            const draft = blank(mode, p.version);
            const context = original(source.scenario.context);
            const legacy = Object.keys({ ...source.scenario.inputs, ...context }).some(
              (k) => k.startsWith('component') && !context['component_role.' + k.split('.')[1]],
            );
            if (
              legacy &&
              !confirm(
                'Older records do not distinguish solvents and additives. Review each row and remove any duplicate solvent total before Run. Start the copy with rows labelled Solvent?',
              )
            )
              return;
            put(
              reset({
                ...draft,
                inputs: original(source.scenario.inputs),
                context,
              }),
            );
            history(false);
            navigate(0);
          }}
        />
      )}
      <div className="commands gTools">
        <button onClick={() => replace(false)}>New scenario</button>
        <button onClick={() => replace(true)}>Load example</button>
        <button
          className="primary"
          disabled={busy}
          title="Apply / Calculate · ⌘ Enter"
          onClick={() => apply()}
        >
          <Icon name="run" />
          Apply / Calculate
        </button>
        <button
          disabled={!dirty || !w || busy}
          onClick={() => {
            if (w && window.confirm('Discard draft changes and restore applied inputs?'))
              put({ ...state, draft: state.applied || w.scenario, dirty: false });
          }}
        >
          Reset draft
        </button>
        <button disabled={!fresh || busy || state.saved} onClick={() => save('save')}>
          <Icon name="save" />
          {state.saved && !dirty ? 'Saved' : 'Save workflow'}
        </button>
        <button disabled={busy} onClick={() => history(true)}>
          <Icon name="clock" />
          Workflow history
        </button>
        <button disabled={!fresh || busy} onClick={() => save('md')}>
          Export summary
        </button>
        <button disabled={!fresh || busy} onClick={() => save('zip')}>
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
      <div className="workspace studio">
        <nav
          aria-label="Process explorer"
          className="side first gNav"
          hidden={!props.left}
          style={{ width: narrow ? undefined : props.lw }}
        >
          <div className="strip">
            G-Series
            <span className="spacer" />
            <button aria-label="Close process explorer" onClick={() => showLeft(false)}>
              ×
            </button>
          </div>
          <GTree active="G1" go={props.switchG}>
            {stages.map((s, i) => {
              const ids = sectionModels(i);
              return (
                <button
                  key={s}
                  aria-current={stage === i ? 'page' : undefined}
                  onClick={() => navigate(i)}
                  onKeyDown={(e) => {
                    if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
                      e.preventDefault();
                      const n =
                        (i + (e.key === 'ArrowDown' ? 1 : stages.length - 1)) % stages.length;
                      navigate(n);
                      (
                        e.currentTarget.parentElement?.querySelectorAll('button')[n] as HTMLElement
                      )?.focus();
                    }
                  }}
                >
                  <code>{i === 5 ? '⇄' : i === 4 ? 'Σ' : '0' + (i + 1)}</code>
                  <span>
                    {s}
                    <small>
                      {w
                        ? available(ids) + ' / ' + ids.length + ' available'
                        : ids.length + (ids.length === 1 ? ' output' : ' outputs')}
                    </small>
                  </span>
                </button>
              );
            })}
          </GTree>
          <div className="gMeta">
            <b>Scenario</b>
            <br />
            Draft revision {d.revision}
            <p>One polymer · single mat</p>
          </div>
        </nav>
        {props.left && !narrow && (
          <Split side="left" value={props.lw} max={props.lmax} resize={props.leftSize} />
        )}
        <main tabIndex={-1} ref={main}>
          {model ? (
            <Review
              key={model}
              m={model}
              cat={cat}
              w={w}
              back={() => inspect('')}
              canCopy={fresh}
              library={props.library}
              copy={props.copy}
            />
          ) : (
            <div className="gCanvas">
              <div className="tag">G1　/　Electrospinning Process Studio　/　Scenario</div>
              <h1>{stages[stage]}</h1>
              {w && !fresh && !dirty && (
                <div role="alert">
                  Review input errors before saving.{' '}
                  {Object.entries({
                    ...w.errors,
                    ...Object.assign({}, ...Object.values(w.failures)),
                  })
                    .map(([k, e]) => k + ' · ' + e)
                    .join(' / ')}
                </div>
              )}
              {stage < 4 ? (
                <>
                  <ProcessDrawing stage={stage} d={w?.scenario} records={w?.records || {}} />
                  <div className="gReadings">
                    {summaries[stage].map((k) => (
                      <div key={k}>
                        <small>{labels[k] || human(k)}</small>
                        <b>
                          {w?.transfers[k]
                            ? reading({ [k]: w.transfers[k].entry }, k) + ' · derived'
                            : reading({ ...draws, ...w?.scenario.context }, k)}
                        </b>
                      </div>
                    ))}
                  </div>
                </>
              ) : stage === 5 ? (
                <>
                  <p>Relative wet jet radius · B / A. No dry fiber diameter prediction.</p>
                  <div className="gReadings">
                    {['flow', 'current', 'tension'].map((k) => (
                      <div key={k}>
                        <small>{human(k)} · A → B</small>
                        <b>
                          {reading(draws, 'ref_' + k)} → {reading(draws, 'test_' + k)}
                        </b>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <p>
                  {w
                    ? available(all) + ' of 13 available · ' + w.digest.slice(0, 16)
                    : 'Apply to review all 13 outputs.'}
                  　Synthetic only · no experimental validation.
                </p>
              )}
              <div className="strip">
                Outcomes · {available(models)} / {models.length}
                <span className="spacer" />
                Select a result for evidence and literature
              </div>
              {table}
              {w &&
                models.map((m) => {
                  const o = w.records[m]?.calculation.outputs[m];
                  if (
                    m === 'M05.ratio' &&
                    !Object.keys(draws).some((k) => k.startsWith('ref_') || k.startsWith('test_'))
                  )
                    return null;
                  return o?.reason || w.failures[m] ? (
                    <p className="gReason" key={m}>
                      <b>{m}</b>
                      {' · '}
                      {o?.reason
                        ? explain(o.reason)
                        : Object.entries(w.failures[m])
                            .map(([k, v]) => k + ' · ' + v)
                            .join(' / ')}
                    </p>
                  ) : null;
                })}
              {!!gaps.length && (
                <details>
                  <summary>Missing required fields · {gaps.length} models</summary>
                  {gaps.map(({ m, missing }) => (
                    <p key={m}>
                      {m} · {missing.map((k) => labels[k] || human(k)).join(' / ')}
                    </p>
                  ))}
                  <p>
                    Check the physical conditions for this route. Other prerequisites may still
                    block a result.
                  </p>
                </details>
              )}
              {stage === 0 && (
                <div>
                  {w?.balance && (
                    <>
                      <h3>
                        Charge balance · {w.balance.complete ? 'total' : 'partial'}{' '}
                        {fmt(w.balance.mass)} g
                      </h3>
                      {w.balance.rows.map((r, n) => (
                        <p key={n}>
                          <b>{r.label}</b> · {r.role}　
                          {[r.mass, r.volume]
                            .map((e, j) =>
                              e
                                ? String(e.value) +
                                  ' ' +
                                  e.unit +
                                  (e.origin === 'derived' ? ' (derived)' : '')
                                : j
                                  ? 'volume unknown'
                                  : 'mass unknown',
                            )
                            .join(' / ')}
                        </p>
                      ))}
                      {w.balance.missing > 0 && (
                        <p>
                          Known solvent volume {fmt(w.balance.solvent)} mL · {w.balance.missing}{' '}
                          missing. Only an explicit total can replace the row route.
                        </p>
                      )}
                    </>
                  )}
                  <p>
                    Added solvent, other charged masses and final solution volume are independent. A
                    listed component without a mass is recorded as unknown for wt%.
                  </p>
                </div>
              )}
              {stage === 1 && <CheckLog rec={w?.records['M03.readiness']} />}
              {stage === 1 && (
                <p>
                  Recorded periods only. A confirmed check bounds an endpoint, without establishing
                  readiness for use.
                </p>
              )}
              {stage === 2 && (
                <button onClick={() => navigate(5)}>Compare process conditions</button>
              )}
              {stage === 5 && (
                <p>
                  Wet radius ratio only · Fridrikh Eq. 3 attributed by the model card. Primary
                  equation review pending.
                </p>
              )}
              {stage === 3 && (
                <p>
                  Predicted delivery and dry gravimetry stay separate. No automatic inverse
                  validation. SEM diameter distribution, orientation, true density, thickness,
                  advancing angle and throat geometry require separate evidence.
                </p>
              )}
              {stage === 4 && w && (
                <>
                  <h2>Applied inputs & lineage</h2>
                  <details>
                    <summary>Scenario · {w.scenario.id}</summary>
                    <pre>{JSON.stringify(w.scenario, null, 2)}</pre>
                  </details>
                </>
              )}
              {w && (
                <>
                  <details open={stage === 4}>
                    <summary>Scenario context & conversion inputs</summary>
                    {Object.keys(w.scenario.context).map((k) => (
                      <p key={k}>
                        {labels[k] || human(k)} · {reading(w.scenario.context, k)}
                      </p>
                    ))}
                  </details>
                  {(stage === 3 || stage === 4) && (
                    <>
                      <h3>Explicit handoffs</h3>
                      <p>
                        Omit the destination entry and apply to preview an available source. Editing
                        the scenario requires fresh consent.
                      </p>
                      {Object.entries(w.offers).map(([k, t]) => (
                        <Consent
                          key={w.digest + k}
                          target={k}
                          offer={t}
                          disabled={!fresh || busy}
                          accept={() => apply(k)}
                        />
                      ))}
                      {accepted.map((k) => (
                        <details key={k}>
                          <summary>
                            {dirty ? 'Previous' : 'Accepted'} · {k} from {w.transfers[k].model}
                          </summary>
                          <pre>{JSON.stringify(w.transfers[k], null, 2)}</pre>
                        </details>
                      ))}
                    </>
                  )}
                  {fresh && chart && stage !== 4 && (
                    <>
                      <div className="actions">
                        <b>Explore</b>
                        <select
                          aria-label="Sweep model"
                          value={chart}
                          onChange={(e) => choose(e.target.value)}
                        >
                          {axes.map((m) => (
                            <option key={m} value={m}>
                              {title(cat, m)}
                            </option>
                          ))}
                        </select>
                      </div>
                      <Chart
                        key={w.digest + chart}
                        rec={w.records[chart]}
                        axes={w.axes[chart]}
                        dark={!props.paper}
                        invert={props.invert}
                      />
                    </>
                  )}
                </>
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
            Scenario inspector
            <span className="spacer" />
            <button aria-label="Close scenario inspector" onClick={() => showRight(false)}>
              ×
            </button>
          </div>
          <div className="gInspect" ref={inspector}>
            <div className="insstate">{status} · Scenario</div>
            {stage === 4 ? (
              <div className="help">
                <h3>Applied snapshot</h3>
                <p>{w?.workflow || 'No applied revision'}</p>
                {stages.slice(0, 4).map((s, i) => (
                  <p key={s}>
                    <button onClick={() => navigate(i)}>Edit {s}</button>
                  </p>
                ))}
                <p>Transfer consent is valid only for the applied revision.</p>
              </div>
            ) : (
              <ScenarioEditor
                key={mode + d.id + stage}
                applied={w?.scenario}
                stage={stage}
                cat={cat}
                d={d}
                p={p}
                edit={change}
                errors={dirty ? {} : w?.errors || {}}
              />
            )}
          </div>
        </aside>
      </div>
      <section className="output">
        {drawer && <Split side="output" value={props.dh} max={props.dmax} resize={props.depth} />}
        <div className="bar">
          {['All results', 'Qualifications', 'Transfers'].map((n) => (
            <button
              key={n}
              aria-expanded={drawer === n}
              onClick={() => {
                collapse();
                open(n === drawer ? '' : n);
              }}
            >
              {n}
            </button>
          ))}
        </div>
        {drawer && (
          <div className="drawer" style={{ height: props.dh }}>
            {drawer === 'All results' ? (
              <Results
                cat={cat}
                w={w}
                models={all}
                inspect={(m) => {
                  inspect(m);
                  open('');
                }}
              />
            ) : drawer === 'Qualifications' ? (
              issues.length ? (
                issues.map((x, i) => <p key={i}>{x}</p>)
              ) : (
                'No issues to show.'
              )
            ) : (
              <>
                <button onClick={() => navigate(4)}>Review transfers in Results</button>
                <p>{accepted.join(', ') || 'No accepted transfers'}</p>
              </>
            )}
          </div>
        )}
      </section>
      <footer>
        <span>G1 · Core 0.1.1</span>
        <span>{stages[stage]}</span>
        <span>Scenario</span>
        <span role="status">{busy ? 'Working…' : message || status}</span>
      </footer>
    </>
  );
}
function explain(reason: string) {
  const [why, key] = reason.split(':');
  if (!key) return human(why);
  const name = labels[key] || human(key);
  if (why === 'missing' && key === 'full_retention')
    return 'Supply retained polymer mass or explicitly confirm full retention and provide the charged mass.';
  if (['complete_inventory', 'closed_charge', 'component_masses'].includes(key))
    return 'Supply polymer and each listed component mass, or component volume with density. Nominal wt% requires a complete charge.';
  return (
    (
      {
        missing: 'Supply ',
        verified_observation_required: 'Requires verified observation · ',
        confirm: 'Confirm ',
        positive_required: 'Must be positive · ',
        document_current_method: 'Document current method · ',
      } as Record<string, string>
    )[why]?.concat(name) || human(reason)
  );
}
