import { exportHint } from './engineering';
import { Reader } from './Methods';
import { Calculate, Feedback } from './Controls';
import { Janus } from './Janus';
import { Hydraulic } from './Hydraulic';
import { useEffect, useState, useRef, useMemo } from 'react';
import { api, request } from './domain';
import { Split } from './Instrument';
import { browserDownload } from './Downloads';
import './transport.css';

type Mode = 'jet' | 'channel' | 'diffusion' | 'hydraulic';
type Segment = { lengthUM: number; angleDeg: number };
type Draft = {
  accept: boolean;
  axis: string;
  reverse: boolean;
  compare: boolean;
  segments: Segment[];
  [name: string]: unknown;
};
type Catalog = Record<Mode, { preset: Draft; assumptions: string; limitations: string }>;
export type Frozen = {
  hydraulic?: boolean;
  key: string;
  info: {
    maskSHA256: string;
    manifestSHA256: string;
    shapeZYX: number[];
    pitchUM: number;
    seed: number;
  };
};
type Props = {
  tree: React.ReactNode;
  jet: boolean;
  change: (n: number) => void;
  source?: Frozen;
  back: () => void;
  transfer: (d: { id: string; request: object; diameter: number }) => void;
};
type Point = Record<string, number>;
type Route = { windowState: string; blockedId: number | null; arrivalUS: number | null };
type Grid = {
  shapeZYX: number[];
  pitchUM: number;
  porosity: number;
  spanningPerTotal: number;
  state: string;
  factor: number;
  effectiveM2S: number;
  tau: number | null;
  trueResidual: number | null;
  relativeMismatch: number | null;
  minFaceMolS: number;
  maxFaceMolS: number;
  iterations: number;
  components: Record<string, number>;
  faces: Point[];
  labelsU8: string;
  concentrationF64LE: string;
};
type Result = {
  states: Point[];
  feedM3S: number;
  segments: Point[];
  lengthM: number;
  forward: Route;
  reverse: Route;
  thresholdPa: number;
  hypotheticalConductance: number;
  base: Grid;
  refined?: Grid;
  request: { high: number; low: number; axis: string; reverse: boolean };
};
type Applied = { result: Result; ms: number; digest: string };
const modes = {
  jet: 'Prescribed jet evolution',
  channel: 'Ideal layered capillary',
  diffusion: 'Saturated pore diffusion',
  hydraulic: 'Saturated hydraulic flow',
};
const params: Record<Mode, string[][]> = {
  hydraulic: [],
  jet: [
    ['diameterUM', 'Initial wet d₀', 'µm'],
    ['fraction', 'Polymer f₀', 'vol / vol'],
    ['speedMS', 'Inlet speed', 'm/s'],
    ['strainPerS', 'Assumed strain a', 's⁻¹'],
    ['lossPerS', 'Assumed loss k', 's⁻¹'],
    ['durationMS', 'Duration', 'ms'],
    ['samples', 'Samples', 'states'],
  ],
  channel: [
    ['radiusUM', 'Bore radius', 'µm'],
    ['viscosityMPas', 'Viscosity', 'mPa·s'],
    ['tensionMNm', 'Tension', 'mN/m'],
    ['pressureKPa', 'Δp liquid − gas', 'kPa'],
    ['windowUS', 'Window · 0 auto', 'µs'],
  ],
  diffusion: [
    ['d0', 'Intrinsic D₀', 'm²/s'],
    ['high', 'High', 'mol/m³'],
    ['low', 'Low', 'mol/m³'],
  ],
};
const f = (v: number | null, p = 6) =>
  v == null
    ? '—'
    : Math.abs(v) >= 1e7 || (v !== 0 && Math.abs(v) < 1e-4)
      ? v.toExponential(p - 1)
      : Number(v.toPrecision(p)).toString();
