import { exportHint } from './engineering';
import { Reader } from './Methods';
import { Calculate, Feedback, Transfer } from './Controls';
import { Charged } from './Charged';
import { Transport, type Frozen } from './Transport';
import { useState, useEffect, useRef } from 'react';
import { Morphology } from './Morphology';
import { api, request, fmt } from './domain';
import { browserDownload } from './Downloads';
import { Split } from './Instrument';
import './physics.css';

type Dry = { id: string; diameter: number; request: object };
type Electrode = {
  schema: string;
  geometry: string;
  unit: string;
  vUnit: string;
  outer: number;
  height?: number;
  radius?: number;
  length?: number;
  gap: number;
  voltage: number;
  nr: number;
  nz: number;
  source: string | null;
};
type Strand = {
  schema: string;
  route: string;
  inputs: Record<string, { value: number; unit: string }>;
  accept: boolean;
  axis: string;
};
type Catalog = {
  field: Electrode[];
  fiber: Strand[];
  g1: { voltage: number; gap: number; digest: string } | null;
  assume: Record<string, string>;
  units: Record<string, Record<string, number>>;
};
type Stats = {
  nr: number;
  nz: number;
  iterations: number;
  residual: number;
  flux: number;
  dr: number;
  dz: number;
  fixed: number;
  resolvedRadius: number;
  resolvedGap: number;
  resolvedEnd: number;
  probe: Record<string, number>;
};
type Component = 'phi' | 'magnitude' | 'Er' | 'Ez';
type Solution = {
  stats: Stats;
  refinement: Stats | null;
  domain: { R: number; H: number; gap: number; voltage: number };
  r: number[];
  z: number[];
  mask: number[][];
  nominal: number;
  limits: string;
  request: Electrode;
} & Record<Component, (number | null)[][]>;
type Study = {
  dryNM: number;
  dryUM: number;
  fluxKgS: number | null;
  request: Strand;
  sweep: [number, number][];
  elasticities: Record<string, number>;
  assumptions: string;
  limits: string;
};
type Applied = { ms: number; digest: string; result: Solution | Study };
const tools = ['Morphology', 'Electrostatic Field', 'Fiber Formation', 'Membrane Transport'];
const names: Record<string, string> = {
  flow: 'Feed Q',
  solids: 'Dry solids c',
  density: 'True density ρ',
  speed: 'Dry speed u',
  wet: 'Wet diameter D',
  fraction: 'Volume fraction f',
};
const quantities: Record<Component, string> = {
  phi: 'Potential',
  magnitude: '|E|',
  Er: 'Er',
  Ez: 'Ez',
};
const show = (v: number) => Number(v.toPrecision(5)).toString();
const convert = (v: number, factor: number) => Number((v * factor).toPrecision(14));
function head(s: string) {
  return <div className="mhead">{s}</div>;
}
export function Simulation() {
  const [id, set] = useState(0),
    [dry, send] = useState<Dry>(),
    [route, change] = useState(0),
    jet = route === 2,
    [source, load] = useState<Frozen>();

  function open(i: number, d?: Dry) {
    set(i);
    change(0);
    load(undefined);
    send(d);
  }
  const tree = (
    <div className="stree">
      {head('Simulation')}
      {tools.map((n, i) => (
        <button
          key={n}
          aria-pressed={i === id}
          onClick={() => {
            if (i !== id) open(i);
          }}
        >
          <b>S{i + 1}</b>
          {n}
        </button>
      ))}
    </div>
  );
  return id === 0 ? (
    <Morphology
      tree={tree}
      dry={dry}
      analyze={(s) => {
        open(3);
        load(s);
      }}
    />
  ) : route === 3 ? (
    <Charged tree={tree} change={change} />
  ) : id === 3 || jet ? (
    <Transport
      key={id}
      tree={tree}
      jet={jet}
      change={change}
      source={source}
      back={() => open(jet ? 2 : 0)}
      transfer={(d) => open(0, d)}
    />
  ) : (
    <Physics
      evolve={() => change(2)}
      charge={() => change(3)}
      initial={route}
      key={id}
      field={id === 1}
      tree={tree}
      transfer={(d) => open(0, d)}
    />
  );
}
type Props = {
  evolve: () => void;
  charge: () => void;
  initial: number;
  field: boolean;
  tree: React.ReactNode;
  transfer: (d: Dry) => void;
};
function Physics(props: Props) {
  const [cat, set] = useState<Catalog>(),
    [msg, fail] = useState('');
  useEffect(() => {
    api<Catalog>('physics', { action: 'catalog' })
      .then(set)
      .catch((e) => fail(e.message));
  }, []);
  return cat ? (
    <Work {...props} cat={cat} />
  ) : (
    <main>
      {props.tree}
      {msg || 'Loading methods…'}
    </main>
  );
}
function Work({ charge, initial, evolve, cat, tree, field, transfer }: Props & { cat: Catalog }) {
  const [q, set] = useState(cat.field[0]),
    [s, setS] = useState(cat.fiber[initial]),
    [result, apply] = useState<Applied>(),
    [busy, working] = useState(''),
    [error, fail] = useState<Error | string>(''),
    [note, say] = useState(''),
    [k, component] = useState<Component>('phi'),
    [i, index] = useState(0),
    [consent, agree] = useState(false),
    [left, lw] = useState(201),
    [right, rw] = useState(295);
  const key = useRef(''),
    serial = useRef(0),
    timer = useRef(0);
  const rod = q.geometry === 'needle',
    mass = s.route === 'mass',
    studio = field ? 'field' : 'fiber';
  function release() {
    serial.current++;
    clearTimeout(timer.current);
    if (key.current)
      api('physics', { action: 'cancel', key: key.current, payload: {} }).catch(() => {});
    key.current = '';
  }
  function clear() {
    release();
    apply(undefined);
    fail('');
    working('');
    agree(false);
    say('');
  }
  function edit(a: Partial<Electrode>) {
    clear();
    set({ ...q, ...a });
  }
  function revise(a: Partial<Strand>) {
    clear();
    setS({ ...s, ...a });
  }
  function job(label: string, f: (id: number) => Promise<void>) {
    const id = ++serial.current;
    working(label);
    fail('');
    say('');
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      clear();
      say('Expired · calculate again');
    }, 900000);
    f(id)
      .catch((e) => {
        if (id === serial.current) fail(e);
      })
      .finally(() => {
        if (id === serial.current) working('');
      });
  }
  function run(compare = false, draft = q) {
    clear();
    index(0);
    job(field ? 'Solving finite volumes' : 'Calculating diameter', async (id) => {
      const a = await api<{ key: string }>('physics', { action: 'start' });
      if (serial.current !== id) {
        await api('physics', { action: 'cancel', key: a.key, payload: {} });
        return;
      }
      key.current = a.key;
      const out = await api<Applied>('physics', {
        action: 'calculate',
        key: a.key,
        payload: { studio, request: field ? draft : { ...s, accept: true }, compare },
      });
      if (serial.current === id) apply(out);
    });
  }
  useEffect(() => {
    if (field) run();
    window.addEventListener('pagehide', release);
    return () => {
      window.removeEventListener('pagehide', release);
      release();
    };
  }, []);
  function save(format: string) {
    job('Verifying download', async (id) => {
      const res = await request('physics', {
        action: 'export',
        key: key.current,
        payload: { format, profile: field ? { index: i, component: k } : {} },
      });
      if (serial.current === id) {
        const name = await browserDownload(
          res,
          field ? 'S2-' + q.geometry : 'S3-' + s.route,
          () => serial.current === id,
        );
        if (id === serial.current) say('Download sent · ' + name);
      }
    });
  }
  function copy() {
    job('Checking dry diameter', async (id) => {
      const d = await api<Dry>('physics', {
        action: 'transfer',
        key: key.current,
        payload: { consent, digest: result!.digest },
      });
      if (serial.current === id) transfer(d);
    });
  }
  function num(
    label: string,
    val: number,
    unit: string | React.ReactNode,
    fn: (v: number) => void,
  ) {
    return (
      <label className="mnum" key={label}>
        <span>{label}</span>
        <input
          type="number"
          aria-label={label}
          value={Number.isFinite(val) ? val : ''}
          step="any"
          onChange={(e) => fn(e.target.valueAsNumber)}
        />
        {typeof unit === 'string' ? <small>{unit}</small> : unit}
      </label>
    );
  }
  function choose(title: string, value: string, list: string[], fn: (x: string) => void) {
    return (
      <select aria-label={title} value={value} onChange={(e) => fn(e.target.value)}>
        {list.map((x) => (
          <option key={x}>{x}</option>
        ))}
      </select>
    );
  }
  function dimensions(unit: string) {
    const scale = (v: number) => convert(v, unit === 'cm' ? 0.1 : 10);
    edit({
      unit,
      outer: scale(q.outer),
      gap: scale(q.gap),
      ...(rod
        ? { radius: scale(q.radius!), length: scale(q.length!), height: scale(q.height!) }
        : {}),
    });
  }
  const pick = field ? (rod ? 1 : 0) : mass ? 0 : 1;
  const example = (j: number) => {
    clear();
    if (field) {
      set(cat.field[j]);
      component('phi');
      run(false, cat.field[j]);
    } else setS(cat.fiber[j]);
  };
  const change = (a: string, v: number, u = s.inputs[a].unit) =>
    revise({ inputs: { ...s.inputs, [a]: { unit: u, value: v } } });
  const unit = q.unit;
  const view = result?.result;
  return (
    <div className="morph physics">
      <div className="mbar mtools">
        <Reader id={field ? (rod ? 'S2.rod' : 'S2.plates') : 'S3.' + s.route} />
        <b>{field ? 'S2　/　Electrostatic Field' : 'S3　/　Fiber Formation'}</b>
        {field ? (
          <button className="primary" disabled={!!busy} onClick={() => run()}>
            Solve field
          </button>
        ) : (
          <Calculate
            id={'S3.' + s.route}
            scope={cat.assume[s.route]}
            disabled={!!busy}
            submit={() => run()}
          >
            Calculate diameter
          </Calculate>
        )}
        {field && (
          <button disabled={!!busy} onClick={() => run(true)}>
            Compare grids
          </button>
        )}
        <button
          disabled={!busy}
          onClick={() => {
            clear();
            say('Cancelled · calculation cleared');
          }}
        >
          Cancel
        </button>
        <span className="spacer" />
        <small>Temporary · synthetic</small>
        {['json', 'svg', 'zip'].map((v, j) => (
          <button
            title={exportHint(v.toUpperCase())}
            key={v}
            onClick={() => save(v)}
            disabled={!result || !!busy}
          >
            {['Manifest JSON', 'Profile SVG', 'Study ZIP'][j]}
          </button>
        ))}
      </div>
      {error && <Feedback message={error} clear={() => fail('')} />}
      {busy && (
        <div className="mbar" role="status">
          <progress />
          {busy}…
        </div>
      )}
      <div className="workspace mbody">
        <aside className="mleft" style={{ width: left }}>
          {tree}
          {head(field ? 'Reference enclosures' : 'Conditional routes')}
          {(field
            ? ['Parallel plates', 'Rounded electrode']
            : ['Mass continuity', 'Wet to dry']
          ).map((n, j) => (
            <button
              disabled={!!busy}
              key={n}
              className="mexample"
              aria-pressed={pick === j}
              onClick={() => example(j)}
            >
              <span aria-hidden="true" className="pcode">
                0{j + 1}
              </span>
              {n}
            </button>
          ))}
          {field ? (
            <>
              {head('Boundary conditions')}
              <p>r = 0　Symmetry</p>
              <p>z = 0　Collector · 0 V</p>
              <p>
                {rod ? 'Solid rod' : 'Top plate'}　{q.voltage} {q.vUnit}
              </p>
              <p>{rod ? 'Top + rim　0 V' : 'Rim　Zero radial flux'}</p>
              {head('G1 · applied assumptions')}
              <Transfer
                label="Copy voltage + gap"
                disabled={!cat.g1 || !!busy}
                description={
                  cat.g1
                    ? 'G1 ' +
                      cat.g1.digest.slice(0, 16) +
                      ' · ' +
                      cat.g1.voltage +
                      ' V · ' +
                      cat.g1.gap * 1000 +
                      ' mm. Only voltage and gap replace the corresponding inputs. Electrode shape stays independent.'
                    : 'Apply G1 first.'
                }
                apply={() =>
                  edit({
                    source: cat.g1!.digest,
                    voltage: convert(cat.g1!.voltage, q.vUnit === 'V' ? 1 : 0.001),
                    gap: convert(cat.g1!.gap, unit === 'mm' ? 1000 : 100),
                  })
                }
              />
              <p>
                <small>
                  {q.source
                    ? 'Source ' + q.source.slice(0, 12)
                    : cat.g1
                      ? 'Only the applied potential and spacing will be copied.'
                      : 'Apply a compatible G1 example first.'}
                </small>
              </p>
              {head('Model boundary')}
              <small>
                Homogeneous dielectric · no space charge. Axisymmetric finite enclosure. No
                discharge, jet, liquid or onset calculation.
              </small>
            </>
          ) : (
            <>
              <button className="mexample" disabled={!!busy} onClick={evolve}>
                <span aria-hidden="true" className="pcode">
                  03
                </span>
                Prescribed jet evolution
              </button>
              <button className="mexample" disabled={!!busy} onClick={charge}>
                <span aria-hidden className="pcode">
                  04
                </span>
                Steady charged jet
              </button>
              {head('Route boundary')}
              <p>
                {mass
                  ? 'Final feed volume only. Supply dry speed independently. Collector RPM and charged loading cannot replace these inputs.'
                  : 'Use a polymer volume fraction at the wet diameter state. Weight fraction and initial feed concentration are different quantities.'}
              </p>
              {head('Terminal wet jet')}
              <b>Absolute scaling deferred</b>
              <p>
                <small>
                  Fridrikh et al. (2003) · Eq. 3. Primary visual check of coefficient and radius
                  convention remains open. M05.ratio compares relative wet radii only.
                </small>
              </p>
              {head('Independent inputs')}
              <small>
                Field, humidity, viscosity, collector RPM and ambient conditions do not predict
                these diameters.
              </small>
            </>
          )}
        </aside>
        <Split side="left" value={left} max={315} resize={lw} />
        <main className="physmain">
          {field ? (
            view && 'stats' in view ? (
              <Field r={view} k={k} pick={component} i={i} index={index} />
            ) : (
              <div className="mblank">
                {busy || 'Review the boundary conditions, then solve the field.'}
              </div>
            )
          ) : (
            <StrandView s={s} result={view && 'sweep' in view ? view : undefined} />
          )}
        </main>
        <Split side="right" value={right} max={440} resize={rw} />
        <aside className="mright" style={{ width: right }}>
          <fieldset disabled={!!busy}>
            {field ? (
              <>
                {head('Physical domain')}
                <label className="mchoice">
                  Length units{choose('Field length units', unit, ['mm', 'cm'], dimensions)}
                </label>
                {num(
                  'Potential ΔV',
                  q.voltage,
                  choose('Potential units', q.vUnit, ['V', 'kV'], (vUnit) =>
                    edit({ vUnit, voltage: convert(q.voltage, vUnit === 'V' ? 1000 : 0.001) }),
                  ),
                  (voltage) => edit({ voltage, source: null }),
                )}
                {num('Gap', q.gap, unit, (gap) => edit({ gap, source: null }))}
                {num('Chamber R', q.outer, unit, (outer) => edit({ outer }))}
                {rod && (
                  <>
                    {num('Chamber H', q.height!, unit, (height) => edit({ height }))}
                    {num('Tip radius', q.radius!, unit, (radius) => edit({ radius }))}
                    {num('Rod length', q.length!, unit, (length) => edit({ length }))}
                    <small>
                      Solid rod, hemispherical lower end included in length. Require ≥4 cells per
                      radius and wall clearance, ≥8 across gap.
                    </small>
                  </>
                )}
                {head('Finite volumes')}
                {num('Radial cells', q.nr, 'r', (nr) => edit({ nr }))}
                {num('Axial cells', q.nz, 'z', (nz) => edit({ nz }))}
                <p>
                  <small>
                    16–160 per axis · comparison doubles both counts. A smaller virtual geometry can
                    resolve a finer tip.
                  </small>
                </p>
                {head('Solution controls')}
                <p>
                  Jacobi PCG · residual ≤ 10⁻¹²
                  <br />
                  2,400 iterations · 25 s deadline
                </p>
                <small>
                  Compare grids at the same axial probes. A small residual alone cannot establish
                  grid independence.
                </small>
              </>
            ) : (
              <>
                {head('Hypothetical inputs')}
                {Object.entries(s.inputs).map(([a, v]) =>
                  num(
                    names[a],
                    v.value,
                    choose(names[a] + ' unit', v.unit, Object.keys(cat.units[a]), (unit) =>
                      change(a, convert(v.value, cat.units[a][v.unit] / cat.units[a][unit]), unit),
                    ),
                    (n) => change(a, n),
                  ),
                )}
                <p>
                  <small>
                    {mass
                      ? 'Solids per final feed volume. Specify actual volumetric rate.'
                      : 'The same-state polymer fraction must be above 0 and at most 1.'}
                  </small>
                </p>
                {head('Sensitivity study')}
                <label className="mchoice">
                  Vary
                  <select
                    aria-label="Sweep parameter"
                    value={s.axis}
                    onChange={(e) => revise({ axis: e.target.value })}
                  >
                    {Object.keys(s.inputs).map((a) => (
                      <option key={a} value={a}>
                        {names[a]}
                      </option>
                    ))}
                  </select>
                </label>
                <small>61 points · 0.5–1.5× within limits. All other inputs fixed.</small>
                {head('Physical assumptions')}

                <p>{cat.assume[s.route]}</p>
                {head('S1 · design assumption')}
                {result && view && 'dryUM' in view && (
                  <p>
                    {view.dryUM} µm · {result.digest.slice(0, 12)}
                    <br />
                    Only the conditional dry diameter transfers.
                  </p>
                )}
                <label className="pconfirm">
                  <input
                    type="checkbox"
                    disabled={!view}
                    checked={consent}
                    onChange={(e) => agree(e.target.checked)}
                  />{' '}
                  Use this dry diameter as a hypothetical mark
                </label>
                <button disabled={!consent || !view} onClick={copy}>
                  Transfer to Morphology
                </button>
                <p>
                  <small>
                    Opens a new draft. Choose resolution, length, orientation and porosity
                    separately.
                  </small>
                </p>
              </>
            )}
          </fieldset>
        </aside>
      </div>
      <footer>
        <span>{field ? 'S2 · Axisymmetric FV 1.0' : 'S3 · Strand balances 1.0'}</span>
        <span>
          {note ||
            busy ||
            (result
              ? 'Applied · ' + result.ms + ' ms · ' + result.digest.slice(0, 12)
              : 'Draft · no applied result')}
        </span>
        <span>Uncalibrated · no process coupling</span>
      </footer>
    </div>
  );
}
function Chart({
  x,
  y,
  xlabel,
  ylabel,
  point,
  reference = 0,
}: {
  x: number[];
  y: (number | null)[];
  xlabel: string;
  ylabel: string;
  point?: number[];
  reference?: number;
}) {
  const vals = y.filter((v): v is number => v !== null);
  if (!vals.length) return <p>Profile unavailable at this radius.</p>;
  let min = Math.min(...vals),
    max = Math.max(...vals);
  const pad =
    max - min < 1e-8 * Math.max(reference, 1, Math.abs(max))
      ? Math.max(reference * 0.01, 1e-8, Math.abs(max) * 0.1)
      : (max - min) * 0.08;
  min -= pad;
  max += pad;
  const px = (v: number) => 89 + (396 * (v - x[0])) / (x[x.length - 1] - x[0]),
    py = (v: number) => 222 - (178 * (v - min)) / (max - min);
  return (
    <svg viewBox="0 0 504 271" className="ptrace" role="img" aria-label={ylabel + ' profile'}>
      <text x="89" y="24" fill="#abeb95">
        {ylabel}
      </text>
      {[0, 1, 2, 3, 4].map((n) => (
        <g key={n}>
          <path
            d={'M89 ' + (44 + n * 44.5) + 'h396M' + (89 + n * 99) + ' 44V222'}
            stroke="#304453"
            fill="none"
          />
          <text x="80" y={48 + n * 44.5} textAnchor="end">
            {show(max - ((max - min) * n) / 4)}
          </text>
          {n % 2 === 0 && (
            <text
              x={89 + n * 99}
              y="241"
              textAnchor={n === 4 ? 'end' : n === 0 ? 'start' : 'middle'}
            >
              {show(x[0] + ((x[x.length - 1] - x[0]) * n) / 4)}
            </text>
          )}
        </g>
      ))}
      <path
        d={y
          .map((v, j) =>
            v === null ? '' : (j && y[j - 1] !== null ? 'L' : 'M') + px(x[j]) + ' ' + py(v),
          )
          .join(' ')}
        fill="none"
        stroke="#90e783"
        strokeWidth="2.5"
      />
      {point && (
        <>
          <line
            x1={px(point[0])}
            x2={px(point[0])}
            y1={44}
            y2={222}
            strokeDasharray="4 4"
            stroke="#ffd284"
          />
          <circle cx={px(point[0])} cy={py(point[1])} r="5" fill="#ffd284" />
        </>
      )}
      <text x="287" y="262" textAnchor="middle">
        {xlabel}
      </text>
    </svg>
  );
}
const palette = [
  [16, 31, 72],
  [36, 80, 159],
  [26, 159, 187],
  [102, 211, 164],
  [246, 221, 104],
  [250, 122, 64],
];
function Heat({
  r,
  k,
  i,
  index,
}: {
  r: Solution;
  k: Component;
  i: number;
  index: (v: number) => void;
}) {
  const ref = useRef<HTMLCanvasElement>(null),
    [hover, read] = useState<number[]>();
  const vals = r[k].flat().filter((v): v is number => v !== null);
  let low = Math.min(...vals),
    high = Math.max(...vals);
  // Suppress roundoff-only variations of an effectively uniform field in the color scale.
  const span = high - low;
  if (span < 1e-8 * Math.max(1, r.nominal) && k !== 'phi') {
    high = Math.max(r.nominal, Math.abs(low), Math.abs(high), 1);
    low = k === 'magnitude' ? 0 : -high;
  }
  if (high === low) {
    low = -1;
    high = 1;
  }
  const { nr, nz } = r.stats;
  useEffect(() => {
    const g = ref.current!.getContext('2d')!;
    r[k].forEach((row, z) =>
      row.forEach((v, j) => {
        const u = Math.min(5, Math.max(0, (5 * ((v ?? low) - low)) / (high - low || 1))),
          a = Math.min(4, Math.floor(u));
        g.fillStyle = r.mask[z][j]
          ? '#dadfe4'
          : v === null
            ? '#514f59'
            : 'rgb(' +
              palette[a]
                .map((v, b) => Math.round(v + (palette[a + 1][b] - v) * (u - a)))
                .join(',') +
              ')';
        g.fillRect(j, nz - z - 1, 1, 1);
      }),
    );
  }, [r, k, high, low, nr, nz]);
  const pos = (e: React.MouseEvent) => {
    const b = ref.current!.getBoundingClientRect();
    return [
      Math.min(nr - 1, Math.max(0, Math.floor((nr * (e.clientX - b.left)) / b.width))),
      Math.min(nz - 1, Math.max(0, Math.floor((nz * (b.bottom - e.clientY)) / b.height))),
    ];
  };
  const { R, H, voltage } = r.domain;
  const rod = r.request.geometry === 'needle';
  const unit = k === 'phi' ? 'V' : 'V/m';
  const x = hover?.[0] ?? i,
    y = hover?.[1] ?? 0,
    v = r[k][y][x];
  return (
    <div className="heat">
      <div>{rod ? 'Grounded lid · 0 V' : 'Plate · ' + show(voltage) + ' V'}</div>
      <div
        className="fieldframe"
        style={{ aspectRatio: String(R / H), width: 'min(100%, ' + (R / H) * 355 + 'px)' }}
      >
        <span className="zlabel">z ↑　0–{show(H * 1000)} mm · axis</span>
        <canvas
          aria-label="Solved r z field"
          ref={ref}
          width={nr}
          height={nz}
          onClick={(e) => index(pos(e)[0])}
          onMouseMove={(e) => read(pos(e))}
          onMouseLeave={() => read(undefined)}
        />
        <i style={{ left: ((i + 0.5) / nr) * 100 + '%' }} />
        <span className="rim">{rod ? 'Grounded rim · 0 V' : 'Insulated rim'}</span>
      </div>
      <div>Collector · 0 V　 r → 0–{show(R * 1000)} mm</div>
      <div className="pcolor">
        <span>{show(low)}</span>
        <div />
        <span>
          {show(high)} {unit}
        </span>
      </div>
      <div>
        {hover
          ? 'r ' +
            show(r.r[x] * 1000) +
            ' · z ' +
            show(r.z[y] * 1000) +
            ' mm · ' +
            (v === null ? 'Masked' : show(v) + ' ' + unit)
          : 'Click map to move radial probe'}
      </div>
    </div>
  );
}
function Field({
  r,
  k,
  pick,
  i,
  index,
}: {
  r: Solution;
  k: Component;
  pick: (k: Component) => void;
  i: number;
  index: (i: number) => void;
}) {
  const stats = r.stats,
    rod = r.request.geometry === 'needle';
  return (
    <>
      <div className="mbar">
        <b>r–z section</b>
        {(Object.keys(quantities) as Component[]).map((n) => (
          <button key={n} aria-pressed={k === n} onClick={() => pick(n)}>
            {quantities[n]}
          </button>
        ))}
        <span className="spacer" />
        <small>+z toward emitter</small>
      </div>
      <div className="pfgrid">
        <Heat key={k} r={r} k={k} i={i} index={index} />
        <div className="pprofile">
          <div className="mbar">
            <b>Axial profile</b>
            <span className="spacer" />r = {show(1000 * r.r[i])} mm
          </div>
          <Chart
            reference={k === 'phi' ? 0 : r.nominal}
            x={r.z.map((v) => v * 1000)}
            y={r[k].map((row) => row[i])}
            xlabel="z (mm)"
            ylabel={quantities[k] + (k === 'phi' ? ' (V)' : ' (V/m)')}
          />
          <div className="radial">
            <label>
              Radial cell　{i + 1} / {stats.nr}
              <input
                type="range"
                aria-label="Radial cell"
                min="0"
                max={stats.nr - 1}
                value={i}
                onChange={(e) => index(e.target.valueAsNumber)}
              />
            </label>
            <p>
              <b>M05.field　{show(r.nominal / 1000)} kV/m</b> · nominal |ΔV| / gap
            </p>
            <p>
              {rod
                ? 'Silver marks the fixed rod. Gray masks fields in face-adjacent cells.'
                : 'Linear potential · check signed axial component against −ΔV / gap.'}
            </p>
            {rod && (
              <p>
                Resolved gap {show(stats.resolvedGap * 1000)} mm · radius{' '}
                {show(stats.resolvedRadius * 1000)} mm · top {show(stats.resolvedEnd * 1000)} mm
              </p>
            )}
          </div>
        </div>
      </div>
      <div className="strip">
        Convergence　/　Ez at r = 0 · kV/m　 <small>Interpolated at ¼, ½ and ¾ of gap</small>
      </div>
      <div className="pwrap">
        <table>
          <thead>
            <tr>
              {[
                'Grid r × z',
                'Iterations',
                'Residual',
                'Flux error',
                '¼ gap',
                '½ gap',
                '¾ gap',
              ].map((a) => (
                <th key={a}>{a}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[stats, r.refinement].map(
              (a) =>
                a && (
                  <tr key={a.nr}>
                    <td>
                      {a.nr} × {a.nz}
                    </td>
                    <td>{a.iterations}</td>
                    <td>{a.residual.toExponential(2)}</td>
                    <td>{a.flux.toExponential(2)}</td>
                    {[0.25, 0.5, 0.75].map((b) => (
                      <td key={b}>{show(a.probe[b] / 1000)}</td>
                    ))}
                  </tr>
                ),
            )}
          </tbody>
        </table>
      </div>
      <div className="pnotice">
        <b>Converged</b> · {stats.nr * stats.nz} cells · Δr {show(stats.dr * 1000)} mm · Δz{' '}
        {show(stats.dz * 1000)} mm · {stats.fixed} conductor cells.{' '}
        {r.refinement
          ? 'Map and profile use the first grid. '
          : 'Compare grids to inspect resolution sensitivity. '}
        {r.limits}
      </div>
    </>
  );
}
function StrandView({ s, result: r }: { s: Strand; result?: Study }) {
  const mass = s.route === 'mass',
    k = s.axis,
    u = s.inputs[k].unit;
  return (
    <>
      <div className="strip">
        {mass ? 'Steady dry strand · mass conservation' : 'Wet to dry · conserved polymer volume'}
        　/　schematic · unscaled
      </div>
      <div className="strand">
        <svg viewBox="0 0 720 183" aria-label="Conditional strand cross sections" role="img">
          <g fill="none" stroke="currentColor" strokeWidth="1.7">
            <path d="M80 55H229Q275 55 318 75T455 84H574M80 131H229Q275 131 318 111T455 102H574" />
            <ellipse cx="80" cy="93" rx="13" ry="38" />
            <ellipse cx="574" cy="93" rx="4" ry="9" />
            <path d="M40 93H600" strokeDasharray="12 4 2 4" />
            <path d="M455 63H540l-10 -5m10 5l-10 5" />
            <circle cx="642" cy="93" r="27" fill="currentColor" fillOpacity=".12" />
            <path d="M615 93H669M615 89v8m54-8v8" />
            {mass ? (
              <path d="M119 78H192l-9 -5m9 5l-9 5" />
            ) : (
              <path d="M301 56V24l-5 9m5-9l5 9M301 129v32l-5-9m5 9l5-9" />
            )}
          </g>
          <text x="80" y="38">
            {mass ? 'Final feed · Q, c' : 'Wet state · D, f'}
          </text>
          <text x="454" y="46">
            {mass ? 'Dry speed u' : 'Fixed length'}
          </text>
          <text x="622" y="55">
            d dry
          </text>
          <text x="360" y="153">
            {r ? fmt(r.dryNM) + ' nm · equivalent diameter' : 'Conditional dense strand'}
          </text>
        </svg>
      </div>
      <div className="pvalue">
        <div>{mass ? 'd = √[4Qc / (πρu)]' : 'd = D √f'}</div>
        <div>
          <small>Equivalent dry diameter</small>
          <br />
          <strong>{r ? fmt(r.dryNM) + ' nm' : '—'}</strong>
        </div>
        <div>
          {r ? fmt(r.dryUM) + ' µm' : 'Confirm assumptions'}
          <br />
          <small>
            {r?.fluxKgS ? 'Dry flux ' + fmt(r.fluxKgS) + ' kg/s' : 'Synthetic scenario'}
          </small>
        </div>
      </div>
      <div className="strip">One-variable study　/　{names[k]}</div>
      {r ? (
        <>
          <div className="study">
            <Chart
              x={r.sweep.map((a) => a[0])}
              y={r.sweep.map((a) => a[1])}
              point={[s.inputs[k].value, r.dryNM]}
              xlabel={names[k] + ' (' + u + ')'}
              ylabel="Dry diameter (nm)"
            />
            <div className="radial">
              <b>Local log sensitivities</b>
              {Object.entries(r.elasticities).map(([a, b]) => (
                <p key={a}>
                  {names[a]}{' '}
                  <b style={{ float: 'right' }}>
                    {b > 0 ? '+' : ''}
                    {b}
                  </b>
                </p>
              ))}
              <hr />
              Relative diameter response per small relative input change. Marker shows the applied
              value.
            </div>
          </div>
          <div className="pnotice">
            {r.assumptions} {r.limits}
          </div>
        </>
      ) : (
        <div className="pnotice">
          Choose the route and inputs, review the physical assumptions and select Calculate
          diameter. The example values are hypothetical. Changing a parameter clears the prior
          study.
        </div>
      )}
    </>
  );
}
