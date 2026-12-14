import { Reader } from './Methods';
import { Calculate, Feedback } from './Controls';
import { useEffect, useRef, useState } from 'react';
import Plotly from 'plotly.js-basic-dist-min';
import { api, request, fmt, human } from './domain';
import { browserDownload } from './Downloads';
import { Split } from './Instrument';
import { math, content } from './Article';
import './cal.css';

type Field = { unit: string; units: string[]; si: string; basis: string; value: number };
type Route = {
  id: string;
  model: string;
  parameter: string;
  unit: string;
  target: string;
  response: string;
  fields: Record<string, Field>;
  basis: string;
  version: string;
  limits: string;
  linear: string;
  assumptions: string;
  training: string;
};
type Values = Record<string, { unit: string; value: string }>;
type Axis = { key: string; low: string; high: string };
type Sweep = {
  active: number[];
  value: number;
  points: number[][];
  holes: number;
  warnings: string[];
  sensitivity: {
    name: string;
    value: number;
    unit: string;
    absolute: number;
    relative: number | null;
  }[];
  ridge: { label: string; axes: string[]; xy: number[][] };
  uncertainty: null | {
    linear: number;
    sd?: number;
    mean?: number;
    meanSE?: number;
    splitDrift?: number;
    invalid: number;
    draws: number;
    bins: number[][];
    rng: string;
    numpy: string;
    seed: number;
    law: string;
    reasons: Record<string, number>;
  };
};
type Row = {
  d: Record<string, number>;
  y?: number;
  u?: number;
  common?: number;
  ux: Record<string, number>;
  tags: Record<string, string>;
  lower?: number;
  upper?: number;
  lower_closed?: boolean;
  upper_closed?: boolean;
  prediction?: number;
  baseline?: number;
  residual?: number;
  compatible?: boolean;
};
type Data = {
  rows: Row[];
  errors: { row: number; reason: string }[];
  units: Record<string, string>;
  headers: string[];
  interval: boolean;
  count: number;
  groups: number;
  reasons: string[];
  digest: string;
};
type Plan = {
  digest: string;
  plan: { scope: string; method: string; infer: boolean; reasons: string[]; metrics: string };
};
type Result = {
  status: string;
  estimate?: number;
  information: number;
  unconstrained: number;
  beta: number;
  dof: number;
  objective: number;
  flatObjective?: number;
  domain: [number, number | null];
  uncertainty?: number;
  jacobianNorm: number;
  profile: number[][];
  predictions: number[];
  residuals: number[];
  predictorVariance: number[];
  residualCovariance?: number[][];
  warnings: string[];
  reason: string;
};
type Assessment = {
  digest: string;
  groups: number;
  interval: boolean;
  details: Row[];
  metrics: Record<string, number>;
  baseline: Record<string, number> | null;
  headers: string[];
};
type Props = { library: (q: string) => void };
const n = (x?: number | null) => (x == null ? '—' : fmt(x));
const line = '#8be66c',
  blue = '#59c7f0',
  orange = '#f4b35f';