const head = (s: string) => <div className="mhead">{s}</div>;
const cells = (list: [string, string][]) => (
  <div className="trvalues">
    {list.map(([name, val]) => (
      <div key={name}>
        <small>{name}</small>
        <b>{val}</b>
      </div>
    ))}
  </div>
);
const cancel = (key: string) => {
  if (key) api('transport', { key, action: 'cancel', payload: {} }).catch(() => {});
};
export function Transport({ change: routeChange, tree, jet, source, back, transfer }: Props) {
  const [mode, choose] = useState<Mode>(
      jet ? 'jet' : source?.hydraulic ? 'hydraulic' : source ? 'diffusion' : 'channel',
    ),
    [janus, showJanus] = useState(false),
    [cat, load] = useState<Catalog>(),
    [draft, set] = useState<Draft>(),
    [snapshot, keep] = useState(source?.info),
    [value, apply] = useState<Applied>(),
    [index, seek] = useState(0),
    [playing, play] = useState(false),
    [mask, include] = useState(false),
    [link, consent] = useState(false),
    [busy, work] = useState(''),
    [err, fail] = useState<Error | string>(''),
    [msg, say] = useState(''),
    [left, lw] = useState(210),
    [right, rw] = useState(307);
  const key = useRef(source?.key || ''),
    serial = useRef(0),
    timer = useRef<number>(0);
  const diff = mode === 'diffusion',
    r = value?.result,
    n = r?.states?.length || 0;
  function invalidate() {
    apply(undefined);
    consent(false);
    include(false);
    play(false);
    seek(0);
    say('');
    fail('');
  }
  function release() {
    serial.current++;
    clearTimeout(timer.current);
    cancel(key.current);
    key.current = '';
  }
  function clear() {
    release();
    invalidate();
    keep(undefined);
    work('');
  }
  function expiry() {
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      clear();
      say('Expired · reapply or select S1 again');
    }, 900000);
  }
  useEffect(() => {
    let mounted = true;
    if (key.current && !source?.hydraulic) expiry();
    api<Catalog>('transport', { action: 'catalog' })
      .then((c) => {
        if (mounted) {
          load(c);
          set(c[mode].preset);
        }
      })
      .catch((e) => fail(e));
    return () => {
      mounted = false;
      release();
    };
  }, []);
  useEffect(() => {
    if (!playing) return;
    if (index >= n - 1) {
      play(false);
      return;
    }
    const id = setTimeout(() => seek(index + 1), 40);
    return () => clearTimeout(id);
  }, [playing, index, n]);
  function change(i: number) {
    play(false);
    consent(false);
    seek(i);
  }
  function edit(p: Partial<Draft>) {
    invalidate();
    set({ ...draft!, ...p });
  }
  function switchTo(k: Mode) {
    if (k !== mode) {
      clear();
      choose(k);
      set(cat![k].preset);
    }
  }
  async function execute(op: string) {
    if (!draft || busy) return;
    const id = ++serial.current;
    work(op);
    fail('');
    say('');
    play(false);
    expiry();
    try {
      if (op === 'calculate') {
        invalidate();
        if (!diff) {
          cancel(key.current);
          key.current = '';
          const start = await api<{ key: string }>('transport', { action: 'start' });
          if (id !== serial.current) {
            cancel(start.key);
            return;
          }
          key.current = start.key;
        }
        const out = await api<Applied>('transport', {
          action: op,
          key: key.current,
          payload: {
            studio: mode,
            request: diff
              ? { ...draft, accept: true, source: snapshot?.manifestSHA256 }
              : { ...draft, accept: true },
          },
        });
        if (serial.current === id) {
          apply(out);
          seek((out.result.states?.length || 1) - 1);
        }
      } else if (op === 'transfer') {
        const mark = await api<Parameters<Props['transfer']>[0]>('transport', {
          action: op,
          key: key.current,
          payload: { consent: link, index, digest: value!.digest },
        });
        if (serial.current === id) transfer(mark);
      } else {
        const response = await request('transport', {
          action: 'export',
          key: key.current,
          payload: { format: op, digest: value!.digest, mask: op === 'zip' && mask },
        });
        if (serial.current === id) {
          const name = await browserDownload(
            response,
            (jet ? 'S3-' : 'S4-') + mode,
            () => serial.current === id,
          );
          if (serial.current === id) say('Download sent · ' + name);
        }
      }
    } catch (e) {
      if (serial.current === id) fail(e as Error);
    } finally {
      if (serial.current === id) work('');
    }
  }
  if (!draft || !cat)
    return (
      <main>
        {tree}
        {err instanceof Error ? err.message : err || 'Loading study…'}
      </main>
    );
  function openJanus() {
    clear();
    showJanus(true);
  }
  if (janus)
    return (
      <Janus
        tree={tree}
        back={(k) => {
          showJanus(false);
          switchTo(k);
        }}
      />
    );
  if (mode === 'hydraulic')
    return (
      <Hydraulic
        tree={tree}
        source={snapshot ? source : undefined}
        back={back}
        openJanus={openJanus}
        options={cat.hydraulic}
        switchTo={switchTo}
      />
    );
  const info = cat[mode];
  const solve = (
    <Calculate
      id={jet ? 'S3.jet' : 'S4.' + mode}
      scope={[
        info.assumptions,
        snapshot?.manifestSHA256,
        draft.axis,
        draft.segments?.length,
        draft.compare,
        draft.reverse,
      ]}
      disabled={!!busy || (diff && !snapshot)}
      submit={() => execute('calculate')}
    >
      {jet ? 'Calculate evolution' : diff ? 'Solve diffusion' : 'Calculate fronts'}
    </Calculate>
  );
  const input = (name: string, v: number, fn: (a: number) => void) => (
    <input
      aria-label={name}
      type="number"
      step="any"
      value={Number.isFinite(v) ? v : ''}
      onChange={(e) => fn(e.target.valueAsNumber)}
    />
  );
  return (
    <div className="morph physics transport">
      <div className="mbar mtools">
        <Reader id={jet ? 'S3.jet' : 'S4.' + mode} />
        <b>
          {jet ? 'S3' : 'S4'}　/　{modes[mode]}
        </b>
        {solve}
        <button
          disabled={!busy && !key.current}
          onClick={() => {
            clear();
            say('Cancelled · temporary data cleared');
          }}
        >
          Cancel
        </button>
        <span className="spacer" />
        {diff && (
          <label>
            <input
              type="checkbox"
              disabled={!r || !!busy}
              checked={mask}
              onChange={(e) => include(e.target.checked)}
            />{' '}
            Include mask in ZIP
          </label>
        )}
        {['json', 'csv', 'svg', 'zip'].map((ext, j) => (
          <button
            title={exportHint(ext.toUpperCase())}
            key={ext}
            disabled={!r || !!busy}
            onClick={() => execute(ext)}
          >
            {['Manifest JSON', 'Profile CSV', 'Profile SVG', 'Study ZIP'][j]}
          </button>
        ))}
      </div>
      {err && <Feedback message={err} clear={() => fail('')} />}
      <div className="workspace mbody">
        <aside className="mleft" style={{ width: left }}>
          {tree}
          {head(jet ? 'Conditional routes' : 'Transport model')}
          {jet ? (
            <>
              {['Mass continuity', 'Wet to dry', modes.jet, 'Steady charged jet'].map((name, j) => (
                <button
                  key={name}
                  className="mexample"
                  aria-pressed={j === 2}
                  onClick={() => routeChange(j)}
                >
                  <span aria-hidden className="pcode">
                    0{j + 1}
                  </span>
                  {name}
                </button>
              ))}
            </>
          ) : (
            (['channel', 'diffusion', 'hydraulic'] as Mode[]).map((k, i) => (
              <button
                key={k}
                className="mexample"
                aria-pressed={mode === k}
                onClick={() => switchTo(k)}
              >
                <span aria-hidden="true" className="pcode">
                  0{i + 1}
                </span>
                {modes[k]}
              </button>
            ))
          )}
          {!jet && (
            <button className="mexample" onClick={openJanus}>
              <span className="pcode" aria-hidden>
                04
              </span>
              Finite droplet / Janus paths
            </button>
          )}
          {head('Model assumptions')}
          <p>{info.assumptions}</p>
          {head('Interpretation')}
          <p>{info.limitations}</p>
          {head('Method · 1.0')}
          <p className="conditional">
            {jet
              ? 'Prescribed parcel balance · exact exponential law'
              : diff
                ? 'Six-face finite volume · Jacobi PCG'
                : 'Young–Laplace entry · Poiseuille resistance'}
          </p>
          <small>
            Project model · synthetic only
            <br />
            Temporary · 15 min inactivity
          </small>
        </aside>
        <Split side="left" value={left} max={315} resize={lw} />
        <main className="physmain">
          <div className="mbar">
            <b>
              {jet
                ? 'Material parcel'
                : diff
                  ? 'S1 lattice · steady state'
                  : 'Opposing inlet comparison'}
            </b>
            <span className="spacer" />
            {value ? (
              <code title={value.digest}>
                SHA-256 {value.digest.slice(0, 12)} · {value.ms} ms
              </code>
            ) : (
              'Unapplied'
            )}
          </div>
          {busy && (
            <div className="mbar" role="status">
              <progress /> {busy}…
            </div>
          )}
          {!r ? (
            <div className="trdraft">
              <div>
                <b>{modes[mode]}</b>
                <p>
                  {jet
                    ? 'd = d₀ √(v / s)　　　 dₑq = d₀ √(f₀ / s)'
                    : diff
                      ? '∇ · (D₀ ∇C) = 0'
                      : 'pᶜ = −2γ cos θ / r　　　 B = Δp − pᶜ'}
                </p>
                {diff && !snapshot ? (
                  <>
                    <p>
                      Generate a volume in S1, then choose Analyze diffusion. Only the full voxel
                      mask is used.
                    </p>
                    <button onClick={back}>Select in S1</button>
                  </>
                ) : (
                  <p>
                    {busy
                      ? 'Computing…'
                      : 'Review the inputs and confirm the assumptions to calculate.'}
                  </p>
                )}
              </div>
            </div>
          ) : diff ? (
            <Diffusion result={r} />
          ) : (
            <>
              <div className="mbar trscrub">
                <button
                  disabled={n < 2 || !!busy}
                  onClick={() => {
                    if (index === n - 1) seek(0);
                    consent(false);
                    play(!playing);
                  }}
                >
                  {playing ? 'Pause' : 'Play'}
                </button>
                <input
                  type="range"
                  disabled={!!busy}
                  aria-label="Computed state"
                  min={0}
                  max={n - 1}
                  value={index}
                  onChange={(e) => change(+e.target.value)}
                />
                <code>
                  {index + 1} / {n}　{f(r.states[index][jet ? 'timeMS' : 'timeUS'])}{' '}
                  {jet ? 'ms' : 'µs'}
                </code>
              </div>
              {jet ? (
                <Jet r={r} index={index} change={change} />
              ) : (
                <Channel r={r} index={index} change={change} />
              )}
            </>
          )}
        </main>
        <Split side="right" value={right} max={440} resize={rw} />
        <aside className="mright" style={{ width: right }}>
          <fieldset disabled={!!busy}>
            {diff && (
              <>
                {head('Frozen geometry · S1')}
                {snapshot ? (
                  <>
                    <p>
                      ZYX　{snapshot.shapeZYX.join(' × ')}
                      <br />h = {snapshot.pitchUM} µm　·　Seed {snapshot.seed}
                    </p>
                    <details>
                      <summary>Mask · {snapshot.maskSHA256.slice(0, 12)}</summary>
                      <code>
                        solid.bits　{snapshot.maskSHA256}
                        <br />
                        Manifest　{snapshot.manifestSHA256}
                      </code>
                    </details>
                  </>
                ) : (
                  <p>No source selected.</p>
                )}
                <button onClick={back}>{snapshot ? 'Replace in S1' : 'Open Morphology'}</button>
              </>
            )}
            {head(
              jet
                ? 'Initial state & prescribed rates'
                : diff
                  ? 'Reservoirs & tracer'
                  : 'Fluid & pressure',
            )}
            {params[mode].map(([k, label, unit]) => (
              <label key={k} className="mnum">
                <span>{label}</span>
                {input(label, draft[k] as number, (v) => edit({ [k]: v }))}
                <small>{unit}</small>
              </label>
            ))}
            {mode === 'channel' && (
              <>
                {head('Segments · forward order')}
                <small>Internal advancing angle through liquid</small>
                <div className="trseg">
                  <b>#</b>
                  <span>Length µm</span>
                  <span>θ degrees</span>
                </div>
                {draft.segments.map((s, i) => (
                  <div key={i} className="trseg">
                    <b>{i + 1}</b>
                    {(['lengthUM', 'angleDeg'] as const).map((k) => (
                      <span key={k}>
                        {input((k === 'lengthUM' ? 'Length ' : 'Angle ') + (i + 1), s[k], (v) =>
                          edit({
                            segments: draft.segments.map((a, j) =>
                              i === j ? { ...a, [k]: v } : a,
                            ),
                          }),
                        )}
                      </span>
                    ))}
                    <button
                      aria-label={'Remove ' + (i + 1)}
                      disabled={draft.segments.length === 1}
                      onClick={() => edit({ segments: draft.segments.filter((_, j) => i !== j) })}
                    >
                      −
                    </button>
                  </div>
                ))}
                <button
                  disabled={draft.segments.length >= 8}
                  onClick={() =>
                    edit({ segments: [...draft.segments, { lengthUM: NaN, angleDeg: NaN }] })
                  }
                >
                  + Segment
                </button>
              </>
            )}
            {diff && (
              <>
                <label className="mchoice">
                  Drive axis
                  <select
                    aria-label="Drive axis"
                    value={draft.axis}
                    onChange={(e) => edit({ axis: e.target.value })}
                  >
                    {['X', 'Y', 'Z'].map((a) => (
                      <option key={a}>{a}</option>
                    ))}
                  </select>
                </label>
                <label className="pconfirm">
                  <input
                    type="checkbox"
                    checked={draft.reverse}
                    onChange={(e) => edit({ reverse: e.target.checked })}
                  />{' '}
                  High at maximum face
                </label>
                <p>
                  {draft.axis} min → max　{draft.reverse ? 'Low → High' : 'High → Low'}
                  <br />
                  Other faces and solids sealed
                </p>
                <label>
                  <input
                    type="checkbox"
                    checked={draft.compare}
                    onChange={(e) => edit({ compare: e.target.checked })}
                  />{' '}
                  Compare h / 2 · identical marks
                </label>
                <p>
                  <small>
                    ≤128 per axis · ≤262,144 cells per grid
                    <br />
                    2,400 iterations · 25 s per job
                  </small>
                </p>
              </>
            )}
            {head('Apply study')}

            <button onClick={() => edit(info.preset)}>Restore example</button>
            {jet && r && (
              <>
                {head('Selected state → S1')}
                <small>Source {value?.digest.slice(0, 14)} · dry equivalent only</small>
                <p>
                  At {f(r.states[index].timeMS)} ms · {f(r.states[index].dryEqNM)} nm
                </p>
                <label className="pconfirm">
                  <input
                    type="checkbox"
                    disabled={playing}
                    checked={link}
                    onChange={(e) => consent(e.target.checked)}
                  />{' '}
                  Use equivalent diameter as a hypothetical mark
                </label>
                <button disabled={!link || playing} onClick={() => execute('transfer')}>
                  Transfer to Morphology
                </button>
              </>
            )}
          </fieldset>
        </aside>
      </div>
      <div className="mbar" role="status">
        {msg || (value ? 'Applied · export before leaving this study' : 'Draft · synthetic inputs')}
        <span className="spacer" />
        Local session
      </div>
    </div>
  );
}
// Presentation only. Axes, traces and schematics sample the returned states.
type View = { r: Result; index: number; change: (i: number) => void };
const ink = ['#44e2dc', '#ffbd65'];
export function Trace({
  rows,
  x,
  series,
  label,
  index,
  change,
}: {
  rows: Point[];
  x: string;
  series: string[][];
  label: string;
  index?: number;
  change?: (i: number) => void;
}) {
  const last = rows[rows.length - 1][x];
  const range = series.flatMap(([k]) => rows.map((v) => v[k]));
  const lo = Math.min(0, ...range),
    hi = range.every((v) => v === 0) ? 1 : Math.max(0, ...range);
  const px = (v: Point) => 86 + (570 * v[x]) / (last || 1),
    py = (v: number) => 178 - (132 * (v - lo)) / (hi - lo || 1);
  return (
    <svg
      className="trplot"
      aria-label={label}
      viewBox="0 0 700 224"
      onClick={(e) => {
        if (!change) return;
        const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(
          e.currentTarget.getScreenCTM()!.inverse(),
        );
        change(
          rows.reduce(
            (best, r, j) => (Math.abs(px(r) - p.x) < Math.abs(px(rows[best]) - p.x) ? j : best),
            0,
          ),
        );
      }}
      style={{ cursor: change ? 'crosshair' : 'default' }}
    >
      {series.map(([k, name], j) => (
        <text x={86 + j * 235} key={k} y="24" fill={ink[j]}>
          ━ {name}
        </text>
      ))}
      {[0, 0.25, 0.5, 0.75, 1].map((t) => (
        <g key={t}>
          <path
            stroke="#314353"
            d={'M86 ' + (178 - 132 * t) + 'h570 M' + (86 + 570 * t) + ' 46v132'}
          />
          <text x="78" textAnchor="end" y={182 - 132 * t}>
            {f(lo + (hi - lo) * t, 4)}
          </text>
          {(!t || last !== 0) && (
            <text x={86 + 570 * t} y="197" textAnchor="middle">
              {f(last * t, 4)}
            </text>
          )}
        </g>
      ))}
      <text x="371" y="216" textAnchor="middle">
        {label}
      </text>
      {index != null && (
        <path stroke="#dbe6ed" strokeDasharray="4 3" d={'M' + px(rows[index]) + ' 40v142'} />
      )}
      {series.map(([k], j) => (
        <g key={k}>
          <polyline
            fill="none"
            stroke={ink[j]}
            strokeWidth="2"
            points={rows.map((v) => px(v) + ',' + py(v[k])).join(' ')}
          />
          {index != null && (
            <circle fill={ink[j]} cx={px(rows[index])} cy={py(rows[index][k])} r="4" />
          )}
        </g>
      ))}
    </svg>
  );
}
function Jet({ r, index, change }: View) {
  const [distance, set] = useState(false),
    [plot, pick] = useState('Diameter');
  const s = r.states[index],
    d = r.states[0].wetNM,
    wet = (45 * s.wetNM) / d,
    dry = (45 * s.dryEqNM) / d;
  const curves: Record<string, string[][]> = {
    Diameter: [
      ['wetNM', 'Wet · nm'],
      ['dryEqNM', 'Dry equivalent · nm'],
    ],
    Fractions: [
      ['polymer', 'Polymer · vol/vol'],
      ['solvent', 'Solvent · vol/vol'],
    ],
    Velocity: [['speedMS', 'Speed · m/s']],
    Flux: [['polymerFluxM3S', 'Polymer volume flux · m³/s']],
  };
  return (
    <>
      <svg className="trschema" viewBox="0 0 700 149">
        <text x="28" y="22">
          INLET
        </text>
        <text x="250" y="22">
          SELECTED SECTION　·　COMMON SCALE
        </text>
        <path stroke="currentColor" strokeDasharray="6 4" d="M20 81H680" />
        {[45, wet, dry].map((a, j) => (
          <g key={j} transform={'translate(' + [87, 325, 568][j] + ',81)'}>
            <circle
              r={a}
              fill="currentColor"
              fillOpacity=".13"
              stroke="currentColor"
              strokeWidth="2"
              strokeDasharray={j === 2 ? '4 2' : ''}
            />
            <text textAnchor="middle" y="61">
              {['Initial wet', 'Wet', 'Equivalent dry'][j]} · {f([d, s.wetNM, s.dryEqNM][j], 5)} nm
            </text>
          </g>
        ))}
        <path d="M160 75h70l-7 -5m7 5 -7 5" fill="none" stroke="currentColor" />
      </svg>
      <div className="mbar">
        {Object.keys(curves).map((k) => (
          <button key={k} aria-pressed={k === plot} onClick={() => pick(k)}>
            {k}
          </button>
        ))}
        <span className="spacer" />
        <select
          aria-label="Horizontal axis"
          value={distance ? 'Distance' : 'Time'}
          onChange={(e) => set(e.target.value === 'Distance')}
        >
          <option>Time</option>
          <option>Distance</option>
        </select>
      </div>
      <Trace
        rows={r.states}
        x={distance ? 'distanceM' : 'timeMS'}
        series={curves[plot]}
        label={distance ? 'Prescribed distance · m' : 'Time · ms'}
        index={index}
        change={change}
      />
      {cells([
        ['Wet · nm', f(s.wetNM)],
        ['Equivalent dry · nm', f(s.dryEqNM)],
        ['Stretch L / L₀', f(s.stretch)],
        ['Polymer fraction', f(s.polymer)],
        ['Solvent fraction', f(s.solvent)],
        ['Initial solvent left', f(s.remaining)],
        ['Speed · m/s', f(s.speedMS)],
        ['Distance · m', f(s.distanceM)],
        ['Polymer flux · m³/s', f(s.polymerFluxM3S)],
      ])}
      <div className="mbar">
        Derived inlet flow　{f(r.feedM3S)} m³/s　·　Fractions by volume　·　— inapplicable
      </div>
    </>
  );
}
function Channel({ r, index, change }: View) {
  const row = r.states[index];
  return (
    <>
      <svg className="trschema" viewBox="0 0 700 152">
        {(['forward', 'reverse'] as const).map((k, j) => {
          const segs = j ? [...r.segments].reverse() : r.segments;
          const w = (442 * row[k + 'M']) / r.lengthM;
          let offset = 115;
          return (
            <g key={k} transform={'translate(0,' + (32 + j * 68) + ')'}>
              <text x="14" y="19">
                {j ? 'REV' : 'FWD'} →
              </text>
              <rect x="115" y="1" width={w} height="27" fill="currentColor" fillOpacity=".22" />
              {segs.map((s) => {
                const left = offset,
                  width = (442 * s.lengthM) / r.lengthM;
                offset += width;
                return (
                  <g key={s.id}>
                    <rect
                      x={left}
                      width={width}
                      height="29"
                      stroke="currentColor"
                      fill="none"
                      strokeWidth="1.5"
                    />
                    {width > 60 && (
                      <text x={left + width / 2} textAnchor="middle" y="-7">
                        #{s.id} · {f(s.angleDeg, 4)}°
                      </text>
                    )}
                  </g>
                );
              })}
              <path stroke="currentColor" strokeWidth="3" d={'M' + (115 + w) + ' -3v35'} />
              <text x="574" y="19">
                {f(row[k + 'UM'])} µm
              </text>
            </g>
          );
        })}
      </svg>
      <Trace
        rows={r.states}
        x="timeUS"
        series={[
          ['forwardUM', 'Forward · µm'],
          ['reverseUM', 'Reverse · µm'],
        ]}
        label="Elapsed time · µs"
        index={index}
        change={change}
      />
      <table>
        <thead>
          <tr>
            <th>Inlet</th>
            <th>Window end</th>
            <th>Calculated arrival</th>
            <th>Current R · Pa s/m³</th>
          </tr>
        </thead>
        <tbody>
          {(['forward', 'reverse'] as const).map((k) => (
            <tr key={k}>
              <td>{k}</td>
              <td>{r[k].windowState}</td>
              <td>
                {r[k].blockedId ? 'Blocked at #' + r[k].blockedId : f(r[k].arrivalUS) + ' µs'}
              </td>
              <td>{f(row[k + 'Resistance'])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {cells([
        ['Both directions · complete entry', 'Δp > ' + f(r.thresholdPa, 9) + ' Pa'],
        ['Hypothetical full bore · m³/(Pa s)', f(r.hypotheticalConductance)],
      ])}
      <table>
        <thead>
          <tr>
            <th>Segment</th>
            <th>Entry · Pa</th>
            <th>Drive · Pa</th>
            <th>Filled R · Pa s/m³</th>
          </tr>
        </thead>
        <tbody>
          {r.segments.map((v) => (
            <tr key={v.id}>
              <td>
                #{v.id}　{f(v.angleDeg)}°
              </td>
              <td>{f(v.entryPa)}</td>
              <td>{f(v.drivePa)}</td>
              <td>{f(v.resistancePaSM3)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
const decode = (s: string) => Uint8Array.from(atob(s), (v) => v.charCodeAt(0));
function Diffusion({ result }: { result: Result }) {
  const { base: b, refined: t, request: q } = result;
  const [z, y, x] = b.shapeZYX;
  const [plane, pick] = useState(1),
    [slice, move] = useState(Math.floor(y / 2));
  const canvas = useRef<HTMLCanvasElement>(null);
  const [w, h, n] = [
    [x, y, z],
    [x, z, y],
    [y, z, x],
  ][plane];
  const [c, labels] = useMemo(
    () => [new Float64Array(decode(b.concentrationF64LE).buffer), decode(b.labelsU8)] as const,
    [b],
  );
  const [probe, read] = useState('');
  const at = (i: number, j: number) =>
    [(slice * y + j) * x + i, (j * y + slice) * x + i, (j * y + i) * x + slice][plane];
  const describe = (k: number) =>
    ['Solid', 'Isolated · undefined', 'Min only', 'Max only', 'Spanning'][labels[k]] +
    (labels[k] > 1 ? ' · ' + f(c[k]) + ' mol/m³' : '');
  useEffect(() => {
    const ctx = canvas.current!.getContext('2d')!;
    const data = ctx.createImageData(w, h);
    for (let j = 0; j < h; j++)
      for (let i = 0; i < w; i++) {
        const k = at(i, h - j - 1),
          v = (c[k] - q.low) / (q.high - q.low);
        const rgb =
          labels[k] === 0
            ? [15, 21, 28]
            : labels[k] === 1
              ? [185, 145, 202]
              : v < 0.5
                ? [38 - 42 * v, 74 + 260 * v, 166 + 48 * v]
                : [17 + 474 * (v - 0.5), 204 + 56 * (v - 0.5), 190 - 250 * (v - 0.5)];
        data.data.set([...rgb, 255], 4 * (j * w + i));
      }
    ctx.putImageData(data, 0, 0);
    read('');
  }, [plane, slice, b]);
  return (
    <>
      <div className="mbar">
        {['XY', 'XZ', 'YZ'].map((a, i) => (
          <button
            key={a}
            aria-pressed={plane === i}
            onClick={() => {
              pick(i);
              move(Math.floor(b.shapeZYX[i] / 2));
            }}
          >
            {a}
          </button>
        ))}
        <input
          type="range"
          aria-label="Section cell"
          min={0}
          max={n - 1}
          value={slice}
          onChange={(e) => move(+e.target.value)}
        />
        <code>
          {'ZYX'[plane]} {slice + 1} / {n}　·　{q.axis} drive {q.reverse ? '−' : '+'}
        </code>
      </div>
      <div className="trmap">
        <span className="traxes">
          {['Y', 'Z', 'Z'][plane]} ↑　{['X', 'X', 'Y'][plane]} →<br />
          {w} × {h} cells
        </span>
        <canvas
          width={w}
          height={h}
          ref={canvas}
          style={{ width: 'min(90%, ' + (210 * w) / h + 'px)' }}
          onMouseLeave={() => read('')}
          onMouseMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            read(
              describe(
                at(
                  Math.floor((w * (e.clientX - box.left)) / box.width),
                  h - 1 - Math.floor((h * (e.clientY - box.top)) / box.height),
                ),
              ),
            );
          }}
        />
      </div>
      <div className="trlegend">
        {q.low} <i /> {q.high} mol/m³　<b>■</b> Solid　<span>■ Isolated</span>　
        {probe || 'Hover to probe'}
      </div>
      {cells([
        ['Dₑff · m²/s', f(b.effectiveM2S)],
        ['Dₑff / D₀', f(b.factor)],
        ['τ = ε / factor', f(b.tau)],
        ['Total void ε', f(b.porosity)],
        ['Spanning / total cells', f(b.spanningPerTotal)],
        ['PCG · ' + b.iterations, b.state],
      ])}
      <table>
        <thead>
          <tr>
            <th>h · µm</th>
            <th>Dₑff / D₀</th>
            <th>Residual</th>
            <th>Δ flux / max</th>
            <th>Min · mol/s</th>
            <th>Max · mol/s</th>
          </tr>
        </thead>
        <tbody>
          {[b, ...(t ? [t] : [])].map((m) => (
            <tr key={m.pitchUM}>
              <td>{m.pitchUM}</td>
              <td>{f(m.factor)}</td>
              <td>{f(m.trueResidual, 3)}</td>
              <td>{f(m.relativeMismatch, 3)}</td>
              <td>{f(m.minFaceMolS, 4)}</td>
              <td>{f(m.maxFaceMolS, 4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mbar">
        Components　
        {Object.entries(b.components).map(([k, v]) => (
          <code key={k}>
            {k} {v}　
          </code>
        ))}
      </div>
      <Trace
        rows={b.faces}
        x="positionUM"
        series={[['rateMolS', 'Signed face rate · mol/s']]}
        label={q.axis + ' · face position in µm · base grid'}
      />
    </>
  );
}
