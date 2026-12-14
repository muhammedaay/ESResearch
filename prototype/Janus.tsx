import { Problem } from './domain';
import { exportHint } from './engineering';
import { Reader } from './Methods';
import { Calculate, Feedback } from './Controls';
import { useRef, useEffect, useState } from 'react';
import { api, request } from './domain';
import { browserDownload } from './Downloads';
import { Split } from './Instrument';
import './janus.css';

type Seg = { length: string; angle: string };
type Tube = {
  id: string;
  face: string;
  count: string;
  radius: string;
  access: string;
  segments: Seg[];
};
type Form = Record<string, string>;
const initial: Form = {
  a: '100',
  height: '80',
  gamma: '72',
  mu: '1',
  rho: '1000',
  window: '200',
  cutoff: '0.000001',
  A: 'Layer A',
  B: 'Layer B',
};
const screen: Form = {
  radius: '15',
  gap: '3',
  pressure: '1404.878',
  gamma: '72',
  limit: '5',
  available: '2',
};
const tube: Tube = {
  id: 'T',
  face: 'through',
  count: '1',
  radius: '10',
  access: '10',
  segments: [
    { length: '20', angle: '95' },
    { length: '80', angle: '55' },
  ],
};
const slow = { ...initial, mu: '10' };
const reference = (angle = 90): Tube => ({
  ...tube,
  radius: '2',
  segments: tube.segments.map((s, i) => ({ ...s, angle: String(i ? 180 - angle : angle) })),
});
const side: Tube = {
  id: 'S',
  face: 'B',
  count: '4',
  radius: '15',
  access: '10',
  segments: [{ length: '500', angle: '40' }],
};
const params: [string, string, string, number][] = [
  ['a', 'Footprint radius', 'µm', 1e-6],
  ['height', 'Drop height', 'µm', 1e-6],
  ['gamma', 'Surface tension', 'mN/m', 0.001],
  ['mu', 'Viscosity', 'mPa s', 0.001],
  ['rho', 'Density (optional)', 'kg/m³', 1],
  ['window', 'Observation', 'ms', 0.001],
  ['cutoff', 'Volume cutoff', 'V/V₀', 1],
];
const opening: [string, string, string, number][] = [
  ['radius', 'Aperture radius', 'µm', 1e-6],
  ['gap', 'Gap distance', 'µm', 1e-6],
  ['pressure', 'Pressure', 'Pa', 1],
  ['gamma', 'Surface tension', 'mN/m', 0.001],
  ['limit', 'Max sag (optional)', 'µm', 1e-6],
  ['available', 'Liquid available', 'pL', 1e-15],
];
type State = {
  flux: number;
  t: number;
  x: number[];
  stage: number[];
  q: number[];
  drop: number;
  through: number;
  side: number;
  height: number;
  angle: number;
  pressure: number;
  release: number;
  work: number;
  dissipation: number;
  residual: number;
};
type Path = { id: string; ids: string[]; through: boolean; ends: number[]; pc: number[] };
type Run = {
  paths: Path[];
  face: string;
  status: string;
  duration: number;
  arrival: number | null;
  initial: number;
  steps: number;
  calls: number;
  warnings: string[];
  Re: number | null;
  Ca: number;
  Bo: number | null;
  opening: number;
  defects: Record<string, number>;
  events: { id: string | null; time: number; kind: string; segment: number | null }[];
  states: State[];
};
type Study = {
  runs: Run[];
  clock: number[];
  conductance: number;
  inputs: {
    a: number;
    faces: string[];
    paths: { id: string; segments: { length: number; angle: number }[] }[];
  };
};
type Aperture = {
  status: string;
  reasons: string[];
  inputs: { radius: number; gap: number; limit: number | null; pressure: number };
  ceiling: number;
  sag: number | null;
  volume: number | null;
  pressureMargin: number | null;
  volumeMargin: number | null;
  sagVolume: number | null;
  curvature: number | null;
  required: number | null;
};
type Job = { digest: string; ms: number; result: Study | Aperture };
const f = (n: number | null, d = 5) => (n === null ? '—' : Number(n.toPrecision(d)).toString());
const h = (s: string) => <div className="mhead">{s}</div>;
const row = (s: string, v: string) => (
  <div className="jnrow" key={s}>
    <span>{s}</span>
    <code>{v}</code>
  </div>
);
const end = (arr: number[]) => arr[arr.length - 1];
const title = (a: Run) => (a.face === 'A' ? 'A → B' : 'B → A');
const time = (us: number) => (us >= 1000 ? f(us / 1000, 6) + ' ms' : f(us, 6) + ' µs');
const arc = (x: number, y: number, b: number, s: number, up: boolean) => {
  const R = (b * b + s * s) / (2 * s);
  return (
    'M' +
    (x - b) +
    ' ' +
    y +
    (s ? 'A' + R + ' ' + R + ' 0 0 ' + (up ? 1 : 0) + ' ' + (x + b) + ' ' + y : 'h' + 2 * b) +
    'Z'
  );
};
function Frame({
  run,
  index,
  a,
  label,
  groups,
}: {
  groups: Study['inputs']['paths'];
  run: Run;
  index: number;
  a: number;
  label: string;
}) {
  const stopped = index >= run.states.length - 1;
  const s = run.states[Math.min(index, run.states.length - 1)];
  return (
    <section className="jnframe">
      <div className="mbar">
        <b>
          {title(run)} · {label}
        </b>
        <span className="spacer" />
        {stopped ? run.status + ' · ' + time(s.t) : time(s.t)}
      </div>
      <svg viewBox="0 0 350 94" role="img" aria-label={run.face + ' computed drop'}>
        <path d="M12 81H338" stroke="currentColor" />
        <path
          d={arc(94, 80, 73, (s.height / a) * 73, true)}
          fill="#449bdf55"
          stroke="currentColor"
          strokeWidth="1.6"
        />
        <path d="M21 84V76M167 84V76M94 9V84" stroke="currentColor" strokeDasharray="3 4" />
        <g fontSize="12" fill="currentColor">
          <text x="183" y="23">
            V　{f(s.drop / 1e6)} nL
          </text>
          <text x="183" y="40">
            p　{f(s.pressure)} Pa
          </text>
          <text x="183" y="57">
            H　{f(s.height)} µm
          </text>
          <text x="183" y="74">
            θapp　{f(s.angle)}°
          </text>
        </g>
      </svg>
      {run.paths.map((p, j) => {
        const L = end(p.ends),
          i = s.stage[j],
          pc = p.pc[i];
        const segments = groups.find((g) => g.id === p.id)!.segments.slice();
        if (run.face === 'B' && p.through) segments.reverse();
        const xp = (100 * s.x[j]) / L;
        return (
          <div className="jnpath" key={p.id}>
            <div className="jnrow">
              <b>
                {p.id} ×{p.ids.length} · {p.through ? 'through' : 'side'}
              </b>
              <code>
                {f(s.x[j])} / {f(L)} µm
              </code>
            </div>
            <div
              className="path06"
              role="img"
              aria-label={run.face + ' inlet ' + p.id + ' ' + s.x[j] + ' of ' + L + ' µm'}
            >
              {segments.map((seg, m) => (
                <div
                  key={m}
                  title={f(seg.length * 1e6, 7) + ' µm · θ ' + seg.angle + '°'}
                  style={{
                    width: (100 * seg.length * 1e6) / L + '%',
                    background:
                      seg.angle > 90 ? '#c785342d' : seg.angle < 90 ? '#198ec22a' : 'var(--strip)',
                  }}
                >
                  {seg.angle}°
                </div>
              ))}
              <em style={{ width: xp + '%', background: p.through ? '#159ec5' : '#cd8824' }} />
              <i style={{ left: xp + '%' }} />
            </div>
            <small>
              {run.face} inlet →{' '}
              {p.through ? (run.face === 'A' ? 'B' : 'A') + ' face' : 'vented store'} ·{' '}
              {segments.map((seg) => f(seg.length * 1e6) + ' µm / ' + seg.angle + '°').join(' → ')}
            </small>
            <br />
            <small>
              {pc === undefined
                ? p.through
                  ? 'Arrived'
                  : 'Full'
                : (s.q[j] > 0 ? 'Advancing' : 'Pinned') + ' · Pc ' + f(pc) + ' Pa'}
              　·　{f(s.q[j] / 1000)} nL/ms
            </small>
          </div>
        );
      })}
      <div className="jnrow">
        <span>Through {f(s.through / 1e6)} nL</span>
        <span>Side {f(s.side / 1e6)} nL</span>
      </div>
    </section>
  );
}
function Traces({ r, i, seek }: { r: Study; i: number; seek: (v: number) => void }) {
  const [view, select] = useState('Inventory');
  const traces: { name: string; data: [number, number][]; color: string; dashed: boolean }[] = [];
  const names = ['Inventory', 'Fronts', 'Pressure', 'Work'];
  const palette = ['#55e7ed', '#ffbf68', '#82e988', '#ef8da5', '#a9a6ff', '#e6ef8d'];
  r.runs.forEach((run, d) => {
    const add = (key: string, fn: (s: State) => number | undefined, step = false) => {
      const data: [number, number][] = [];
      run.states.forEach((s) => {
        const y = fn(s);
        if (step && data.length) data.push([s.t, data[data.length - 1][1]]);
        if (y !== undefined) data.push([s.t, y]);
      });
      if (data.length)
        traces.push({
          name: run.face + ' ' + key,
          data,
          color: palette[traces.length % palette.length],
          dashed: d === 1,
        });
    };
    if (view === 'Inventory') {
      add('drop', (s) => s.drop / 1e6);
      add('side', (s) => s.side / 1e6);
      add('through', (s) => s.through / 1e6);
    }
    if (view === 'Fronts') run.paths.forEach((p, j) => add(p.id, (s) => s.x[j]));
    if (view === 'Pressure') {
      add('drop', (s) => s.pressure);
      run.paths.forEach((p, j) => add(p.id + ' entry', (s) => p.pc[s.stage[j]], true));
    }
    if (view === 'Work') {
      add('release', (s) => s.release);
      add('wall', (s) => s.work);
      add('viscous', (s) => s.dissipation);
    }
  });
  const ts = end(r.clock),
    values = traces.flatMap((t) => t.data.map((a) => a[1])),
    min = Math.min(...values, 0),
    max = Math.max(...values, 0);
  const x = (t: number) => 80 + (650 * t) / (ts || 1),
    y = (v: number) => 174 - (158 * (v - min)) / (max - min || 1);
  return (
    <>
      <div className="mbar">
        {names.map((k) => (
          <button key={k} aria-pressed={view === k} onClick={() => select(k)}>
            {k}
          </button>
        ))}
        <span className="spacer" />
        {['nL', 'µm', 'Pa', 'pJ'][names.indexOf(view)]} · A solid / B dashed
      </div>
      <div className="jntrace">
        <div>
          {traces.map((t) => (
            <span key={t.name} style={{ color: t.color }}>
              {t.name}
            </span>
          ))}
        </div>
        <svg
          viewBox="0 0 760 216"
          role="img"
          aria-label={view + ' histories'}
          onPointerDown={(e) => {
            const transform = e.currentTarget.getScreenCTM();
            if (!transform) return;
            const u = new DOMPoint(e.clientX, e.clientY).matrixTransform(transform.inverse()).x;
            seek(
              r.clock.reduce(
                (k, t, n) => (Math.abs(x(t) - u) < Math.abs(x(r.clock[k]) - u) ? n : k),
                0,
              ),
            );
          }}
        >
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <g key={t}>
              <path
                d={'M80 ' + (174 - 158 * t) + 'h650M' + (80 + t * 650) + ' 16v158'}
                stroke="#304655"
              />
              <text x="71" y={178 - 158 * t} textAnchor="end">
                {f(min + t * (max - min), 3)}
              </text>
              {(ts > 0 || t === 0) && (
                <text textAnchor="middle" x={80 + t * 650} y="192">
                  {f(ts * t, 4)}
                </text>
              )}
            </g>
          ))}
          {traces.map((t) => (
            <g key={t.name}>
              <title>
                {t.name} · {['nL', 'µm', 'Pa', 'pJ'][names.indexOf(view)]} · click to inspect time
              </title>
              <polyline
                fill="none"
                stroke={t.color}
                strokeWidth="2"
                strokeDasharray={t.dashed ? '6 4' : ''}
                points={t.data.map(([a, b]) => x(a) + ',' + y(b)).join(' ')}
              />
              <circle cx={x(t.data.at(-1)![0])} cy={y(t.data.at(-1)![1])} r="3.5" fill={t.color} />
            </g>
          ))}
          <path stroke="white" strokeDasharray="3 3" d={'M' + x(r.clock[i]) + ' 10v169'} />
          <text x="405" y="210" textAnchor="middle">
            Elapsed time · µs
          </text>
        </svg>
      </div>
    </>
  );
}
function Ledger({ run, i }: { run: Run; i: number }) {
  const s = run.states[Math.min(i, run.states.length - 1)];
  return (
    <section>
      <b>
        {title(run)} · work at {time(s.t)}
      </b>
      {row('Drop release', f(s.release) + ' pJ')}
      {row('Signed wall work', f(s.work) + ' pJ')}
      {row('Dissipated', f(s.dissipation) + ' pJ')}
      {row('Residual', f(s.residual) + ' pJ')}
      {row('Integrated uptake', f(s.flux / 1e6) + ' nL')}
    </section>
  );
}
function Details({ run, seek }: { run: Run; seek: (t: number) => void }) {
  return (
    <>
      {h(title(run) + ' · ' + run.status)}
      {row('Terminal', time(run.duration))}
      {row('Opening area', f(100 * run.opening) + '%')}
      {row('Peak Re', f(run.Re))}
      {row('Peak Ca', f(run.Ca))}
      {row('Bo', f(run.Bo))}
      {row('Steps / RHS', run.steps + ' / ' + run.calls)}
      {row('Max ΔV / V₀', f(run.defects.mass, 3))}
      {row('Flux mismatch', f(run.defects.mismatch, 3))}
      {row('Work error', f(run.defects.energy, 3))}
      {run.events.map((e, i) => (
        <button className="mexample jnevent" key={i} onClick={() => seek(e.time)}>
          {e.id} {e.kind} · {time(e.time)}
        </button>
      ))}
    </>
  );
}
function Section({ s }: { s: Aperture }) {
  const b = s.inputs.radius,
    gap = s.inputs.gap,
    limit = s.inputs.limit;
  const p = (k: number | null, scale = 1e6) => (k === null ? '—' : f(k * scale, 6));
  return (
    <>
      <div className="mbar">
        <b>Pinned aperture · independent section</b>
      </div>
      <div className="jnalert">
        {s.status} · {s.reasons.join(' · ') || 'Geometry only'}
      </div>
      <div className="jndrawing">
        <svg viewBox="0 0 670 332" aria-label="Computed aperture sag" role="img">
          <g stroke="currentColor" fill="none">
            <path d="M22 110H168M502 110H648" strokeWidth="12" />
            <path d="M168 62V125M502 62V125M168 76H502M335 55V302" strokeDasharray="4 3" />
            {s.sag !== null && (
              <path
                d={arc(335, 110, 167, (167 * s.sag) / b, false)}
                fill="#36a5da40"
                strokeWidth="2.3"
              />
            )}
            {limit !== null && (
              <path
                d={'M145 ' + (110 + (167 * limit) / b) + 'h380'}
                strokeDasharray="6 4"
                stroke="#bb823b"
              />
            )}
            {gap <= b && (
              <path
                d={'M153 ' + (110 + (167 * gap) / b) + 'h364'}
                stroke="#079b93"
                strokeWidth="2"
              />
            )}
          </g>
          <g fill="currentColor" fontSize="14" textAnchor="middle">
            <text x="335" y="30">
              Liquid · {f(s.inputs.pressure)} Pa above gas
            </text>
            <text x="335" y="56">
              Aperture diameter {p(2 * b)} µm
            </text>
            <text x="335" y="316">
              {s.sag === null ? 'No minor-cap equilibrium' : 'Sag ' + p(s.sag) + ' µm'}
            </text>
          </g>
        </svg>
        <small>
          Blue · imposed-pressure geometry　 Green · gap within domain　 Amber · declared pinning
          limit
        </small>
      </div>
      <div className="jngrid">
        <section>
          {row('Pressure required', p(s.required, 1) + ' Pa')}
          {row('Pressure margin', p(s.pressureMargin, 1) + ' Pa')}
          {row('Minor-cap ceiling', p(s.ceiling, 1) + ' Pa')}
          {row('Curvature sum', p(s.curvature, 1) + ' m⁻¹')}
        </section>
        <section>
          {row('Volume to gap', p(s.volume, 1e18) + ' µm³')}
          {row('Volume margin', p(s.volumeMargin, 1e18) + ' µm³')}
          {row('At imposed pressure', p(s.sagVolume, 1e18) + ' µm³')}
          {row('Gap', p(gap) + ' µm')}
        </section>
      </div>
      <p className="jnnote">
        The arc represents the pressure-only equilibrium where one exists. Margins refer to the gap.
        Actual pinning and liquid inventory may exclude that state. No prediction of rupture, bridge
        formation or breakthrough.
      </p>
    </>
  );
}
function Compare({ r, i, seek }: { r: Study; i: number; seek: (v: number) => void }) {
  const warning = r.runs
    .map((a) => (a.warnings.length ? a.face + ' · ' + a.warnings.join(', ') : ''))
    .filter(Boolean);
  return (
    <>
      <div className="mbar">
        <b>Internal arrival · synthetic comparison</b>
        <span className="spacer" />
        Independent paths · no outlet flow
      </div>
      <div className={warning.length ? 'jnalert' : 'jnalert clear06'}>
        {warning.length
          ? 'Advisory exceeded　' + warning.join('　/　')
          : 'Screening only · no empirical validation'}
        {r.runs[0].Re === null ? '　Density omitted · Re and Bo unknown' : ''}
      </div>
      <div className="jngrid">
        {r.runs.map((a, k) => (
          <Frame
            key={k}
            run={a}
            groups={r.inputs.paths}
            a={r.inputs.a * 1e6}
            index={i}
            label={r.inputs.faces[k]}
          />
        ))}
      </div>
      <div className="mbar">
        <button onClick={() => seek(0)}>Start</button>
        <input
          aria-label="Janus time"
          type="range"
          min={0}
          max={r.clock.length - 1}
          value={i}
          onChange={(e) => seek(+e.target.value)}
        />
        <code>{time(r.clock[i])}</code>
        <button onClick={() => seek(r.clock.length - 1)}>End</button>
      </div>
      <Traces r={r} i={i} seek={seek} />
      <div className="jngrid">
        {r.runs.map((a) => (
          <Ledger run={a} i={i} key={a.face} />
        ))}
      </div>
      <p className="jnnote">
        Caps use computed heights. Rails use each path’s own length. A stopped panel retains its
        last state and time. Separate saturated through conductance {f(r.conductance)} m³/(Pa s) in
        either direction.
      </p>
    </>
  );
}
function PathEditor({ paths, set }: { paths: Tube[]; set: (v: Tube[]) => void }) {
  function update(i: number, p: Partial<Tube>) {
    set(paths.map((v, n) => (i === n ? { ...v, ...p } : v)));
  }
  function add() {
    const id = Array.from({ length: 33 }, (_, i) => 'P' + (i + 1)).find(
      (label) => !paths.some((p) => p.id.toUpperCase() === label),
    )!;
    set([...paths, { ...tube, id }]);
  }
  return (
    <>
      {paths.map((p, i) => (
        <div key={i} className="jntube">
          <div className="jnfields">
            <label>
              ID
              <input
                aria-label={'ID ' + (i + 1)}
                value={p.id}
                onChange={(e) => update(i, { id: e.target.value })}
              />
            </label>
            <label>
              Access face
              <select
                aria-label={'Access face ' + (i + 1)}
                value={p.face}
                onChange={(e) => update(i, { face: e.target.value })}
              >
                <option value="through">Through</option>
                <option value="A">A side</option>
                <option value="B">B side</option>
              </select>
            </label>
            <label>
              Count
              <input
                aria-label={'Count ' + (i + 1)}
                value={p.count}
                type="number"
                min="1"
                onChange={(e) => update(i, { count: e.target.value })}
              />
            </label>
            <button
              aria-label={'Remove path ' + (i + 1)}
              disabled={paths.length === 1}
              onClick={() => set(paths.filter((_, n) => n !== i))}
            >
              ×
            </button>
          </div>
          <div className="jnfields two">
            {(['radius', 'access'] as const).map((k) => (
              <label key={k}>
                {k === 'radius' ? 'Radius' : 'Primed length'} · µm
                <input
                  aria-label={k + ' ' + (i + 1)}
                  value={p[k]}
                  type="number"
                  step="any"
                  onChange={(e) => update(i, { [k]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <div className="jnseg">
            <small>#</small>
            <small>Length · µm</small>
            <small>Wall θ · °</small>
            <span />
          </div>
          {p.segments.map((seg, m) => (
            <div className="jnseg" key={m}>
              <code>{m + 1}</code>
              {(['length', 'angle'] as const).map((k) => (
                <input
                  key={k}
                  aria-label={k + ' ' + (i + 1) + ' segment ' + (m + 1)}
                  value={seg[k]}
                  type="number"
                  step="any"
                  onChange={(e) =>
                    update(i, {
                      segments: p.segments.map((item, j) =>
                        j === m ? { ...item, [k]: e.target.value } : item,
                      ),
                    })
                  }
                />
              ))}
              <button
                aria-label={'Remove ' + (i + 1) + ' segment ' + (m + 1)}
                disabled={p.segments.length === 1}
                onClick={() => update(i, { segments: p.segments.filter((_, j) => m !== j) })}
              >
                −
              </button>
            </div>
          ))}
          <button
            disabled={p.segments.length >= 8}
            onClick={() => update(i, { segments: [...p.segments, { length: '', angle: '' }] })}
          >
            + Segment
          </button>
        </div>
      ))}
      <button onClick={add} disabled={paths.length >= 32}>
        + Path group
      </button>
    </>
  );
}
export function Janus({
  tree,
  back,
}: {
  tree: React.ReactNode;
  back: (mode: 'channel' | 'diffusion' | 'hydraulic') => void;
}) {
  const [left, lw] = useState(226),
    [right, rw] = useState(320),
    [ap, mode] = useState(false),
    [form, set] = useState<Form>(slow),
    [paths, list] = useState([reference(), side]),
    [storage, include] = useState(false),
    [job, show] = useState<Job>(),
    [i, seek] = useState(0),
    [busy, work] = useState(''),
    [err, fail] = useState<Error | string>(''),
    [note, say] = useState('Neutral walls · synthetic');
  const serial = useRef(0),
    key = useRef(''),
    timer = useRef(0);
  function cancel(k: string) {
    if (k) void api('janus', { action: 'cancel', key: k, payload: {} }).catch(() => {});
  }
  function release() {
    ++serial.current;
    clearTimeout(timer.current);
    cancel(key.current);
    key.current = '';
  }
  function edit(msg = 'Inputs changed') {
    release();
    show(undefined);
    work('');
    fail('');
    say(msg);
    seek(0);
  }
  function load(target: boolean, kind = 'Neutral walls') {
    const benchmark = kind === 'D3 benchmark';
    edit(
      target
        ? 'Independent aperture'
        : benchmark
          ? 'Mathematical benchmark · outside Re and Ca screens'
          : kind + ' · synthetic',
    );
    mode(target);
    set(target ? screen : benchmark ? initial : slow);
    list([benchmark ? tube : reference(kind === 'Contrast' ? 90.5 : 90), side]);

    include(benchmark);
  }
  useEffect(() => {
    const close = () => edit('Study closed');
    window.addEventListener('pagehide', close);
    return () => {
      window.removeEventListener('pagehide', close);
      release();
    };
  }, []);
  const spec = ap ? opening : params;
  async function solve() {
    edit('');
    const n = serial.current;
    try {
      if (!ap && +form.height > +form.a)
        throw new Problem(
          'Require height ≤ footprint radius. Use 0.01 µm up to the footprint radius.',
          'janus.height',
          'input',
          'height',
        );
      function num(v: string, k: string, factor = 1, field?: string) {
        if (!v.trim() || !Number.isFinite(+v * factor))
          throw new Problem('Enter ' + k, 'janus.required', 'input', field);
        return +v * factor;
      }
      const payload: Record<string, unknown> = {
        schema: ap ? 'esresearch.pinned-aperture/1.0' : 'esresearch.janus-paths/1.0',
        accepted: true,
      };
      for (const [k, label, , factor] of spec) {
        payload[k] =
          !form[k] && (k === 'rho' || k === 'limit') ? null : num(form[k], label, factor, k);
      }
      if (!ap) {
        payload.faces = [form.A, form.B];
        payload.paths = paths
          .filter((p) => storage || p.face === 'through')
          .map((p) => ({
            ...p,
            count: num(p.count, 'count'),
            radius: num(p.radius, 'path radius', 1e-6),
            access: num(p.access, 'primed length', 1e-6),
            segments: p.segments.map((s) => ({
              length: num(s.length, 'segment length', 1e-6),
              angle: num(s.angle, 'wall angle'),
            })),
          }));
      }
      work(ap ? 'Checking aperture…' : 'Solving both exposures…');
      const s = await api<{ key: string }>('janus', { action: 'start' });
      if (n !== serial.current) {
        cancel(s.key);
        return;
      }
      key.current = s.key;
      timer.current = window.setTimeout(() => edit('Study expired'), 900000);
      const out = await api<Job>('janus', { action: 'calculate', key: s.key, payload });
      if (n === serial.current) {
        show(out);
        work('');
        say('Temporary · ' + f(out.ms / 1000, 3) + ' s');
        if ('clock' in out.result) seek(out.result.clock.length - 1);
        if (window.innerWidth <= 1120)
          requestAnimationFrame(() =>
            document.querySelector('.janus main')?.scrollIntoView({ block: 'start' }),
          );
      }
    } catch (e) {
      if (n === serial.current) {
        edit('Nothing retained');
        fail(e as Error);
      }
    }
  }
  async function save(format: string) {
    if (!job) return;
    const n = serial.current;
    work('Preparing…');
    fail('');
    try {
      const response = await request('janus', {
        action: 'export',
        key: key.current,
        payload: { format: format === 'plate' ? 'json' : format, digest: job.digest },
      });
      if (n !== serial.current) return;
      if (format === 'plate') {
        const bytes = await response.arrayBuffer();
        const checksum = await sha(bytes);
        const record = JSON.parse(new TextDecoder().decode(bytes));
        if (
          checksum !== response.headers.get('X-Content-SHA256') ||
          record.digest !== job.digest ||
          !('runs' in record.result)
        )
          throw Error('Export verification failed. Apply again.');
        const svg = plate(record.result, job.digest);
        const raw = new TextEncoder().encode(svg);
        if (raw.byteLength > 1024 * 1024) throw Error('Figure exceeds 1 MiB.');
        const hash = await sha(raw.buffer);
        if (n !== serial.current) return;
        await browserDownload(
          new Response(raw, {
            headers: {
              'Content-Disposition':
                'attachment; filename="inventory-v1-' + hash.slice(0, 12) + '.svg"',
              'X-Content-SHA256': hash,
            },
          }),
          'S4-Janus',
          () => n === serial.current,
        );
      } else
        await browserDownload(
          response,
          ap ? 'S4-aperture' : 'S4-Janus',
          () => serial.current === n,
        );
      if (n === serial.current) say(format.toUpperCase() + ' sent to browser');
    } catch (e) {
      if (n === serial.current) fail(e as Error);
    } finally {
      if (n === serial.current) work('');
    }
  }
  const r = job?.result;
  const run = ap ? 'Check aperture' : 'Compare faces';
  return (
    <div className="morph physics janus">
      <div className="mbar mtools">
        <Reader id={ap ? 'S4.aperture' : 'S4.janus'} />
        <b>S4　/　Janus paths</b>
        <Calculate
          id={ap ? 'S4.aperture' : 'S4.janus'}
          scope={
            ap
              ? !!form.limit
              : [
                  storage,
                  !!form.rho,
                  paths
                    .filter((p) => storage || p.face === 'through')
                    .map((p) => [p.face, p.segments.length]),
                ]
          }
          disabled={!!busy}
          submit={solve}
        >
          {run}
        </Calculate>
        <button disabled={!busy && !job} onClick={() => edit('Study cancelled')}>
          Cancel
        </button>
        <span role="status">{busy || note}</span>
        <span className="spacer" />
        {!ap && (
          <button
            title="Separate print figure · inventory over time, limits and study digest"
            disabled={!job || !!busy}
            onClick={() => save('plate')}
          >
            Print SVG
          </button>
        )}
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
          {h('Transport model')}
          {[
            'Ideal layered capillary',
            'Saturated pore diffusion',
            'Saturated hydraulic flow',
            'Finite droplet / Janus paths',
          ].map((name, j) => (
            <button
              key={name}
              className="mexample"
              aria-pressed={j === 3}
              onClick={() => {
                if (j < 3) back((['channel', 'diffusion', 'hydraulic'] as const)[j]);
              }}
            >
              <span className="pcode" aria-hidden>
                0{j + 1}
              </span>
              {name}
            </button>
          ))}
          {h('Independent studies')}
          <button className="mexample" aria-pressed={!ap} onClick={() => ap && load(false)}>
            Finite droplet
          </button>
          <button className="mexample" aria-pressed={ap} onClick={() => !ap && load(true)}>
            Pinned aperture
          </button>
          {r &&
            'runs' in r &&
            r.runs.map((a) => (
              <Details key={a.face} run={a} seek={(t) => seek(r.clock.indexOf(t))} />
            ))}
          {h('Model boundary')}
          <p className="conditional">
            {ap
              ? 'Geometric reach only. Unknown pinning stays conditional. This test cannot open a path.'
              : 'Fresh dry paths with prefilled access. No retreat, gas trapping, evaporation, inertia or external drive.'}
          </p>
          <p>Synthetic hypotheses only. No measured PET/PS properties or steady rectification.</p>
        </aside>
        <Split side="left" value={left} max={310} resize={lw} />
        <main className="physmain">
          {r ? (
            'runs' in r ? (
              <Compare {...{ r, i, seek }} />
            ) : (
              <Section s={r} />
            )
          ) : (
            <>
              <div className="mbar">
                <b>{ap ? 'Pinned meniscus' : 'Finite reservoir · opposite exposures'}</b>
                <span className="spacer" />
                Synthetic study
              </div>
              <div className="jndrawing">
                <svg viewBox="0 0 620 295" role="img" aria-label="Boundary schematic">
                  <g fill="none" stroke="currentColor" strokeWidth="1.6">
                    {ap ? (
                      <>
                        <path d="M40 95H190M430 95H580" strokeWidth="9" />
                        <path d={arc(310, 95, 120, 55, false)} fill="#58aad525" />
                        <path d="M150 210H470M310 95V210" strokeDasharray="5 4" />
                      </>
                    ) : (
                      <>
                        <path d={arc(310, 115, 160, 94, true)} fill="#58aad525" />
                        <path d="M42 115H580M42 166H580M42 238H580M270 115V259M294 115V259M372 115V259M396 115V259" />
                        <path d="M186 115V136H62M206 115V154H62M310 20V115" strokeDasharray="6 3" />
                      </>
                    )}
                  </g>
                  <g fill="currentColor" fontSize="14">
                    {ap ? (
                      <>
                        <text x="199" y="65">
                          Pinned edge · circular aperture
                        </text>
                        <text x="320" y="193">
                          Gap d
                        </text>
                        <text x="206" y="235">
                          Independent target surface
                        </text>
                      </>
                    ) : (
                      <>
                        <text x="45" y="95">
                          Face A
                        </text>
                        <text x="45" y="262">
                          Face B
                        </text>
                        <text x="94" y="193">
                          Side storage
                        </text>
                        <text x="320" y="66">
                          H
                        </text>
                        <text x="296" y="280">
                          Through paths
                        </text>
                        <text x="426" y="146">
                          θ₁ · internal
                        </text>
                        <text x="426" y="205">
                          θ₂ · internal
                        </text>
                      </>
                    )}
                  </g>
                </svg>
                <small>Illustrative boundary arrangement · no computed state yet</small>
              </div>
              <div className="jnnote">
                <h3>
                  {ap
                    ? 'Can a pinned surface reach the gap?'
                    : 'Which face reaches internal arrival first?'}
                </h3>
                {ap ? (
                  <>
                    <p>
                      Set the pressure, aperture radius, available liquid and permitted sag
                      independently. Leave the pinning limit blank if unknown.
                    </p>
                    <code>p = 4γs / (b² + s²)　·　0 ≤ s ≤ b</code>
                  </>
                ) : (
                  <>
                    <p>
                      Set the footprint and initial height. Start with neutral walls, then try
                      Contrast. Enter through segments from A toward B. Reversing the exposure
                      reverses their order. Side branches draw from the same finite droplet only on
                      their accessible face.
                    </p>
                    <code>p = 4γH / (a² + H²)　·　Pc = −2γ cos θ / r</code>
                    <p>
                      Compare with and without side storage. The first internal arrival stops that
                      direction. The opposite direction has its own clock and stopping reason.
                    </p>
                  </>
                )}
                <p>
                  Review the inputs, confirm assumptions and select <b>{run}</b>.
                </p>
              </div>
            </>
          )}
        </main>
        <Split side="right" value={right} max={460} resize={rw} />
        <aside className="mright" style={{ width: right }}>
          {h(ap ? 'Aperture · independent inputs' : 'Pinned cap · H₀ ≤ a')}
          <div className="mrow">
            {ap ? (
              <button onClick={() => load(true)}>Load synthetic example</button>
            ) : (
              <>
                <button onClick={() => load(false)}>Neutral walls</button>
                <button
                  title="90.5° and 89.5° · fresh droplet for each face"
                  onClick={() => load(false, 'Contrast')}
                >
                  Contrast
                </button>
                <button
                  title="Original numerical regression · exceeds advisory screens"
                  onClick={() => load(false, 'D3 benchmark')}
                >
                  D3 benchmark
                </button>
                <small>
                  Neutral and contrast examples start within Re, Ca and Bo screens. D3 exceeds Re
                  and Ca.
                </small>
              </>
            )}
          </div>
          {spec.map(([k, label, unit]) => (
            <label key={k} className="mnum">
              <span>{label}</span>
              <input
                type="number"
                step="any"
                data-field={k}
                aria-label={label}
                value={form[k]}
                onChange={(e) => {
                  edit();
                  set({ ...form, [k]: e.target.value });
                }}
              />
              <small>{unit}</small>
            </label>
          ))}
          {!ap && (
            <>
              <small>Apparent drop angle ≤90°. θ below is the internal advancing wall angle.</small>
              {h('Path groups · through order A → B')}
              <div className="jnfields two">
                {['A', 'B'].map((k) => (
                  <label key={k}>
                    Face {k}
                    <input
                      value={form[k]}
                      maxLength={16}
                      onChange={(e) => {
                        edit();
                        set({ ...form, [k]: e.target.value });
                      }}
                    />
                  </label>
                ))}
              </div>
              <label className="pconfirm">
                <input
                  type="checkbox"
                  checked={storage}
                  onChange={(e) => {
                    edit();
                    include(e.target.checked);
                  }}
                />{' '}
                Include side storage
              </label>
              {!storage && <small>All side groups excluded from this study.</small>}
              <PathEditor
                paths={paths}
                set={(v) => {
                  edit();
                  list(v);
                }}
              />
            </>
          )}

          <Calculate
            id={ap ? 'S4.aperture' : 'S4.janus'}
            scope={
              ap
                ? !!form.limit
                : [
                    storage,
                    !!form.rho,
                    paths
                      .filter((p) => storage || p.face === 'through')
                      .map((p) => [p.face, p.segments.length]),
                  ]
            }
            disabled={!!busy}
            submit={solve}
          >
            {ap ? 'Evaluate geometry' : 'Run comparison'}
          </Calculate>
          {job && (
            <p>
              <small>SHA-256 {job.digest.slice(0, 16)} · 15 min</small>
            </p>
          )}
        </aside>
      </div>
    </div>
  );
}
async function sha(b: ArrayBuffer) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))]
    .map((v) => v.toString(16).padStart(2, '0'))
    .join('');
}
function plate(
  study: Study & { inputs: { gamma: number; height: number; mu: number } },
  digest: string,
) {
  const doc = document.implementation.createDocument('http://www.w3.org/2000/svg', 'svg', null);
  const svg = doc.documentElement;
  svg.setAttribute('viewBox', '0 0 1080 624');
  svg.setAttribute('width', '1080');
  svg.setAttribute('height', '624');
  const el = (tag: string, attrs: Record<string, string | number>, label = '') => {
    const node = doc.createElementNS(svg.namespaceURI, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    node.textContent = label;
    svg.appendChild(node);
  };
  const text = (x: number, y: number, t: string, size = 15) =>
    el(
      'text',
      { x, y, 'font-size': size, 'font-family': 'Helvetica, Arial, sans-serif', fill: '#142d46' },
      t,
    );
  el('title', {}, 'Janus inlet comparison · volume inventory');
  el('rect', { width: 1080, height: 624, fill: 'white' });
  text(44, 46, 'Finite droplet   /   Volume inventory', 28);
  text(797, 45, 'S4   ·   Janus 1.0   /   Figure 1.0');
  const q = study.inputs;
  text(
    44,
    79,
    'Pinned cap   ·   a ' +
      f(q.a * 1e6) +
      ' µm   ·   H₀ ' +
      f(q.height * 1e6) +
      ' µm   ·   γ ' +
      f(q.gamma * 1000) +
      ' mN/m   ·   μ ' +
      f(q.mu * 1000) +
      ' mPa·s   ·   same initial state',
  );
  const keys = ['drop', 'through', 'side'] as const,
    colors = ['#1054aa', '#006e58', '#b34410'];
  keys.forEach((k, i) => {
    const x = 44 + 196 * i;
    el('line', {
      x1: x,
      x2: x + 38,
      y1: 112,
      y2: 112,
      stroke: colors[i],
      'stroke-width': 3,
      'stroke-dasharray': ['none', '10 4', '3 3'][i],
    });
    text(x + 48, 117, ['Drop', 'Through paths', 'Lateral stores'][i]);
  });
  const max = end(study.clock),
    ms = max >= 1000;
  study.runs.forEach((r, i) => {
    const x = 85 + 515 * i,
      width = 412,
      bottom = 410;
    text(x, 161, title(r) + '    /    ' + r.status + ' at ' + time(r.duration), 18);
    text(x, 187, 'Volume (nL)');
    for (let j = 0; j <= 4; j++) {
      const y = bottom - 50 * j;
      el('path', { d: 'M' + x + ' ' + y + 'h' + width, stroke: '#c6d0dc' });
      text(x - 69, y + 5, f((r.initial * j) / 4e6, 4), 13);
      if (max || j === 0) text(x - 6 + (width * j) / 4, 434, f((max * j) / (ms ? 4000 : 4), 4), 13);
    }
    el('path', { d: 'M' + x + ' 210v200h' + width, stroke: '#233b50', fill: 'none' });
    text(x + 145, 465, 'Elapsed time (' + (ms ? 'ms' : 'µs') + ')');
    keys.forEach((k, j) => {
      const points = r.states.map((s) => [
        x + (width * s.t) / (max || 1),
        bottom - (200 * s[k]) / r.initial,
      ]);
      el('polyline', {
        points: points.join(' '),
        fill: 'none',
        stroke: colors[j],
        'stroke-width': 2.5,
        'stroke-dasharray': ['none', '10 4', '3 3'][j],
      });
      const [cx, cy] = endPoint(points);
      el('circle', { cx, cy, r: 4, fill: colors[j] });
    });
    text(x, 498, 'Peak Re ' + f(r.Re) + '   ·   Ca ' + f(r.Ca) + '   ·   Bo ' + f(r.Bo));
    text(
      x,
      521,
      r.warnings.length
        ? 'Advisory exceeded   ' + r.warnings.join(', ')
        : r.Re == null
          ? 'Density absent · inertia unknown'
          : 'Within sampled advisory screens',
    );
  });
  text(
    44,
    567,
    'Synthetic independent paths with primed access. No retreat or inertia. First internal arrival ends the run. No outlet flux.',
  );
  text(44, 594, 'Study SHA-256   ' + digest, 14);
  return new XMLSerializer().serializeToString(svg);
}
function endPoint(points: number[][]) {
  return points[points.length - 1];
}