const trace = (x: unknown[], y: unknown[], name: string, mode = 'lines+markers', color = line) => ({
  x,
  y,
  name,
  type: 'scatter',
  mode,
  line: { color, width: 1.6 },
  marker: { color, size: mode === 'markers' ? 8 : 4 },
  connectgaps: false,
});
// Plotly basic has no heatmap trace. Each rectangle is one evaluated node.
function cells(points: number[][]) {
  const grid = points.filter((a) => a[2] != null);
  const xs = Array.from(new Set(points.map((a) => a[0]))),
    ys = Array.from(new Set(points.map((a) => a[1])));
  const dx = xs[1] - xs[0],
    dy = ys[1] - ys[0];
  return {
    type: 'bar',
    name: 'Core',
    x: grid.map((a) => a[0]),
    y: grid.map(() => dy),
    base: grid.map((a) => a[1] - dy / 2),
    width: dx,
    customdata: grid,
    marker: {
      color: grid.map((a) => a[2]),
      colorscale: 'Viridis',
      showscale: true,
      colorbar: { thickness: 12, tickfont: { color: '#d4dce4' } },
    },
    hovertemplate: '%{customdata[0]}, %{customdata[1]} → %{customdata[2]:.6g}<extra></extra>',
  };
}
function Chart({ series, x, y, title }: { series: object[]; x: string; y: string; title: string }) {
  const el = useRef<HTMLDivElement>(null);
  function reset() {
    Plotly.relayout(el.current!, { 'xaxis.autorange': true, 'yaxis.autorange': true });
  }
  useEffect(() => {
    const e = el.current!,
      obs = new ResizeObserver(() => {
        if (e.clientWidth) Plotly.Plots.resize(e);
      });
    obs.observe(e);
    return () => {
      obs.disconnect();
      Plotly.purge(e);
    };
  }, []);
  useEffect(() => {
    const axis = {
      automargin: true,
      gridcolor: '#25323b',
      zerolinecolor: '#667582',
      ticks: 'outside',
      tickcolor: '#667582',
      exponentformat: 'power',
    };
    Plotly.react(
      el.current!,
      series,
      {
        dragmode: 'zoom',
        paper_bgcolor: '#080b0d',
        plot_bgcolor: '#080b0d',
        margin: { l: 65, b: 48, t: 14, r: 25 },
        font: { family: 'Menlo, monospace', size: 11, color: '#d4dce4' },
        xaxis: { ...axis, title: { text: x } },
        yaxis: { ...axis, title: { text: y } },
        showlegend: series.length > 1,
        legend: { orientation: 'h', y: 1.02, yanchor: 'bottom' },
      },
      {
        showTips: false,
        displayModeBar: false,
        showLink: false,
        scrollZoom: false,
        doubleClick: 'reset',
      },
    );
  }, [series, x, y]);
  return (
    <div className="calchart">
      <div className="strip">
        {title}
        <span className="spacer" />
        Drag to zoom <button onClick={reset}>Reset zoom</button>
      </div>
      <div ref={el} role="img" aria-label={title} />
    </div>
  );
}
function Methods({ r, library }: Props & { r: Route }) {
  return (
    <details className="methods">
      <summary>Equations, limits & method references</summary>
      {content[r.model][1].map(math)}
      <p>{content[r.model][3]}</p>
      <b>{r.linear}</b>
      <p>
        One free parameter. Solve y = x b in SI, using 1 − ε for the void response. Whiten x and y
        with the Cholesky factor for known covariance. Project the slope onto its feasible interval
        before inverting.
      </p>
      {math(String.raw`\hat b=\frac{x^T C^{-1} y}{x^T C^{-1} x},\qquad u_y^2\approx J C_x J^T`, 1)}
      <p>
        OLS assumes equal independent response variance. WLS uses known independent SDs. GLS needs
        fixed positive definite covariance. Parameter SD uses the inverse-transform derivative and
        known covariance or residual scale. It excludes future error and model discrepancy. No
        confidence or prediction intervals.
      </p>
      <p>
        Methods 1.0 · JCGM 100:2008 (10.59161/JCGM100-2008E), 101:2008 (10.59161/JCGM101-2008),
        GUM-1:2023 §5.4 · NIST Engineering Statistics Handbook 4.1.4.3, 4.4.5.2 and residual
        analysis §4.4 · VIM 2.44–45 · Raue et al. (2009) PMID 19505944. Algebraic identifiability
        here follows the displayed equations.
      </p>
      <button onClick={() => library(r.model)}>
        Model literature · leaves and clears Calibration
      </button>
    </details>
  );
}
function axis(r: Route, k: string, values: Values): Axis {
  const v = Number(values[k].value),
    unit = values[k].unit;
  const max = ['void_fraction', 'capture'].includes(k)
    ? unit === '%'
      ? 100
      : 1
    : k === 'wall_angle'
      ? unit === 'rad'
        ? Math.PI
        : 180
      : null;
  return { key: k, low: String(max ? 0 : v * 0.5), high: String(max ?? (v * 1.5 || 1)) };
}
function originals(r: Route): Values {
  return Object.fromEntries(
    Object.entries(r.fields).map(([k, f]) => [k, { value: String(f.value), unit: f.unit }]),
  );
}
function DataFile({
  title,
  onText,
  text,
  fail,
}: {
  title: string;
  onText: (s: string) => void;
  text: string;
  fail: (s: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <div className="calrow">
        <b>{title}</b>
        <span className="spacer" />
        <button onClick={() => input.current?.click()}>Choose UTF-8 file</button>
      </div>
      <input
        hidden
        type="file"
        ref={input}
        accept=".csv,.json"
        onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (!file) return;
          onText('');
          try {
            if (file.size > 40960) throw Error();
            onText(new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()));
          } catch {
            fail('Choose a UTF-8 file up to 40 KiB.');
          }
        }}
      />
      <textarea
        aria-label={title}
        rows={6}
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        maxLength={40960}
        placeholder="Paste UTF-8 CSV or JSON here"
        value={text}
        onChange={(e) => onText(e.target.value)}
      />
    </>
  );
}
function Table({ rows, r, fit }: { rows: Row[]; r: Route; fit?: Result }) {
  const keys = Object.keys(r.fields).filter((k) => k !== r.parameter);
  return (
    <div className="calgrid">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Group</th>
            {keys.map((k) => (
              <th key={k}>
                {human(k)} · {r.fields[k].si}
              </th>
            ))}
            <th>Target · {r.response}</th>
            <th>u</th>
            {(fit || rows[0]?.prediction != null) && (
              <>
                <th>Predicted</th>
                <th>Residual / match</th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((t, i) => (
            <tr key={i}>
              <td>{i + 1}</td>
              <td>{t.tags.group || '—'}</td>
              {keys.map((k) => (
                <td key={k}>{n(t.d[k])}</td>
              ))}
              <td>
                {t.y == null
                  ? (t.lower_closed ? '[' : '(') +
                    (t.lower == null ? '−∞' : n(t.lower)) +
                    ', ' +
                    (t.upper == null ? '∞' : n(t.upper)) +
                    (t.upper_closed ? ']' : ')')
                  : n(t.y)}
              </td>
              <td>{n(t.u)}</td>
              {(fit || t.prediction != null) && (
                <>
                  <td>{n(t.prediction ?? fit?.predictions[i])}</td>
                  <td>
                    {t.compatible != null
                      ? t.compatible
                        ? 'Within'
                        : 'Outside'
                      : n(t.residual ?? fit?.residuals[i])}
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Parity({ rows, unit }: { rows: Row[]; unit: string }) {
  const x = rows.map((t) => t.y!),
    y = rows.map((t) => t.prediction!),
    all = [...x, ...y, ...rows.flatMap((t) => (t.baseline == null ? [] : [t.baseline]))];
  const ends = [Math.min(...all), Math.max(...all)];
  return (
    <Chart
      title="Prediction vs observation"
      x={'Target · ' + unit}
      y={'Prediction · ' + unit}
      series={[
        trace(ends, ends, 'Identity', 'lines', blue),
        trace(x, y, 'Fitted', 'markers'),
        ...(rows[0].baseline == null
          ? []
          : [
              trace(
                x,
                rows.map((t) => t.baseline),
                'Baseline',
                'markers',
                orange,
              ),
            ]),
      ]}
    />
  );
}
export function Calibration({ library }: Props) {
  const [routes, list] = useState<Route[]>([]),
    [index, choose] = useState(0),
    [serial, increment] = useState(0),
    [error, fail] = useState('');
  useEffect(() => {
    api<{ routes: Route[] }>('calibration', { action: 'catalog' })
      .then((a) => list(a.routes))
      .catch((e) => fail(e.message));
  }, []);
  if (!routes.length) return <main>{error || 'Loading scalar contracts…'}</main>;
  return (
    <Bench
      key={serial}
      {...{
        library,
        routes,
        index,
        reset: (i = index) => {
          choose(i);
          increment((x) => x + 1);
        },
      }}
    />
  );
}
function Bench({
  library,
  routes,
  index,
  reset,
}: Props & { routes: Route[]; index: number; reset: (i?: number) => void }) {
  const r = routes[index],
    keys = Object.keys(r.fields),
    p = r.parameter,
    unit = r.unit;
  const [tab, show] = useState('Explore'),
    [width, size] = useState(322),
    [values, set] = useState(() => originals(r)),
    [axes, range] = useState([axis(r, p, values)]),
    [output, plot] = useState<Sweep>(),
    [mode, view] = useState('Sweep');
  const [law, distribution] = useState(''),
    [sd, unc] = useState<Record<string, string>>({}),
    [matrix, cov] = useState(''),
    [seed, random] = useState(''),
    [draws, count] = useState('512');
  const [text, write] = useState(''),
    [preview, map] = useState<Data>(),
    [plan, freeze] = useState<Plan>(),
    [fit, result] = useState<Result>(),
    [assess, scores] = useState<Assessment>(),
    [method, select] = useState('OLS'),
    [full, form] = useState(''),
    [params, bounds] = useState<Record<string, string>>({}),
    [basis, confirm] = useState(false),
    [independent, attest] = useState(false),
    [errors, declare] = useState(false),
    [demo, fiction] = useState(false);
  const [hold, enter] = useState(''),
    [fresh, separate] = useState(false),
    [raw, allow] = useState(false),
    [artifact, paste] = useState(''),
    [consent, agree] = useState(false),
    [reuse, mark] = useState(''),
    [against, compare] = useState('Sequence');
  const [busy, wait] = useState(''),
    [error, fail] = useState(''),
    [notice, say] = useState(''),
    token = useRef(''),
    alive = useRef(true),
    timer = useRef(0),
    lock = useRef(false);
  function arm() {
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => reset(), 900000);
  }
  async function run(label: string, fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    wait(label);
    fail('');
    say('');
    arm();
    try {
      await fn();
    } catch (e) {
      fail(e instanceof SyntaxError ? 'Check the JSON matrix.' : (e as Error).message);
    } finally {
      lock.current = false;
      wait('');
    }
  }
  function ask<T>(action: string, payload: object = {}) {
    return api<T>('calibration', { action, token: token.current, payload });
  }
  async function explore() {
    const joint = ['joint normal', 'linear covariance'].includes(law);
    if (law && !law.startsWith('linear') && (!seed.trim() || !draws.trim()))
      throw Error('Choose a seed and draw count.');
    const uncertainty = law
      ? {
          law,
          sd: joint ? {} : sd,
          covariance: joint ? JSON.parse(matrix) : null,
          draws: Number(draws),
          seed: Number(seed),
        }
      : null;
    const o = await ask<Sweep>('explore', { values, axes, uncertainty });
    if (alive.current) {
      plot(o);
      view(law ? 'Uncertainty' : 'Sweep');
    }
  }
  useEffect(() => {
    run('Evaluating example', async () => {
      const data = await api<{ token: string }>('calibration', { action: 'start', route: r.id });
      token.current = data.token;
      if (!alive.current) {
        await ask('cancel');
        return;
      }
      await explore();
    });
    const leave = () => {
      alive.current = false;
      clearTimeout(timer.current);
      if (token.current) ask('cancel').catch(() => {});
    };
    window.addEventListener('pagehide', leave);
    return () => {
      window.removeEventListener('pagehide', leave);
      leave();
    };
  }, []);
  function stale() {
    plot(undefined);
    fail('');
  }
  function change(k: string, value: string, unit = values[k].unit) {
    stale();
    if (k === p) mark('');
    set({ ...values, [k]: { unit, value } });
  }
  function edit(t: string, example = false) {
    write(t);
    map(undefined);
    fiction(example);
    confirm(example);
    attest(example);
    declare(example);
    fail('');
    if (example) select('WLS');
  }
  const valid = fit?.estimate != null,
    y = human(r.target) + ' · ' + r.response;
  const title = (a: Axis) => human(a.key) + ' · ' + values[a.key].unit;
  const u = output?.uncertainty;
  const training = preview?.rows || [];
  const frozen = () =>
    run('Freezing plan', async () =>
      freeze(
        await ask<Plan>('freeze', {
          method,
          bounds: { low: params.low || null, high: params.high || null },
          baseline: params.baseline || null,
          covariance: method === 'GLS' && full.trim() ? JSON.parse(full) : null,
          basis,
          independent,
          errors,
          scope: demo ? 'synthetic' : 'external',
        }),
      ),
    );
  function download(format: string) {
    run('Checking export', async () => {
      const res = await request('calibration', {
        action: 'export',
        token: token.current,
        payload: { format, consent: raw },
      });
      if (alive.current) say('Sent to browser · ' + (await browserDownload(res)));
    });
  }
  const reasons = plan?.plan.reasons || preview?.reasons || [];
  const options = keys.map((k) => (
    <option key={k} value={k}>
      {human(k)}
    </option>
  ));
  const section = (label: string) => <div className="calhead">{label}</div>;
  const facts = (d: Record<string, string | number | undefined>) => (
    <dl>
      {Object.entries(d).map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{typeof v === 'string' ? v : n(v)}</dd>
        </div>
      ))}
    </dl>
  );
  const chooseAxis = (i: number, a: Axis) => {
    range([...axes.slice(0, i), a, ...axes.slice(i + 1)]);
    stale();
  };
  const enabled = valid && plan?.plan.infer;
  const ex = tab === 'Explore';
  return (
    <>
      <div className="calnav">
        <Reader
          id={
            tab === 'Assessment'
              ? 'Cal.assessment'
              : !ex
                ? 'Cal.fit'
                : mode === 'Sweep'
                  ? 'Cal.explore'
                  : 'Cal.' + mode.toLowerCase()
          }
        />
        <select
          aria-label="Calibration route"
          value={index}
          disabled={!!busy}
          onChange={(e) => reset(+e.target.value)}
        >
          {routes.map((v, i) => (
            <option key={v.id} value={i}>
              {v.model} · {human(v.parameter)}
            </option>
          ))}
        </select>
        {['Explore', 'Fit', 'Diagnostics', 'Assessment', 'Export'].map((t) => (
          <button
            aria-pressed={t === tab}
            key={t}
            onClick={() => {
              show(t);
              say('');
            }}
          >
            {t}
          </button>
        ))}
        <span className="spacer" />
        <button onClick={() => reset()}>{busy ? 'Cancel analysis' : 'Clear analysis'}</button>
      </div>
      {error && (
        <div role="alert">
          {error}
          <button onClick={() => fail('')}>Dismiss</button>
        </div>
      )}
      {busy && (
        <div className="calbusy" role="status">
          <progress />
          {busy}…
        </div>
      )}
      <div className="workspace calibration">
        <aside style={{ width }}>
          <fieldset disabled={!!busy}>
            {ex ? (
              <>
                {section('Scenario inputs · hypothetical')}
                {keys.map((k) => (
                  <div className="calfield" key={k} title={r.fields[k].basis}>
                    <label htmlFor={'c-' + k}>{human(k)}</label>
                    <input
                      id={'c-' + k}
                      value={values[k].value}
                      onChange={(e) => change(k, e.target.value)}
                    />
                    <select
                      aria-label={human(k) + ' units'}
                      value={values[k].unit}
                      onChange={(e) => change(k, '', e.target.value)}
                    >
                      {r.fields[k].units.map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </div>
                ))}
                {reuse && <p>Fitted scenario · {reuse.slice(0, 12)}</p>}
                {section('Sweep limits · current units')}
                {axes.map((a, i) => (
                  <div key={i}>
                    <div className="calaxis">
                      <select
                        value={a.key}
                        aria-label={'Axis ' + (i + 1)}
                        onChange={(e) => chooseAxis(i, axis(r, e.target.value, values))}
                      >
                        {options}
                      </select>
                      {(['low', 'high'] as const).map((k) => (
                        <input
                          key={k}
                          aria-label={human(a.key) + ' ' + k}
                          value={a[k]}
                          onChange={(e) => chooseAxis(i, { ...a, [k]: e.target.value })}
                        />
                      ))}
                    </div>
                    {+a.high > +a.low && (
                      <input
                        type="range"
                        min={a.low}
                        max={a.high}
                        step={(+a.high - +a.low) / 200}
                        aria-label={human(a.key) + ' slider'}
                        value={values[a.key].value}
                        onChange={(e) => change(a.key, e.target.value)}
                      />
                    )}
                  </div>
                ))}
                <label>
                  <input
                    type="checkbox"
                    checked={axes.length === 2}
                    onChange={(e) => {
                      stale();
                      range(
                        e.target.checked
                          ? [...axes, axis(r, keys.find((k) => k !== axes[0].key)!, values)]
                          : axes.slice(0, 1),
                      );
                    }}
                  />{' '}
                  Add second axis
                </label>
                {section('Uncertainty · optional')}
                <select
                  aria-label="Uncertainty method"
                  value={law}
                  onChange={(e) => {
                    stale();
                    distribution(e.target.value);
                  }}
                >
                  <option value="">Off · deterministic</option>
                  {[
                    'linear independent',
                    'linear covariance',
                    'independent normal',
                    'independent uniform',
                    'joint normal',
                  ].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
                {law && (
                  <>
                    {['linear covariance', 'joint normal'].includes(law) ? (
                      <>
                        <p>
                          Justified SI covariance in order {keys.join(', ')}. Joint normal uses this
                          full covariance.
                        </p>
                        <textarea
                          aria-label="Input covariance"
                          value={matrix}
                          onChange={(e) => {
                            cov(e.target.value);
                            stale();
                          }}
                        />
                      </>
                    ) : (
                      <>
                        <p>
                          Enter each SI standard uncertainty. Use zero for fixed quantities.
                          Independent inputs{law.includes('uniform') ? ' with half-width √3 u' : ''}
                          .
                        </p>
                        {keys.map((k) => (
                          <label key={k} className="calpair">
                            {human(k)} · {r.fields[k].si}
                            <input
                              value={sd[k] || ''}
                              onChange={(e) => {
                                stale();
                                unc({ ...sd, [k]: e.target.value });
                              }}
                            />
                          </label>
                        ))}
                      </>
                    )}
                    {!law.startsWith('linear') && (
                      <>
                        <label className="calpair">
                          PCG64 seed
                          <input
                            value={seed}
                            onChange={(e) => {
                              stale();
                              random(e.target.value);
                            }}
                          />
                        </label>
                        <label className="calpair">
                          Draws · 2–2048
                          <input
                            value={draws}
                            onChange={(e) => {
                              stale();
                              count(e.target.value);
                            }}
                          />
                        </label>
                      </>
                    )}
                  </>
                )}
                <button
                  className="primary applycal"
                  onClick={() => run('Evaluating core', explore)}
                >
                  Evaluate sweep
                </button>
              </>
            ) : (
              <>
                {section('Estimation contract')}
                <h3>
                  {human(p)} · {unit}
                </h3>
                <p>
                  {r.limits} · {r.linear}
                </p>
                <p>{r.basis}</p>
                {tab === 'Fit' && !plan ? (
                  <>
                    {section('Analysis plan')}
                    <label className="calpair">
                      Estimator
                      <select
                        aria-label="Estimator"
                        value={method}
                        onChange={(e) => select(e.target.value)}
                      >
                        {['OLS', 'WLS', 'GLS'].map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </label>
                    <p>
                      {method === 'OLS'
                        ? 'Equal independent response variance. Supplied SDs ignored.'
                        : method === 'WLS'
                          ? 'Known independent response SD per row.'
                          : 'Known fixed covariance. Use u_target and signed u_common loadings, or a full SI matrix without SD columns.'}
                    </p>
                    {method === 'GLS' && (
                      <textarea
                        aria-label="Response covariance"
                        placeholder="Optional JSON matrix · SI²"
                        value={full}
                        onChange={(e) => form(e.target.value)}
                      />
                    )}
                    {['low', 'high', 'baseline'].map((k) => (
                      <label className="calpair" key={k}>
                        {human(k)} · {unit}
                        <input
                          value={params[k] || ''}
                          placeholder="optional"
                          onChange={(e) => bounds({ ...params, [k]: e.target.value })}
                        />
                      </label>
                    ))}
                    {!demo && (
                      <>
                        <label>
                          <input
                            checked={basis}
                            type="checkbox"
                            onChange={(e) => confirm(e.target.checked)}
                          />{' '}
                          Matched basis, units, conditions and timing as specified above
                        </label>
                        <label>
                          <input
                            checked={independent}
                            type="checkbox"
                            onChange={(e) => attest(e.target.checked)}
                          />{' '}
                          Independent target and fixed inputs, no inverse or circular derivation
                        </label>
                        <label>
                          <input
                            checked={errors}
                            type="checkbox"
                            onChange={(e) => declare(e.target.checked)}
                          />{' '}
                          Predictor error negligible, group ancestry disclosed and response error
                          model justified
                        </label>
                      </>
                    )}
                    <button
                      className="primary applycal"
                      disabled={!preview || !!preview.errors.length || preview.interval}
                      onClick={frozen}
                    >
                      Freeze plan
                    </button>
                  </>
                ) : plan ? (
                  <>
                    {section('Frozen plan · ' + plan.plan.scope)}
                    <p>
                      {plan.plan.method} · {plan.plan.metrics}
                    </p>
                    <code>{plan.digest.slice(0, 20)}</code>
                    {!fit && (
                      <button
                        className="primary applycal"
                        onClick={() =>
                          run('Fitting training only', async () => {
                            result(await ask<Result>('fit'));
                            show('Diagnostics');
                          })
                        }
                      >
                        Fit training
                      </button>
                    )}
                  </>
                ) : (
                  <button onClick={() => show('Fit')}>Open Fit</button>
                )}
                {fit && (
                  <>
                    {section(fit.status)}
                    <h2>
                      {n(fit.estimate)} {unit}
                    </h2>
                    <p>Fitted substitution · scenario only</p>
                    <p>{fit.reason}</p>
                  </>
                )}
                {reasons.map((t) => (
                  <p className="caution" key={t}>
                    {t}
                  </p>
                ))}
              </>
            )}
          </fieldset>
        </aside>
        <Split side="left" value={width} max={Math.min(520, innerWidth * 0.45)} resize={size} />
        <main key={tab}>
          <div className="calpaper">
            <div>
              <b>
                {r.model}　/　v{r.version}
              </b>
              <h1>
                {human(r.target)} · {ex ? 'parameter study' : tab}
              </h1>
              <span>{r.linear}</span>
            </div>
            {ex && output ? (
              <strong>
                {n(output.value)} <small>{r.response}</small>
              </strong>
            ) : (
              <b>{plan ? plan.plan.scope : demo ? 'Synthetic example' : 'No saved data'}</b>
            )}
          </div>
          <fieldset disabled={!!busy}>
            {ex ? (
              <>
                {output ? (
                  <>
                    <div className="calrow">
                      {['Sweep', 'Sensitivity', 'Identifiability', 'Uncertainty'].map((t) => (
                        <button key={t} aria-pressed={mode === t} onClick={() => view(t)}>
                          {t}
                        </button>
                      ))}
                    </div>
                    {mode === 'Sweep' && (
                      <>
                        <Chart
                          title={axes.length === 1 ? 'Scalar response' : 'Response map · ' + y}
                          x={title(axes[0])}
                          y={axes.length === 1 ? y : title(axes[1])}
                          series={[
                            axes.length === 1
                              ? trace(
                                  output.points.map((a) => a[0]),
                                  output.points.map((a) => a[1]),
                                  'Core',
                                )
                              : cells(output.points),
                            trace(
                              [output.active[0]],
                              [output.active[1] ?? output.value],
                              'Active',
                              'markers',
                              orange,
                            ),
                          ]}
                        />
                        <p>
                          {output.points.length} core evaluations · {output.holes} unavailable. Gaps
                          remain empty. Mathematical exploration only.
                        </p>
                      </>
                    )}
                    {mode === 'Sensitivity' && (
                      <Chart
                        title="Relative sensitivity"
                        x="Input"
                        y="(∂y/∂x) x/y"
                        series={[
                          {
                            type: 'bar',
                            x: output.sensitivity.map((s) => human(s.name)),
                            y: output.sensitivity.map((s) => s.relative),
                            marker: { color: blue },
                          },
                        ]}
                      />
                    )}
                    {mode === 'Identifiability' && (
                      <>
                        <h3>{output.ridge.label}</h3>
                        {output.ridge.xy.length > 0 && (
                          <Chart
                            title="Equal-response combinations"
                            x={output.ridge.axes[0]}
                            y={output.ridge.axes[1]}
                            series={[
                              trace(
                                output.ridge.xy.map((a) => a[0]),
                                output.ridge.xy.map((a) => a[1]),
                                'Ridge',
                              ),
                            ]}
                          />
                        )}
                        <p>
                          Hold the other quantity fixed independently. A single combination cannot
                          identify both. Zero delivery and right-angle pressure carry no capture and
                          geometry information respectively.
                        </p>
                      </>
                    )}
                    {mode === 'Uncertainty' &&
                      (u ? (
                        <>
                          <h3>
                            {u.law} · linear standard uncertainty {n(u.linear)} {r.response}
                          </h3>
                          {u.draws && (
                            <>
                              <p>
                                {u.rng} · NumPy {u.numpy} · seed {u.seed} · {u.draws} draws ·
                                invalid fraction {n(u.invalid)}
                              </p>
                              {Object.entries(u.reasons).map(([k, v]) => (
                                <p key={k} className="caution">
                                  {v} × {k}
                                </p>
                              ))}
                              {u.bins?.length > 0 && (
                                <Chart
                                  title="Conditional on valid draws only"
                                  x={y}
                                  y="Count"
                                  series={[
                                    {
                                      type: 'bar',
                                      x: u.bins.map((a) => a[0]),
                                      y: u.bins.map((a) => a[1]),
                                      marker: { color: blue },
                                    },
                                  ]}
                                />
                              )}
                              {facts({
                                'Conditional mean': u.mean,
                                'Sample SD': u.sd,
                                'Mean standard error': u.meanSE,
                                'Split mean drift': u.splitDrift,
                              })}
                            </>
                          )}
                          <p>
                            Local propagation or conditional draws only. No coverage claim. Check
                            curvature and invalid draws near boundaries.
                          </p>
                        </>
                      ) : (
                        <p>Choose an uncertainty method, declare inputs and evaluate again.</p>
                      ))}
                    <div className="calgrid">
                      <table>
                        <thead>
                          <tr>
                            <th>Input</th>
                            <th>Normalized</th>
                            <th>Local ∂y/∂x</th>
                            <th>Relative</th>
                          </tr>
                        </thead>
                        <tbody>
                          {output.sensitivity.map((t) => (
                            <tr key={t.name}>
                              <td>{human(t.name)}</td>
                              <td>
                                {n(t.value)} {t.unit}
                              </td>
                              <td>
                                {n(t.absolute)} {r.response}/({t.unit})
                              </td>
                              <td>{n(t.relative)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p>{r.assumptions}</p>
                    <small>{output.warnings.join(' ')}</small>
                  </>
                ) : (
                  <p>
                    {busy
                      ? 'Running scenario…'
                      : 'Draft changed. Evaluate the sweep to update the plot.'}
                  </p>
                )}
              </>
            ) : tab === 'Fit' ? (
              <>
                {!plan && (
                  <>
                    <div className="calrow">
                      <button onClick={() => edit(r.training, true)}>
                        Load synthetic training
                      </button>
                      <button onClick={() => edit(r.training.split('\n')[0] + '\n')}>
                        Insert template
                      </button>
                    </div>
                    <DataFile
                      title={demo ? 'Synthetic training' : 'Training table'}
                      text={text}
                      onText={(t) => edit(t)}
                      fail={fail}
                    />
                    <div className="calrow">
                      <button
                        className="primary"
                        onClick={() =>
                          run('Checking columns', async () =>
                            map(await ask<Data>('preview', { text })),
                          )
                        }
                      >
                        Preview training
                      </button>
                      <small>CSV or JSON · decimal point · 40 KiB · 96 rows</small>
                    </div>
                    <details>
                      <summary>Column rules & unsupported methods</summary>
                      <p>{r.training.split('\n')[0]}</p>
                      <p>
                        JSON uses an array of objects with the same headers. Use opaque group,
                        source, batch, run, mat and alias tokens. No names, paths, historical
                        Frozen-r2 or derived responses. Missing stays missing. Use u_target for
                        standard uncertainty and u_common for signed shared loadings. Predictor SD
                        columns start with u_ and follow the same units.
                      </p>
                      <p>
                        Nonzero predictor SDs allow exploratory propagation only. Functional EIV,
                        robust estimation, censor likelihood and correlated predictor–target error
                        models are deferred. No outlier deletion. Holdout intervals replace target
                        and SD with lower[unit],upper[unit],lower_closed,upper_closed. Use true or
                        false and leave infinite endpoints blank and open.
                      </p>
                    </details>
                  </>
                )}
                {preview && (
                  <>
                    <h3>
                      {preview.count} rows · {preview.groups} groups · {preview.errors.length}{' '}
                      invalid
                    </h3>
                    <p>{preview.headers.join(' · ')}</p>
                    {preview.errors.map((a) => (
                      <p className="caution" key={a.row}>
                        Row {a.row} · {a.reason}
                      </p>
                    ))}
                    {preview.interval && (
                      <p>
                        Use intervals for holdout compatibility only. Exact training targets
                        required.
                      </p>
                    )}
                    {preview.errors.length === 0 ? (
                      <>
                        <Table rows={training} r={r} />
                        <details>
                          <summary>Normalized rows and ancestry</summary>
                          <pre>{JSON.stringify(training, null, 2)}</pre>
                        </details>
                      </>
                    ) : (
                      <p>All rows blocked until corrected. No automatic exclusion.</p>
                    )}
                    <p>
                      {plan
                        ? 'Plan locked. Clear analysis to change training.'
                        : 'Freeze the method, bounds, baseline, SI conversion and exact bias, MAE and RMSE before fitting. Residual = prediction − observation.'}
                    </p>
                  </>
                )}
              </>
            ) : tab === 'Diagnostics' ? (
              valid && fit ? (
                <>
                  <div className="calplots">
                    <Chart
                      title="Objective · physical constraints"
                      x={human(p) + ' · ' + unit}
                      y={method === 'OLS' ? 'SSE · ' + r.response + '²' : 'Weighted SSE'}
                      series={[
                        trace(
                          fit.profile.map((a) => a[0]),
                          fit.profile.map((a) => a[1]),
                          'Feasible',
                          'lines',
                        ),
                        trace([fit.estimate], [fit.objective], 'Optimum', 'markers', orange),
                      ]}
                    />
                    <Parity
                      rows={training.map((t, i) => ({ ...t, prediction: fit.predictions[i] }))}
                      unit={r.response}
                    />
                  </div>
                  {facts({
                    'Free slope': fit.unconstrained,
                    'Feasible slope': fit.beta,
                    Objective: fit.objective,
                    'Information · slope': fit.information,
                    'Jacobian norm': fit.jacobianNorm,
                    'Nominal df': fit.dof,
                    'Parameter SD': fit.uncertainty,
                  })}
                  <p>
                    Physical limits {r.limits}. Frozen endpoints {n(fit.domain[0])} and{' '}
                    {fit.domain[1] === null ? '∞' : n(fit.domain[1])} {unit}.{' '}
                    {fit.status.includes('boundary')
                      ? 'At or within roundoff of a bound. No symmetric uncertainty.'
                      : ''}{' '}
                    Small information indicates weak slope sensitivity on the specified scale.
                  </p>
                  <div className="calrow">
                    <b>Residual against</b>
                    <select
                      aria-label="Residual axis"
                      value={against}
                      onChange={(e) => compare(e.target.value)}
                    >
                      {['Sequence', 'Group', ...keys.filter((k) => k !== p)].map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                  </div>
                  <Chart
                    title="Prediction − observation"
                    x={against + (r.fields[against] ? ' · ' + r.fields[against].si : '')}
                    y={r.response}
                    series={[
                      trace(
                        training.map((t, i) =>
                          against === 'Sequence'
                            ? i + 1
                            : against === 'Group'
                              ? t.tags.group || 'unknown'
                              : t.d[against],
                        ),
                        fit.residuals,
                        'Residual',
                        'markers',
                      ),
                    ]}
                  />
                  <Table rows={training} r={r} fit={fit} />
                  <small>{fit.warnings.join(' ')}</small>
                  <details>
                    <summary>Residual covariance · first order</summary>
                    <p>
                      Fixed-parameter propagation in SI². Independent predictor SDs add diagonal
                      terms to known or estimated response covariance. No predictor–response cross
                      terms. EIV deferred.
                    </p>
                    <pre>
                      {JSON.stringify(
                        {
                          predictorVariance: fit.predictorVariance,
                          covariance: fit.residualCovariance || 'Response scale unavailable',
                        },
                        null,
                        1,
                      )}
                    </pre>
                  </details>
                </>
              ) : (
                <>
                  {fit?.flatObjective != null && (
                    <Chart
                      title="Flat objective · zero information"
                      x="Linear slope b · illustrative span"
                      y="Objective"
                      series={[
                        trace([0, 1], [fit.flatObjective, fit.flatObjective], 'Constant', 'lines'),
                      ]}
                    />
                  )}
                  <p>
                    {fit?.reason ||
                      'Preview and fit a training table to inspect the objective and residuals.'}
                  </p>
                </>
              )
            ) : tab === 'Assessment' ? (
              assess ? (
                <>
                  <h3>
                    {assess.groups} held-out groups ·{' '}
                    {assess.interval ? 'Interval compatibility' : 'Exact targets · ' + r.response}
                  </h3>
                  <p>{assess.headers.join(' · ')}</p>
                  {facts(assess.metrics)}
                  {assess.baseline ? (
                    <>
                      <b>Predeclared baseline</b>
                      {facts(assess.baseline)}
                    </>
                  ) : (
                    <p>No baseline supplied.</p>
                  )}
                  {assess.interval ? (
                    <Chart
                      title="Bounds and predictions · see table for closure"
                      x="Holdout row"
                      y={y}
                      series={(['lower', 'upper', 'prediction'] as const).map((k, i) =>
                        trace(
                          assess.details.map((_, j) => j + 1),
                          assess.details.map((a) => a[k]),
                          k,
                          'markers',
                          [blue, orange, line][i],
                        ),
                      )}
                    />
                  ) : (
                    <Parity rows={assess.details} unit={r.response} />
                  )}
                  <Table rows={assess.details} r={r} />
                  <p>{assess.digest}</p>
                  <p>
                    Assessment consumed. Revisions require fresh outcomes. Shared ancestry checks
                    are session-local. Blinding and independent physical evidence require external
                    review.
                  </p>
                </>
              ) : enabled ? (
                <>
                  <p>
                    Holdout exposure is tracked in this launcher session. Supply one fresh table.
                    Never tune against these outcomes. The frozen method and metrics will apply
                    unchanged.
                  </p>
                  {plan?.plan.scope === 'synthetic' && (
                    <button
                      onClick={() =>
                        run('Preparing fiction', async () => {
                          enter((await ask<{ text: string }>('example')).text);
                          separate(true);
                        })
                      }
                    >
                      Load synthetic holdout
                    </button>
                  )}
                  <DataFile
                    title="Held-out observations"
                    text={hold}
                    onText={(v) => {
                      enter(v);
                      separate(false);
                    }}
                    fail={fail}
                  />
                  <label>
                    <input
                      type="checkbox"
                      checked={fresh}
                      onChange={(e) => separate(e.target.checked)}
                    />{' '}
                    Withheld independent groups, same basis and timing, distinct sources, no shared
                    ancestry or target leakage
                  </label>
                  <button
                    disabled={!fresh || !hold}
                    className="primary"
                    onClick={() =>
                      run('Checking holdout', async () => {
                        scores(await ask<Assessment>('assess', { text: hold, independent: fresh }));
                        enter('');
                        allow(false);
                      })
                    }
                  >
                    Assess once
                  </button>
                </>
              ) : (
                <p>
                  Requires an eligible frozen fit with independent groups, known basis and justified
                  error assumptions.
                </p>
              )
            ) : (
              <>
                <h3>Calibration artifact · 1.0</h3>
                <p>
                  Aggregate metadata and digests can be sensitive. No rows, paths or individual
                  residuals. Retain original files for replay. Downloads remain under your control.
                </p>
                {valid ? (
                  <>
                    <button className="primary" onClick={() => download('json')}>
                      Download artifact
                    </button>
                    <h3>Data-bearing exports</h3>
                    <label>
                      <input
                        type="checkbox"
                        checked={raw}
                        onChange={(e) => allow(e.target.checked)}
                      />{' '}
                      I authorize disclosure of observations in figures, and normalized rows, labels
                      and core records in the bundle.
                    </label>
                    <div className="calrow">
                      {['pdf', 'svg', 'zip'].map((v) => (
                        <button key={v} disabled={!raw} onClick={() => download(v)}>
                          {v === 'zip' ? 'Download raw ZIP' : 'Download ' + v.toUpperCase()}
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <p>Fit training before downloading a result.</p>
                )}
                {notice && <p role="status">{notice}</p>}
                <h3>Reuse a fitted scenario</h3>
                <DataFile
                  title="Artifact JSON"
                  text={artifact}
                  onText={(v) => {
                    paste(v);
                    agree(false);
                  }}
                  fail={fail}
                />
                <label>
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => agree(e.target.checked)}
                  />{' '}
                  Apply only {human(p)} ({unit}, {r.limits}) to Explore for {r.model} v{r.version}.
                  The hash does not establish authenticity. This is a fitted assumption.
                </label>
                <button
                  disabled={!consent || !artifact}
                  onClick={() =>
                    run('Checking artifact', async () => {
                      const a = await ask<{ value: number; digest: string }>('reuse', {
                        text: artifact,
                        consent,
                      });
                      change(p, String(a.value), unit);
                      range([axis(r, p, { ...values, [p]: { unit, value: String(a.value) } })]);
                      distribution('');
                      mark(a.digest);
                      paste('');
                      agree(false);
                      show('Explore');
                    })
                  }
                >
                  Check & apply to Explore
                </button>
              </>
            )}
            <Methods r={r} library={library} />
          </fieldset>
        </main>
      </div>
      <footer>
        <span>
          Calibration · {r.model} · {human(p)}
        </span>
        <span>Memory only · leaving, switching routes or 15 min idle clears analysis</span>
        <span>{assess ? 'Holdout consumed' : plan ? 'Plan frozen' : 'No frozen plan'}</span>
      </footer>
    </>
  );
}
