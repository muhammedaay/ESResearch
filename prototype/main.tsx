import app from './package.json';
import { Guide } from './Controls';
import { engineering } from './engineering';
import { Membrane } from './Membrane';
import { Library, Literature } from './Literature';
import { History } from './History';
import { Icon, Explorer, Split, Tabs } from './Instrument';
import { Schematic } from './Schematic';
import { Publication, Downloads } from './Downloads';
import { Article, content, math } from './Article';
import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  api,
  closePresence,
  Catalog,
  fmt,
  Mode,
  Snapshot,
  Inputs,
  Output,
  display,
  human,
  initial,
  physical,
} from './domain';
import { Editor } from './Editor';
import { Exploration, Axes, defaults, Range, Series, evaluateSeries } from './Exploration';
import 'katex/dist/katex.min.css';
import './style.css';
import { Simulation } from './Simulation';
import { Calibration } from './Calibration';
import { Studio } from './Studio';

function Evidence({ rec, out }: { rec: Snapshot; out: Output }) {
  return (
    <section className="record">
      <h2>Scientific record</h2>
      {out.warnings.map((w) => (
        <p key={w}>{w === 'Teaching illustration only.' ? 'Illustrative scenario only.' : w}</p>
      ))}
      <details>
        <summary>Consulted sources · {Object.keys(out.dependencies).length}</summary>
        {Object.entries(out.dependencies).map(([k, v]) => (
          <p key={k}>
            <b>{human(k)}</b> · {v?.source || 'Missing'}
            <br />
            {human(v?.origin || '—')} / {human(v?.verification || '—')}
          </p>
        ))}
        <p>
          Verification refers to transcription. Source identity and independence remain
          unauthenticated.
        </p>
      </details>
      <details>
        <summary>Raw record · {rec.science_sha256.slice(0, 12)}</summary>
        <pre tabIndex={0}>{JSON.stringify(rec, null, 2)}</pre>
      </details>
    </section>
  );
}
type State = {
  draft: Inputs;
  record?: Snapshot;
  applied?: Inputs;
  error?: string;
  axes?: Axes;
  range?: Range;
  series?: Series;
  scanError?: string;
  saved?: boolean;
};
type FileSet = { name: string; pub: Publication };
function App() {
  const [cat, catalog] = useState<Catalog>(),
    [group, lastGroup] = useState('G1'),
    [mode] = useState<Mode>('teaching'),
    [dark, theme] = useState(false),
    [paper, plotTheme] = useState(false);
  const [id, select] = useState('M05.field'),
    [view, show] = useState('Model'),
    [tab, pageTab] = useState('Analysis'),
    [ins, inspect] = useState('Inputs');
  const [states, store] = useState<Record<string, State>>({}),
    [busy, loading] = useState(''),
    [message, msg] = useState(''),
    [ended, end] = useState(false);
  const [exports, archive] = useState<FileSet[]>([]),
    [drawer, open] = useState('');
  const [width, setWidth] = useState(innerWidth),
    [height, setHeight] = useState(innerHeight),
    narrow = width < 1000;
  const [left, showLeft] = useState(!narrow),
    [right, showRight] = useState(!narrow);
  const [l, leftSize] = useState(220),
    [r, rightSize] = useState(310),
    [bottom, depth] = useState(170);
  const lmax = Math.floor(width * 0.24),
    rmax = Math.floor(width * 0.33),
    dmax = Math.max(104, Math.floor(height * 0.45));
  const lw = Math.min(l, lmax),
    rw = Math.min(r, rmax),
    dh = Math.min(bottom, dmax);
  const canvas = useRef<HTMLElement>(null),
    lock = useRef(false);
  const pages = Object.values(cat?.pages || {}),
    page = cat?.pages[id],
    studio = view === 'G1' || view === 'G2',
    model = view === 'Model',
    key = mode + id;
  const state = states[key],
    draft = state?.draft || (page ? initial(page, mode) : {}),
    rec = state?.record,
    out = rec?.calculation.outputs[id];
  const stale = !!rec && JSON.stringify(draft) !== JSON.stringify(state.applied);
  function patch(changes: Partial<State>) {
    store((prev) => ({ ...prev, [key]: { ...(prev[key] || { draft }), ...changes } }));
  }
  async function action(name: string, fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    loading(name);
    msg('');
    try {
      await fn();
    } catch (e) {
      msg(String(e));
    } finally {
      lock.current = false;
      loading('');
    }
  }
  async function scan(record: Snapshot, range: Range) {
    try {
      patch({ series: await evaluateSeries(record, range), scanError: undefined });
    } catch (e) {
      patch({ series: undefined, scanError: String(e) });
    }
  }
  async function run(inputs: Inputs) {
    try {
      const { record, axes } = await api<{ record: Snapshot; axes: Axes }>('apply', {
        model: id,
        mode,
        inputs: physical(inputs),
      });
      const range = defaults(axes);
      store((prev) => ({
        ...prev,
        [key]: { draft: prev[key]?.draft || inputs, record, axes, applied: inputs, range },
      }));
      await scan(record, range);
    } catch (e) {
      patch({ error: String(e) });
    }
  }
  useEffect(() => {
    action('Connecting', async () => {
      const c = await api<Catalog & { startG1?: boolean; startG2?: boolean }>('catalog');
      catalog(c);
      if (c.startG2) go('G2');
      else if (c.startG1) go('G1');
      await run(initial(c.pages[id], mode));
    });
  }, []);
  useEffect(() => {
    const resize = () => {
      setWidth(innerWidth);
      setHeight(innerHeight);
      if (innerWidth < 1000 !== narrow) {
        showLeft(narrow);
        showRight(narrow);
        open('');
      }
    };
    window.addEventListener('resize', resize);
    return () => window.removeEventListener('resize', resize);
  }, [narrow]);
  const activeView = useRef('');
  activeView.current = key + view;
  const [sourceQuery, find] = useState('');
  function library(q = '') {
    find(q);
    go('Library');
  }
  function collapse() {
    if (narrow) {
      showLeft(false);
      showRight(false);
    }
  }
  function go(next: string, section = 'Analysis') {
    if (next === 'G1' || next === 'G2') lastGroup(next);
    if (cat?.pages[next]) {
      select(next);
      show('Model');
      pageTab(section);
      inspect('Inputs');
    } else show(next);
    msg('');
    collapse();
    open('');
    canvas.current?.focus();
    canvas.current?.scrollTo(0, 0);
    canvas.current?.querySelector('[role=tabpanel]')?.scrollTo(0, 0);
  }
  function apply() {
    if (!page || !model || lock.current) return;
    collapse();
    pageTab('Analysis');
    canvas.current?.scrollTo(0, 0);
    canvas.current?.querySelector('[role=tabpanel]')?.scrollTo(0, 0);
    action('Running ' + id, () => run(draft));
  }
  const status = state?.error
    ? rec
      ? 'Rejected · previous result'
      : 'Draft rejected'
    : stale
      ? 'Stale · previous result'
      : rec
        ? 'Applied'
        : 'Draft · run to apply';
  const ready = !!rec && !stale && !state.error && !busy;
  const warnings = out ? [out.reason, ...out.warnings, ...out.limitations].filter(Boolean) : [];
  const result =
    out && id === 'M05.field' && typeof out.value === 'number' && out.unit === 'V/m'
      ? fmt(out.value / 1000) + ' kV/m'
      : out
        ? typeof out.value === 'number'
          ? engineering(out.value, out.unit)
          : display(out)
        : '';
  const details = out && (
    <>
      <strong className="summary">
        {[out.availability, out.support, out.evidence_class, out.calibration]
          .map(human)
          .join(' · ')}
      </strong>
      {out.reason && <p className="caution">{human(out.reason)}</p>}
      {Object.entries(out.qualifiers).map(([k, v]) => (
        <p key={k}>
          {human(k)} · {human(String(v))}
        </p>
      ))}
    </>
  );
  const evidence =
    out && rec ? (
      <>
        <p>
          {status} · {display(out)}
        </p>
        {details}
        <h3>Limits</h3>
        {out.limitations.map((s) => (
          <p key={s}>{human(s)}</p>
        ))}
        <Evidence rec={rec} out={out} />
      </>
    ) : (
      <p>Run a calculation to inspect evidence.</p>
    );
  const results =
    rec && out ? (
      <div className="scroll">
        <table aria-label="Calculation results">
          <caption>Scenario · {status}</caption>
          <thead>
            <tr>
              {['Model', 'Value or bound', 'Unit', 'Availability', 'Support', 'Action'].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{id}</td>
              <td>{display(out).replace(' ' + out.unit, '')}</td>
              <td>{out.unit}</td>
              <td>{human(out.availability)}</td>
              <td>{human(out.support)}</td>
              <td>
                <button onClick={() => go(id, 'Record')}>Inspect</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    ) : (
      <p>Run this model to see results.</p>
    );
  if (ended)
    return (
      <main>
        <h1>Session closed</h1>
        <p>You can close this tab.</p>
      </main>
    );
  return (
    <div
      className={'app' + (dark ? ' dark' : '') + (paper ? ' lightplot' : '')}
      onKeyDown={(e) => {
        if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && model) {
          e.preventDefault();
          apply();
        }
        if (e.key === 'Escape' && !document.querySelector('dialog[open]')) {
          collapse();
          open('');
        }
      }}
    >
      <header>
        <b>
          <Icon name="signal" />
          ESResearch
        </b>
        <span className="crumb"> /　Instrument Workbench　/　{model ? id : view}</span>
        <span className="spacer" />
        <Guide />
        <small className="qualification">Scenario calculation · not experimental validation</small>
        <button
          aria-label="Neutral Graphite"
          aria-pressed={dark}
          title={dark ? 'Switch to Instrument Light' : 'Switch to Neutral Graphite'}
          onClick={() => theme(!dark)}
        >
          <Icon name="moon" />
          {dark ? 'Graphite' : 'Light'}
        </button>
        <button
          disabled={!cat}
          title="Open another tab in this session. Temporary studies are shared."
          onClick={() => window.open(location.pathname, '_blank')}
        >
          New tab
        </button>
        <button
          title="Close all tabs in this session. Closing the last tab also ends it automatically."
          disabled={!!busy || !cat}
          onClick={() =>
            action('Closing', async () => {
              await api('quit');
              closePresence();
              end(true);
            })
          }
        >
          <Icon name="power" />
          End session
        </button>
      </header>
      <div className="commands">
        <button
          hidden={view === 'Calibration' || view === 'Simulation'}
          title="Toggle explorer"
          aria-pressed={left}
          onClick={() => {
            showLeft(!left);
            if (narrow) {
              showRight(false);
              open('');
            }
          }}
        >
          <Icon name="tree" />
          Explorer
        </button>
        <button aria-pressed={model} onClick={() => go(id)}>
          <Icon name="grid" />
          M-Series
        </button>
        <button aria-pressed={studio} disabled={!cat} onClick={() => go(group)}>
          G-Series
        </button>
        <button aria-pressed={view === 'Simulation'} onClick={() => go('Simulation')}>
          <Icon name="grid" />
          Simulation
        </button>
        <button aria-pressed={view === 'Calibration'} onClick={() => go('Calibration')}>
          <Icon name="signal" />
          Calibration
        </button>
        <button aria-pressed={view === 'Library'} onClick={() => library()}>
          <Icon name="book" />
          Library
        </button>
        <button
          aria-pressed={view === 'History'}
          onClick={() => go('History')}
          title="Open, replay or compare saved runs"
        >
          <Icon name="clock" />
          Run history
        </button>
        <span className="rule" />
        {model && (
          <>
            <button
              className="primary"
              disabled={!!busy || !page}
              title="Apply draft (⌘ / Ctrl + Enter)"
              onClick={apply}
            >
              <Icon name="run" />
              Run
            </button>
            <button
              title={ready ? 'Archive immutable snapshot' : 'Apply the draft first'}
              disabled={!ready || state?.saved}
              onClick={() =>
                action('Saving ' + id, async () => {
                  await api('save', { digest: rec!.record_sha256 });
                  patch({ saved: true });
                  if (activeView.current === key + view) {
                    collapse();
                    open('History');
                  }
                })
              }
            >
              <Icon name="save" />
              {state?.saved && !stale ? 'Saved' : 'Save run'}
            </button>
            <button
              title={
                !ready
                  ? 'Apply the draft first'
                  : !state?.series
                    ? 'Run a sweep or refresh observations first'
                    : 'Archive PDF, SVG and manifest'
              }
              disabled={!ready || !state?.series}
              onClick={() =>
                action('Exporting ' + id, async () => {
                  const pub = await api<Publication>('export', {
                    digest: state.series!.manifest_sha256,
                  });
                  archive((prev) =>
                    [
                      {
                        name:
                          id + ' · ' + 'Scenario · ' + state.series!.manifest_sha256.slice(0, 12),
                        pub,
                      },
                      ...prev,
                    ].slice(0, 64),
                  );
                  if (activeView.current === key + view) {
                    collapse();
                    open('Exports');
                  }
                })
              }
            >
              <Icon name="export" />
              Export
            </button>
          </>
        )}
        <span className="spacer" />
        {(model || studio) && (
          <button
            aria-pressed={right}
            onClick={() => {
              showRight(!right);
              if (narrow) {
                showLeft(false);
                open('');
              }
            }}
          >
            <Icon name="input" />
            Inspector
          </button>
        )}
      </div>
      {message && (
        <div role="alert">
          {message}
          <button onClick={() => msg('')}>Dismiss</button>
        </div>
      )}
      {cat && (
        <Membrane
          {...{
            cat,
            mode,
            switchG: go,
            active: view === 'G2',
            paper,
            invert: () => plotTheme(!paper),
            library,
            narrow,
            left,
            right,
            showLeft,
            showRight,
            lw,
            rw,
            leftSize,
            rightSize,
            lmax,
            rmax,
            dh,
            dmax,
            depth,
            collapse,
          }}
        />
      )}
      {cat && (
        <Studio
          {...{
            cat,
            mode,
            switchG: go,
            active: view === 'G1',
            paper,
            invert: () => plotTheme(!paper),
            library,
            narrow,
            left,
            right,
            showLeft,
            showRight,
            lw,
            rw,
            leftSize,
            rightSize,
            lmax,
            rmax,
            dh,
            dmax,
            depth,
            collapse,
          }}
          copy={(m, inputs) => {
            const page = cat.pages[m];
            const extras = Object.keys(inputs).filter(
              (k) =>
                !page.fields[k] &&
                !(m === 'M01.wt' && k.startsWith('component.')) &&
                !(m.startsWith('M03.') && k.startsWith('elapsed.')),
            );
            if (extras.length) {
              window.alert(
                'This record includes additional ancestry or inverse evidence. Keep it read-only to preserve the screen.',
              );
              return;
            }
            if (
              !window.confirm(
                'Replace the ' +
                  'scenario' +
                  ' ' +
                  m +
                  ' draft with these values as independent provisional assumptions? Ancestry stays in the G1 snapshot.',
              )
            )
              return;
            store((prev) => ({ ...prev, [mode + m]: { draft: physical(inputs) } }));
            go(m);
          }}
        />
      )}
      {view === 'Calibration' && <Calibration library={library} />}
      {view === 'Simulation' && <Simulation />}
      {!studio && view !== 'Calibration' && view !== 'Simulation' && (
        <>
          <div className="workspace">
            <div className="side first" hidden={!left} style={{ width: narrow ? undefined : lw }}>
              <Explorer pages={pages} id={model ? id : ''} go={go} close={() => showLeft(false)} />
            </div>
            {left && !narrow && <Split side="left" value={lw} max={lmax} resize={leftSize} />}
            <main ref={canvas} tabIndex={-1}>
              {!cat ? (
                <p>{message || 'Connecting…'}</p>
              ) : model && page ? (
                <div className="model" key={key}>
                  <Tabs
                    label="Model view"
                    names={['Analysis', 'Derivation', 'Literature', 'Record']}
                    active={tab}
                    change={pageTab}
                  >
                    <section className="analysis">
                      <div className="tag">
                        <code>{id}</code>　v{page.card.version}　/　{page.group}
                      </div>
                      <h1>{page.title}</h1>
                      <p className="purpose">{content[id][0]}</p>
                      {state?.error && (
                        <p role="alert">{state.error} Check Inspector and run again.</p>
                      )}
                      <div className="overview">
                        <Schematic id={id} inputs={state?.applied} />
                        <section className={'readout' + (stale || state?.error ? ' old' : '')}>
                          <div id="state">Scenario　/　{status}</div>
                          <div className="reading">
                            {math(content[id][1].at(-1)!, 0)}
                            {out && <div id="result">{result}</div>}
                          </div>
                          {out ? (
                            details
                          ) : (
                            <p>Review the synthetic inputs in Inspector, then choose Run.</p>
                          )}
                        </section>
                      </div>
                      {rec && !stale && !state.error && state.axes && state.range && (
                        <>
                          {state.scanError && <p role="alert">{state.scanError}</p>}
                          <Exploration
                            key={rec.record_sha256}
                            axes={state.axes}
                            dark={!paper}
                            light={() => plotTheme(!paper)}
                            busy={!!busy}
                            range={state.range}
                            series={state.series}
                            update={(range) =>
                              patch({ range, series: undefined, scanError: undefined })
                            }
                            scan={() => action('Sweeping ' + id, () => scan(rec, state.range!))}
                          />
                        </>
                      )}
                      {rec && drawer !== 'Results' && results}
                      {!rec && (
                        <article>
                          <h2>Conditions</h2>
                          <p>{page.card.assumptions}</p>
                          <p>{content[id][2]}</p>
                        </article>
                      )}
                    </section>
                    <article>
                      <h1>{page.title}</h1>
                      <Article card={page.card} />
                      <Article card={page.card} detail />
                    </article>
                    <Literature card={page.card} find={library} />
                    <article>
                      <h1>{page.title}</h1>
                      {evidence}
                    </article>
                  </Tabs>
                </div>
              ) : view === 'Library' ? (
                <Library
                  key={sourceQuery}
                  initial={sourceQuery}
                  pages={pages}
                  visit={(id) => go(id, 'Literature')}
                />
              ) : view === 'History' ? (
                <article className="history">
                  <History />
                </article>
              ) : (
                <article>
                  <h1>Overview</h1>
                  <p>
                    Scenario inputs are hypothetical. Save and Export are explicit local actions.
                  </p>
                  <History recent />
                  {pages.map((p) => (
                    <p key={p.card.id}>
                      <button onClick={() => go(p.card.id)}>
                        {p.card.id} · {p.title}
                      </button>{' '}
                      {content[p.card.id][0]}
                    </p>
                  ))}
                </article>
              )}
            </main>
            {model && page && cat && (
              <>
                {right && !narrow && (
                  <Split side="right" value={rw} max={rmax} resize={rightSize} />
                )}
                <aside
                  className="side"
                  hidden={!right}
                  style={{ width: narrow ? undefined : rw }}
                  key={key}
                >
                  <div className="strip">
                    Inspector <span className="spacer" />
                    {id}
                    <button aria-label="Close inspector" onClick={() => showRight(false)}>
                      <Icon name="close" />
                    </button>
                  </div>
                  <Tabs
                    label="Inspector view"
                    names={['Inputs', 'Evidence']}
                    active={ins}
                    change={inspect}
                  >
                    <div>
                      <div className="insstate">{status} · ⌘ / Ctrl ↵</div>
                      {state?.error && <p className="error">{state.error}</p>}
                      <div className="row">
                        <button
                          onClick={() => {
                            if (
                              !Object.keys(draft).length ||
                              confirm('Replace inputs with this hypothetical example?')
                            )
                              patch({ draft: structuredClone(page.initial), error: undefined });
                          }}
                        >
                          Load example
                        </button>
                        <button
                          onClick={() => {
                            if (confirm('Clear scenario inputs?'))
                              patch({ draft: {}, error: undefined });
                          }}
                        >
                          Clear inputs
                        </button>
                      </div>
                      {id === 'M05.field' &&
                        draft.voltage?.value === 12 &&
                        draft.gap?.value === 15 &&
                        draft.voltage?.unit === 'kV' &&
                        draft.gap?.unit === 'cm' && <p>Example · 12 kV over 15 cm</p>}
                      <Editor
                        page={page}
                        cat={cat}
                        inputs={draft}
                        change={(draft) => patch({ draft, error: undefined })}
                      />
                      <p>Leave unknowns blank. Values are provisional scenario assumptions.</p>
                      {out && (
                        <div className="help">
                          <b>{stale ? 'Previous' : 'Applied'} evidence</b>
                          <p>
                            {human(out.support)} · {human(out.evidence_class)}
                          </p>
                          {out.warnings.map((w) => (
                            <p key={w}>
                              {w === 'Teaching illustration only.'
                                ? 'Illustrative scenario only.'
                                : w}
                            </p>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="help">{evidence}</div>
                  </Tabs>
                </aside>
              </>
            )}
          </div>
          <section className="output">
            {drawer && <Split side="output" value={dh} max={dmax} resize={depth} />}
            <div className="bar">
              {[
                ...(model ? ['Results', 'Warnings'] : []),
                ...(view !== 'History' ? ['History'] : []),
                'Exports',
              ].map((n) => (
                <button
                  key={n}
                  aria-expanded={drawer === n}
                  onClick={() => {
                    collapse();
                    open(drawer === n ? '' : n);
                  }}
                >
                  {n}
                  {n === 'Warnings' && warnings.length ? ' (' + warnings.length + ')' : ''}
                  {n === 'Exports' && exports.length ? ' (' + exports.length + ')' : ''}
                </button>
              ))}
              <span className="spacer" />
              {drawer && (
                <button aria-label="Collapse output" onClick={() => open('')}>
                  <Icon name="down" />
                </button>
              )}
            </div>
            {drawer && (
              <div className="drawer" key={drawer} style={{ height: dh }}>
                {drawer === 'Results' ? (
                  results
                ) : drawer === 'Warnings' ? (
                  <>
                    <b>
                      {id} · {status}
                    </b>
                    {warnings.length ? (
                      warnings.map((x, i) => <p key={i}>{x}</p>)
                    ) : (
                      <p>No warnings in this view.</p>
                    )}
                  </>
                ) : drawer === 'History' ? (
                  <>
                    <button onClick={() => go('History')}>
                      Open full history to replay, compare or download
                    </button>
                    <History key={String(state?.saved)} recent />
                  </>
                ) : exports.length ? (
                  exports.map(({ name, pub }) => (
                    <section key={pub.publication}>
                      <b>Archived · {name} · Figures</b>
                      <Downloads target={pub} />
                    </section>
                  ))
                ) : (
                  <p>No publications this session. Export after running a sweep or observation.</p>
                )}
              </div>
            )}
          </section>
          <footer>
            <span>
              {cat ? 'Local' : 'Connecting'} · App {app.version} · Core 0.1.1
            </span>
            <span>{model ? id + (page ? ' v' + page.card.version : '') : view}</span>
            <span>Scenario</span>
            <span role="status">
              {busy
                ? busy + '…'
                : drawer === 'Exports' && exports.length
                  ? 'Export archived'
                  : drawer === 'History' && state?.saved
                    ? 'Run saved'
                    : model
                      ? status
                      : ''}
            </span>
          </footer>
        </>
      )}
    </div>
  );
}
createRoot(document.getElementById('root')!).render(<App />);
