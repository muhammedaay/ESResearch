import { Problem } from './domain';
import { exportHint } from './engineering';
import { Reader } from './Methods';
import { Calculate, Feedback } from './Controls';
import { useEffect, useState, useRef } from 'react';
import { api, request } from './domain';
import { browserDownload } from './Downloads';
import { Split } from './Instrument';
import './charged.css';

type Numbers = Record<string, number>;
type Profile = Record<string, number[]>;
type Job = {
  ms: number;
  digest: string;
  result: {
    groups: Numbers;
    profile: Profile;
    diagnostics: {
      bc: number[];
      defects: Numbers;
      maxSlope: number;
      maxAspect: number;
      convective: number[];
      conductive: number[];
      outlet: Numbers;
      samples: number;
      mass: number;
      current: number;
    };
    refinement: { scaled_delta: number; field_delta: number };
    continuation: Numbers[][];
    sensitivity: { variable: string; outletRatio?: number; refused?: string }[];
  };
};
const inputs: [string, string, string, number, number][] = [
  ['flow', 'Liquid flow Q', 'mL/h', 60, 1e-6 / 3600],
  ['current', 'Jet current I', 'nA', 170, 1e-9],
  ['radius', 'Inlet radius R₀', 'µm', 800, 1e-6],
  ['span', 'Straight span L', 'mm', 60, 1e-3],
  ['gravity', 'Axial gravity', 'm/s²', 9.81, 1],
  ['density', 'Density ρ', 'kg/m³', 1260, 1],
  ['viscosity', 'Viscosity η', 'Pa s', 1.8774, 1],
  ['tension', 'Surface tension', 'mN/m', 63.4, 0.001],
  ['conductivity', 'Conductivity K', 'µS/cm', 0.01, 1e-4],
  ['liquid', 'Liquid ε', 'pF/m', 411.711, 1e-12],
  ['ambient', 'Ambient ε', 'pF/m', 8.854, 1e-12],
  ['external', 'Uniform field', 'kV/m', 500, 1000],
  ['charge', 'Inlet charge σ', 'µC/m²', 26.95, 1e-6],
];
const example = Object.fromEntries(inputs.map(([k, , , v]) => [k, String(v)]));
const head = (s: string) => <div className="mhead">{s}</div>;
const f = (n: number, d = 4) => Number(n.toPrecision(d)).toString();
const lines: Record<string, [string, number, string[]]> = {
  'Wet geometry': ['µm', 1e6, ['radius', 'diameter']],
  Velocity: ['m/s', 1, ['speed']],
  'Strain rate': ['s⁻¹', 1, ['strain']],
  'Electric field': ['kV/m', 0.001, ['total', 'external']],
  Current: ['nA', 1e9, ['conductive', 'convective']],
  'Surface charge': ['µC/m²', 1e6, ['charge']],
  Momentum: [
    'scaled',
    1,
    ['inertia', 'viscous', 'shear', 'gravity', 'capillary', 'normal', 'polarization'],
  ],
  Slenderness: ['ratio', 1, ['slope', 'aspect']],
  'Local Re': ['ratio', 1, ['localRe']],
};
const colors = ['#55e7eb', '#ffd467', '#ef8fb0', '#8de678', '#c5a1ff', '#ffa36e', '#d2e3fa'];
const labels: Record<string, string> = {
  slope: '|dR/dz|',
  aspect: 'R/L',
  total: 'Total E',
  external: 'External E',
  normal: 'σ gradient',
};
function Scope({
  a,
  name,
  last,
  i,
  move,
  log,
}: {
  a: Profile;
  name: string;
  last: number;
  i: number;
  move: (n: number) => void;
  log: boolean;
}) {
  const [unit, factor, keys] = lines[name];
  const z = a.z.slice(0, last + 1),
    max = z[last],
    ax = (v: number) => (log ? Math.log1p((v / a.radius[0]) * 1000) : v);
  const x = (j: number) => 79 + (653 * ax(z[j])) / ax(max);
  const all = keys.flatMap((k) => a[k].slice(0, last + 1).map((v) => v * factor));
  const lo = Math.min(0, ...all),
    hi = Math.max(0, ...all, name === 'Slenderness' ? 0.1 : 0);
  const y = (n: number) => 185 - (164 * (n - lo)) / (hi - lo || 1);
  const tick = [0, 0.25, 0.5, 0.75, 1];
  return (
    <section className="jchart">
      <div className="jlegend">
        <strong>
          {name} · {unit}
        </strong>
        {keys.map((k, m) => (
          <span key={k} style={{ color: colors[m] }}>
            {labels[k] || k} {f(a[k][i] * factor, 5)}
          </span>
        ))}
      </div>
      <svg
        viewBox="0 0 760 222"
        role="img"
        aria-label={name + ' profile'}
        onPointerDown={(ev) => {
          const m = ev.currentTarget.getScreenCTM();
          if (!m) return;
          const q = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m.inverse()).x;
          move(
            z.reduce((best, _, j) => (Math.abs(x(j) - q) < Math.abs(x(best) - q) ? j : best), 0),
          );
        }}
      >
        {tick.map((t) => {
          const u = lo + t * (hi - lo),
            v = log ? (Math.expm1(t * ax(max)) * a.radius[0]) / 1000 : t * max;
          return (
            <g key={t}>
              <path d={'M79 ' + y(u) + 'h653 M' + (79 + t * 653) + ' 21v164'} stroke="#34495a" />
              <text x="70" y={y(u) + 4} textAnchor="end">
                {f(u, 3)}
              </text>
              <text x={79 + t * 653} y="204" textAnchor="middle">
                {f(v * 1e3, 3)}
              </text>
            </g>
          );
        })}
        {z
          .slice(0, -1)
          .map(
            (_, j) =>
              (a.slope[j] > 0.1 || a.aspect[j] > 0.1) && (
                <rect
                  key={j}
                  x={x(j)}
                  width={x(j + 1) - x(j)}
                  y="21"
                  height="164"
                  fill="#f39144"
                  opacity=".24"
                />
              ),
          )}
        {name === 'Slenderness' && (
          <path d={'M79 ' + y(0.1) + 'h653'} stroke="#ffad63" strokeDasharray="5 3" />
        )}
        {keys.map((k, m) => (
          <polyline
            key={k}
            points={z.map((_, j) => x(j) + ',' + y(a[k][j] * factor)).join(' ')}
            stroke={colors[m]}
            fill="none"
            strokeWidth="1.8"
          />
        ))}
        <path d={'M' + x(i) + ' 15v173'} stroke="white" strokeDasharray="3 3" />
        {keys.map((k, m) => (
          <circle key={k} cx={x(i)} cy={y(a[k][i] * factor)} r="3.5" fill={colors[m]} />
        ))}
        <text x="406" y="219" textAnchor="middle">
          Axial z · mm {log ? ' / ln(1 + 1000 z/R₀)' : ''}
        </text>
      </svg>
    </section>
  );
}
function Diagnostics({ job }: { job: Job }) {
  const r = job.result,
    d = r.diagnostics;
  return (
    <div className="jdiag">
      {head('Solver diagnostics')}
      {r.continuation.map((path, i) => {
        const last = path[path.length - 1];
        return (
          <p key={i}>
            {i ? 'Refined' : 'Base'} · {path.length} stages · {last.nodes} nodes
            <br />
            RMS {f(last.rms)} / {last.tol}
          </p>
        );
      })}
      <p>
        {d.samples} check points · {f(job.ms / 1000)} s<br />
        Branch Δ {f(r.refinement.scaled_delta)} · ΔE {f(r.refinement.field_delta)}
      </p>
      {Object.entries(d.defects).map(([k, v]) => (
        <div key={k}>
          {k} <code>{f(v)}</code>
        </div>
      ))}
      <p>
        Max BC {f(Math.max(...d.bc.map(Math.abs)))}
        <br />
        Mass {f(d.mass)} · current {f(d.current)}
      </p>
      {head('Exit radius sensitivity')}
      {r.sensitivity.map((q) => (
        <p key={q.variable}>
          {q.variable === 'chi' ? 'Span' : 'Inlet charge'} +5%
          <br />
          {q.outletRatio ? f((q.outletRatio - 1) * 100, 5) + '% change' : q.refused}
        </p>
      ))}
      {head('Dimensionless groups')}
      {Object.entries(r.groups).map(([k, v]) => (
        <div key={k}>
          {k}
          <code>{f(v, 6)}</code>
        </div>
      ))}
      {head('Current fractions')}
      {(['convective', 'conductive'] as const).map((k) => (
        <p key={k}>
          {k} {d[k].map((n) => f(n)).join(' → ')}
        </p>
      ))}
    </div>
  );
}
function Results({ job }: { job: Job }) {
  const [name, pick] = useState('Wet geometry'),
    [range, zoom] = useState('Expanded'),
    [i, move] = useState(0);
  const r = job.result,
    a = r.profile,
    d = r.diagnostics,
    log = range === 'Expanded';
  const last =
    range === 'First R₀' ? a.z.filter((z) => z <= a.radius[0]).length - 1 : a.z.length - 1;
  const j = Math.min(last, i);
  return (
    <>
      <div className="mbar">
        <b>Converged · numerical only</b>
        <span className="spacer" />
        {f(job.ms / 1000)} s · {r.continuation[0].at(-1)?.nodes} nodes · {job.digest.slice(0, 10)}
      </div>
      <div className="jflag">
        {Math.max(d.maxSlope, d.maxAspect) > 0.1
          ? 'Non-slender region · amber'
          : 'Within sampled slope and aspect limits'}
        {' · '}max |R′| {f(d.maxSlope)}　max R/L {f(d.maxAspect)}　·　advisory 0.1
      </div>
      <div className="mbar">
        <select aria-label="Jet quantity" value={name} onChange={(e) => pick(e.target.value)}>
          {Object.keys(lines).map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
        <span className="spacer" />
        {['Expanded', 'First R₀', 'Linear'].map((k) => (
          <button
            key={k}
            aria-pressed={range === k}
            onClick={() => {
              zoom(k);
              move(0);
            }}
          >
            {k}
          </button>
        ))}
      </div>
      <Scope {...{ a, name, last, i: j, move, log }} />
      <label className="jcursor">
        z {f(a.z[j] * 1e3, 6)} mm
        <input
          aria-label="Axial cursor"
          type="range"
          min={0}
          max={last}
          value={j}
          onChange={(e) => move(+e.target.value)}
        />
        {a.slope[j] > 0.1 || a.aspect[j] > 0.1 ? 'Outside advisory' : 'Within advisory'}
      </label>
      <Scope
        {...{
          a,
          name: name === 'Slenderness' ? 'Wet geometry' : 'Slenderness',
          last,
          i: j,
          move,
          log,
        }}
      />
      <div className="jread">
        {['radius', 'speed', 'strain', 'total', 'charge', 'localRe'].map((k, m) => (
          <div key={k}>
            {['Wet R · µm', 'v · m/s', 'dv/dz · s⁻¹', 'E · kV/m', 'σ · µC/m²', 'Local Re'][m]}
            <code>{f(a[k][j] * [1e6, 1, 1, 0.001, 1e6, 1][m], 6)}</code>
          </div>
        ))}
      </div>
      <div className="jfoot">
        <b>Asymptotic outlet</b> · z = {f(a.z.at(-1)! * 1000)} mm　R = {f(a.radius.at(-1)! * 1e6)}{' '}
        µm　χt = −¼　E = Eext. Bending can invalidate this boundary. No dry prediction or morphology
        transfer.
        <details>
          <summary>Boundary residuals and scaled outlet balance</summary>
          <p>y, w, χt, E/F　{d.bc.map((v) => f(v)).join(' · ')}</p>
          {Object.entries(d.outlet).map(([k, v]) => (
            <span key={k}>
              {k} {f(v)}　
            </span>
          ))}
        </details>
      </div>
    </>
  );
}
export function Charged({ tree, change }: { tree: React.ReactNode; change: (n: number) => void }) {
  const [left, lw] = useState(225),
    [right, rw] = useState(310),
    [form, set] = useState<Record<string, string>>(example),
    [job, show] = useState<Job>(),
    [busy, work] = useState(''),
    [err, fail] = useState<Error | string>(''),
    [note, say] = useState('Feng benchmark · inlet slope ≈ 3.5 exceeds 0.1');
  const serial = useRef(0),
    key = useRef(''),
    timer = useRef<number>(0);
  function cancel(k: string) {
    if (k) void api('charged', { action: 'cancel', key: k, payload: {} }).catch(() => {});
  }
  function clear() {
    ++serial.current;
    window.clearTimeout(timer.current);
    cancel(key.current);
    key.current = '';
  }
  function edit(msg = 'Inputs changed · solve again') {
    clear();
    show(undefined);
    work('');
    fail('');
    say(msg);
  }
  useEffect(() => {
    const leave = () => edit('Study closed');
    window.addEventListener('pagehide', leave);
    return () => {
      window.removeEventListener('pagehide', leave);
      clear();
    };
  }, []);
  async function solve() {
    edit('');
    const n = serial.current;
    try {
      const data: Numbers = {};
      for (const [k, label, , , factor] of inputs) {
        if (!form[k].trim() || !Number.isFinite(+form[k]))
          throw new Problem('Enter ' + label, 'charged.required', 'input', k);
        data[k] = +form[k] * factor;
      }
      work('Solving two branches…');
      const s = await api<{ key: string }>('charged', { action: 'start' });
      if (n !== serial.current) {
        cancel(s.key);
        return;
      }
      key.current = s.key;
      timer.current = window.setTimeout(() => edit('Expired · solve again'), 900000);
      const out = await api<Job>('charged', {
        action: 'calculate',
        key: s.key,
        payload: { ...data, schema: 'esresearch.charged-jet/1.0', accepted: true },
      });
      if (n === serial.current) {
        show(out);
        if (window.innerWidth <= 1120)
          requestAnimationFrame(() =>
            document.querySelector('.jwork main')?.scrollIntoView({ block: 'start' }),
          );
        work('');
        say('Temporary study · 15 min from start');
      }
    } catch (e) {
      if (n === serial.current) {
        edit('No profile retained');
        fail(e as Error);
      }
    }
  }
  async function save(format: string) {
    if (!job) return;
    const n = serial.current;
    work('Preparing download…');
    fail('');
    try {
      const response = await request('charged', {
        action: 'export',
        key: key.current,
        payload: { format, digest: job.digest },
      });
      if (n !== serial.current) return;
      await browserDownload(response, 'S3-charged', () => serial.current === n);
      if (n === serial.current) say(format.toUpperCase() + ' sent to browser');
    } catch (e) {
      if (n === serial.current) fail(e as Error);
    } finally {
      if (n === serial.current) work('');
    }
  }
  return (
    <div className="morph physics jwork">
      <div className="mbar mtools">
        <Reader id={'S3.charged'} />
        <b>S3　/　Steady charged jet</b>
        <Calculate id={'S3.charged'} scope={'Newtonian'} disabled={!!busy} submit={solve}>
          Solve jet
        </Calculate>
        <button disabled={!busy && !job} onClick={() => edit('Study cancelled')}>
          Cancel
        </button>
        <span role="status">{busy || note}</span>
        <span className="spacer" />
        {['Manifest JSON', 'Profile CSV', 'Profile SVG', 'Study ZIP'].map((label) => (
          <button
            title={exportHint(label)}
            key={label}
            disabled={!job || !!busy}
            onClick={() => save(label.split(' ')[1].toLowerCase())}
          >
            {label}
          </button>
        ))}
      </div>
      {err && <Feedback message={err} clear={() => fail('')} />}
      <div className="workspace mbody">
        <aside className="mleft" style={{ width: left }}>
          {tree}
          {head('Conditional routes')}
          {['Mass continuity', 'Wet to dry', 'Prescribed jet evolution', 'Steady charged jet'].map(
            (name, j) => (
              <button
                key={name}
                className="mexample"
                aria-pressed={j === 3}
                onClick={() => change(j)}
              >
                <span aria-hidden className="pcode">
                  0{j + 1}
                </span>
                {name}
              </button>
            ),
          )}
          {job && <Diagnostics job={job} />}
          {head('Feng · Phys. Fluids 2002')}
          <p>
            <a href="https://doi.org/10.1063/1.1510664" target="_blank" rel="noreferrer">
              10.1063/1.1510664 ↗
            </a>
            <br />
            §II · equations 1–2, 7–8, 10–17
          </p>
          <p>
            Isothermal, Newtonian and incompressible. Surface charge and line-field approximation.
            No evaporation, instability or calibration.
          </p>
          <p className="conditional">
            Uniform imposed field. Inlet charge is an independent closure. The asymptotic outlet may
            fail before whipping.
          </p>
        </aside>
        <Split side="left" value={left} max={315} resize={lw} />
        <main className="physmain">
          {job ? (
            <Results job={job} />
          ) : (
            <>
              <div className="mbar">
                <b>Mechanistic research model</b>
                <span className="spacer" />
                Wet jet · steady axial balance
              </div>
              <div className="jplan">
                <svg viewBox="0 0 660 255" role="img" aria-label="Straight jet boundary diagram">
                  <defs>
                    <marker
                      id="jTip"
                      viewBox="0 0 10 10"
                      refX="8"
                      refY="5"
                      markerWidth="7"
                      markerHeight="7"
                      orient="auto-start-reverse"
                    >
                      <path d="M0 0L10 5L0 10Z" fill="currentColor" />
                    </marker>
                  </defs>
                  <g fill="none" stroke="currentColor" strokeWidth="1.6">
                    <path
                      d="M36 70H119V84H36M36 166H119V180H36M119 84Q178 117 555 119V131Q178 133 119 166Z"
                      fill="currentColor"
                      fillOpacity=".09"
                    />
                    <path d="M30 125H614" strokeDasharray="9 4 2 4" markerEnd="url(#jTip)" />
                    <path d="M119 55V205M555 55V205" strokeDasharray="4 4" />
                    <path
                      d="M122 201H552M99 87V123"
                      markerStart="url(#jTip)"
                      markerEnd="url(#jTip)"
                    />
                    <path d="M195 50H475M32 108H64" markerEnd="url(#jTip)" />
                  </g>
                  <g fill="currentColor" fontSize="14">
                    <text x="126" y="46">
                      z = 0
                    </text>
                    <text x="529" y="46">
                      z = L
                    </text>
                    <text x="228" y="38">
                      Uniform background Eext
                    </text>
                    <text x="41" y="100">
                      Q, I
                    </text>
                    <text x="73" y="115">
                      R₀
                    </text>
                    <text x="606" y="147">
                      +z
                    </text>
                    <text x="134" y="178">
                      σin
                    </text>
                    <text x="285" y="223">
                      Straight span L
                    </text>
                    <text x="407" y="102">
                      Wet interface
                    </text>
                  </g>
                </svg>
                <small>
                  Boundary schematic · positive polarity convention · illustrative contour
                </small>
              </div>
              <div className="jguide">
                <h3>Four coupled balances</h3>
                <code>πR²v = Q　　 πR²KE + 2πRvσ = I</code>
                <code>ρvv′ = ρg + 3η(R²v′)′/R² + γR′/R² + σσ′/εₐ + (εₗ−εₐ)EE′ + 2σE/R</code>
                <code>E = Eext − ln(L/R₀) [(σR)′/εₐ − β(ER²)″/2]</code>
                <p>
                  Set the jet current, entrance charge and field with matching signs. Specify the
                  jet radius and straight span independently of the bore and electrode gap.
                </p>
                <p>
                  At entry R = R₀ and σ = σin. At exit R + 4LR′ = 0 and E = Eext. The solver checks
                  both initial guesses and marks steep regions.
                </p>
                <strong>Research solution only · no final dry diameter</strong>
              </div>
            </>
          )}
        </main>
        <Split side="right" value={right} max={440} resize={rw} />
        <aside className="mright" style={{ width: right }}>
          {head('Process · independent inputs')}
          <button
            onClick={() => {
              edit('Feng benchmark · inlet slope ≈ 3.5 exceeds 0.1');
              set(example);
            }}
          >
            Feng benchmark
          </button>
          <small className="caution">
            Feng benchmark · outside the slenderness screen. Numerical comparison only.
          </small>
          {inputs.map(([k, label, unit], j) => (
            <div key={k}>
              {j === 5 && head('Material · absolute permittivities')}
              {j === 11 && head('Boundary conditions')}
              <label className="mnum">
                <span>{label}</span>
                <input
                  data-field={k}
                  aria-label={label}
                  type="number"
                  step="any"
                  value={form[k]}
                  onChange={(e) => {
                    edit();
                    set({ ...form, [k]: e.target.value });
                  }}
                />
                <small>{unit}</small>
              </label>
            </div>
          ))}
          <small>
            Positive axis downstream · 0.01 µS/cm = 10⁻⁶ S/m. Use actual jet current, excluding
            leakage.
          </small>

          <Calculate id={'S3.charged'} scope={'Newtonian'} disabled={!!busy} submit={solve}>
            Calculate wet profile
          </Calculate>
          {head('Numerical limits')}
          <small>
            Adaptive collocation · 2,600 nodes · 25 s<br />
            Power-law outlet · no automatic transfer
          </small>
        </aside>
      </div>
    </div>
  );
}
