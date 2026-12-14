import { exportHint } from './engineering';
import { Reader } from './Methods';
import { Calculate, Feedback } from './Controls';
import { useState, useRef, useEffect } from 'react';
import { request, api } from './domain';
import { browserDownload } from './Downloads';
import { Split } from './Instrument';
import { Trace, type Frozen } from './Transport';
import './hydraulic.css';

type Draft = {
  axis: string;
  dropPa: number;
  offsetPa: number;
  viscosityPaS: number;
  densityKgM3: number | null;
  accept: boolean;
  reverse: boolean;
  refine: boolean;
};
type Props = {
  openJanus: () => void;
  source?: Frozen;
  tree: React.ReactNode;
  back: () => void;
  options: { preset: object; assumptions: string; limitations: string };
  switchTo: (k: 'channel' | 'diffusion') => void;
};
type Reading = number | null;
type Study = {
  axis: string;
  pitchM: number;
  dropPa: number;
  minPa: number;
  maxPa: number;
  shapeZYX: number[];
  areaM2: number;
  lengthM: number;
  state: string;
  kM2: Reading;
  kUM2: Reading;
  flowNLS: number;
  flowM3S: number;
  superficialMS: number;
  conductance: Reading;
  reBound: Reading;
  screen: string;
  diagnostics: Record<string, Reading>;
  components: Record<string, number>;
  profile: Record<string, number>[];
};
type Output = {
  digest: string;
  ms: number;
  result: {
    base: Study;
    reverse: Study | null;
    refined: Study | null;
    reciprocity: Record<string, Reading> | null;
    fields: Record<string, { bytes: number }>;
  };
};
type Slice = {
  plane: string;
  index: number;
  width: number;
  height: number;
  positionUM: number;
  labels: number[];
  values: Record<string, Reading[]>;
};
const fmt = (x: Reading, n = 5) =>
  x == null
    ? '—'
    : Math.abs(x) >= 1e6 || (x !== 0 && Math.abs(x) < 1e-4)
      ? x.toExponential(n - 1)
      : Number(x.toPrecision(n)).toString();
const planes = ['XY', 'XZ', 'YZ'];
const components = ['pressure', 'speed', 'X', 'Y', 'Z', 'divergence'];
const header = (s: string) => <div className="mhead">{s}</div>;
const scale = (x: Reading, a: number) => (x === null ? null : x * a);
export function Hydraulic({ openJanus, source, options, tree, back, switchTo }: Props) {
  const [draft, set] = useState(options.preset as Draft),
    [out, apply] = useState<Output>(),
    [view, draw] = useState<Slice>(),
    [err, fail] = useState<Error | string>(''),
    [busy, work] = useState(''),
    [note, say] = useState(''),
    [enabled, enable] = useState(!!source),
    [mask, pack] = useState(false),
    [full, fields] = useState(false),
    [kpa, units] = useState(false),
    [left, lw] = useState(213),
    [right, rw] = useState(294);
  const seq = useRef(0),
    timer = useRef(0);
  const info = enabled ? source?.info : undefined,
    key = source?.key || '',
    r = out?.result,
    b = r?.base;
  function clear() {
    apply(undefined);
    draw(undefined);
    fail('');
    say('');
    pack(false);
    fields(false);
  }
  function stop(msg: string) {
    seq.current++;
    clearTimeout(timer.current);
    clear();
    work('');
    enable(false);
    say(msg);
    if (key) api('transport', { action: 'cancel', key, payload: {} }).catch(() => {});
  }
  function arm() {
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => stop('Expired · select S1 again'), 900000);
  }
  useEffect(() => {
    if (key) arm();
    return () => {
      seq.current++;
      clearTimeout(timer.current);
    };
  }, []);
  function edit(p: Partial<Draft>) {
    clear();
    set({ ...draft, ...p });
  }
  function body(action: string, payload: object) {
    return { key, action, payload };
  }
  async function run(op: string, plane = 'XZ', index?: number) {
    if (!info || busy) return;
    const id = ++seq.current;
    arm();
    work(op);
    fail('');
    say('');
    try {
      let result = out;
      if (op === 'calculate') {
        clear();
        result = await api<Output>(
          'transport',
          body('calculate', {
            studio: 'hydraulic',
            request: { ...draft, accept: true, source: info.manifestSHA256 },
          }),
        );
        if (seq.current !== id) return;
        apply(result);
      }
      const digest = result!.digest;
      if (op === 'section' || op === 'calculate') {
        const i = index ?? Math.floor(info.shapeZYX[planes.indexOf(plane)] / 2);
        const slice = await api<Slice>('transport', body('section', { digest, plane, index: i }));
        if (seq.current === id) draw(slice);
      } else if (view) {
        const res = await request(
          'transport',
          body('export', {
            format: op,
            digest,
            mask: op === 'zip' && mask,
            full: op === 'zip' && full,
            plane: view.plane,
            index: view.index,
          }),
        );
        if (seq.current !== id) return;
        const name = await browserDownload(res, 'S4-Stokes', () => seq.current === id);
        if (seq.current === id) say('Download verified · ' + name);
      }
    } catch (e) {
      if (seq.current === id) fail(e as Error);
    } finally {
      if (seq.current === id) work('');
    }
  }
  const unit = kpa ? 'kPa' : 'Pa',
    div = kpa ? 1000 : 1;
  const allowed = !!r && Object.values(r.fields).reduce((n, v) => n + v.bytes, 0) <= 4194304;
  function num(
    k: 'dropPa' | 'offsetPa' | 'viscosityPaS' | 'densityKgM3',
    label: string,
    u: string,
    s = 1,
  ) {
    const x = draft[k];
    return (
      <label className="mnum">
        <span>{label}</span>
        <input
          type="number"
          data-field={k}
          aria-label={label}
          step="any"
          value={x != null && Number.isFinite(x) ? Number((x * s).toPrecision(14)) : ''}
          placeholder={k === 'densityKgM3' ? 'Optional' : ''}
          onChange={(e) =>
            edit({
              [k]: e.target.value === '' && k === 'densityKgM3' ? null : e.target.valueAsNumber / s,
            })
          }
        />
        <small>{u}</small>
      </label>
    );
  }
  return (
    <div className="morph physics transport hydro">
      <div className="mbar mtools">
        <Reader id={'S4.hydraulic'} />
        <b>S4　/　Saturated hydraulic flow</b>
        <Calculate
          id="S4.hydraulic"
          scope={[
            info?.manifestSHA256,
            draft.axis,
            draft.densityKgM3 !== null,
            draft.reverse,
            draft.refine,
          ]}
          disabled={!info || !!busy}
          submit={() => run('calculate')}
        >
          Solve Stokes
        </Calculate>
        <button disabled={!info} onClick={() => stop('Cancelled · hydraulic source cleared')}>
          Cancel
        </button>
        <span className="spacer" />
        {['json', 'csv', 'svg', 'zip'].map((k, i) => (
          <button
            title={exportHint(k.toUpperCase())}
            key={k}
            disabled={!view || !!busy}
            onClick={() => run(k)}
          >
            {['Manifest JSON', 'Profile CSV', 'Profile SVG', 'Study ZIP'][i]}
          </button>
        ))}
      </div>
      {err && <Feedback message={err} clear={() => fail('')} />}
      <div className="workspace mbody">
        <aside style={{ width: left }} className="mleft">
          {tree}
          {header('Transport model')}
          <button className="mexample" onClick={() => switchTo('channel')}>
            <span aria-hidden className="pcode">
              01
            </span>
            Ideal layered capillary
          </button>
          <button className="mexample" onClick={() => switchTo('diffusion')}>
            <span aria-hidden className="pcode">
              02
            </span>
            Saturated pore diffusion
          </button>
          <button className="mexample" aria-pressed>
            <span aria-hidden className="pcode">
              03
            </span>
            Saturated hydraulic flow
          </button>
          <button className="mexample" onClick={openJanus}>
            <span className="pcode" aria-hidden>
              04
            </span>
            Finite droplet / Janus paths
          </button>
          {header('Model assumptions')}
          <p>{options.assumptions}</p>
          {header('Open ends')}
          <p className="conditional">μ ∂ₙu − p n = −pᵣ n</p>
          <p>Reservoir pressures act on open faces. Cell pressure is solved.</p>
          {header('Interpretation')}
          <p>{options.limitations}</p>
          <small>
            Steady MAC · MINRES
            <br />
            Single phase · synthetic only
            <br />≤ 64 per axis · 131,072 cells
            <br />
            3,200 iterations · 25 s per job
          </small>
        </aside>
        <Split side="left" value={left} max={315} resize={lw} />
        <main className="physmain">
          <div className="mbar">
            <b>{b ? 'Computed field · ' + b.state : 'Pressure-driven Stokes flow'}</b>
            <span className="spacer" />
            {out && (
              <code title={out.digest}>
                {out.digest.slice(0, 12)} · {fmt(out.ms / 1000)} s
              </code>
            )}
          </div>
          {busy && (
            <div role="status" className="mbar">
              <progress />
              {busy === 'calculate'
                ? 'Solving momentum and continuity…'
                : 'Preparing ' + busy + '…'}
            </div>
          )}
          {!b || !view ? (
            <div className="trdraft">
              <div>
                <b>Saturated hydraulic flow</b>
                <p>−∇p + μ∇²u = 0　　 ∇ · u = 0</p>
                <p>
                  {!info
                    ? 'Generate S1 geometry and choose Analyze hydraulic flow to freeze its complete voxel mask.'
                    : busy
                      ? 'Computing…'
                      : 'Inspect the pressure drop, viscosity and wall assumptions before solving.'}
                </p>
                {!info && <button onClick={back}>Select in S1</button>}
              </div>
            </div>
          ) : (
            <>
              <Field
                view={view}
                b={b}
                disabled={!!busy}
                section={(p, i) => run('section', p, i)}
                kpa={kpa}
              />
              <div className="trvalues">
                {[
                  ['Apparent K · m²', fmt(b.kM2)],
                  ['K · µm²', fmt(b.kUM2)],
                  ['Signed Q · nL/s', fmt(b.flowNLS)],
                  ['Superficial · µm/s', fmt(b.superficialMS * 1e6)],
                  ['G · m³/(Pa s)', fmt(b.conductance)],
                  ['Re bound', fmt(b.reBound)],
                ].map(([name, val]) => (
                  <div key={name}>
                    <small>{name}</small>
                    <b>{val}</b>
                  </div>
                ))}
              </div>
              <div className="mbar hydscreen">
                {b.screen}　·　{b.axis} direction　·　
                {b.state === 'zero drive'
                  ? 'K and G unavailable'
                  : b.state === 'blocked geometry'
                    ? 'No through path'
                    : 'Apparent K · finite ROI only'}
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Grid</th>
                    <th>Δp · Pa</th>
                    <th>Q · m³/s</th>
                    <th>K · µm²</th>
                    <th>Iterations</th>
                  </tr>
                </thead>
                <tbody>
                  {[b, r!.reverse, r!.refined].map(
                    (s, i) =>
                      s && (
                        <tr key={i}>
                          <td>{['Applied', 'Reversed', 'h / 2'][i]}</td>
                          <td>{fmt(s.dropPa)}</td>
                          <td>{fmt(s.flowM3S)}</td>
                          <td>{fmt(s.kUM2)}</td>
                          <td>{s.diagnostics.iterations}</td>
                        </tr>
                      ),
                  )}
                </tbody>
              </table>
              {r!.reciprocity && (
                <div className="mbar">
                  Reversal · relative velocity {fmt(r!.reciprocity.velocityRelative)}　rate{' '}
                  {fmt(r!.reciprocity.rateRelative)}
                </div>
              )}
              <div className="mbar">
                <small>
                  Residuals check the numerical solve. Compare h / 2 for resolution error.{' '}
                  {b.reBound == null ? 'Inertia unknown without density.' : ''}
                </small>
                <br />
                <b>True residuals</b>　Momentum {fmt(b.diagnostics.momentum, 3)}　Continuity{' '}
                {fmt(b.diagnostics.continuity, 3)}　Plane error {fmt(b.diagnostics.planeError, 3)}
              </div>
              <div className="mbar">
                Work {fmt(b.diagnostics.workW)} W　Dissipation {fmt(b.diagnostics.dissipationW)}{' '}
                W　Relative error {fmt(b.diagnostics.energyError, 3)}
              </div>
              <div className="mbar">
                Components　
                {Object.entries(b.components).map(([k, v]) => (
                  <code key={k}>
                    {k} {v}　
                  </code>
                ))}
              </div>
              <Trace
                rows={b.profile}
                x="positionUM"
                series={[['rateNLS', 'Signed flow · nL/s']]}
                label={b.axis + ' plane position · µm'}
              />
            </>
          )}
        </main>
        <Split side="right" value={right} max={440} resize={rw} />
        <aside className="mright" style={{ width: right }}>
          <fieldset disabled={!!busy}>
            {header('S1 · frozen solid mask')}
            {info ? (
              <>
                <p>
                  ZYX　{info.shapeZYX.join(' × ')}　·　{info.pitchUM} µm
                  <br />
                  Seed {info.seed}　·　{info.maskSHA256.slice(0, 12)}
                </p>
                <details>
                  <summary>Source hashes</summary>
                  <code>
                    Mask　{info.maskSHA256}
                    <br />
                    Manifest　{info.manifestSHA256}
                  </code>
                </details>
              </>
            ) : (
              <p>No active source</p>
            )}
            <button onClick={back}>{info ? 'Replace in S1' : 'Open Morphology'}</button>
            {header('Reservoirs & liquid')}
            <div className="mrow">
              Drive{' '}
              {['X', 'Y', 'Z'].map((k) => (
                <button
                  key={k}
                  aria-label={'Drive ' + k}
                  aria-pressed={draft.axis === k}
                  onClick={() => edit({ axis: k })}
                >
                  {k}
                </button>
              ))}
              <span className="spacer" />
              <select
                aria-label="Pressure unit"
                value={unit}
                onChange={(e) => units(e.target.value === 'kPa')}
              >
                <option>Pa</option>
                <option>kPa</option>
              </select>
            </div>
            {num('dropPa', 'Signed Δp', unit, 1 / div)}
            {num('offsetPa', 'Midpoint', unit, 1 / div)}
            <small>
              Δp = p({draft.axis} min) − p({draft.axis} max)
            </small>
            {b && (
              <p>
                Min face {fmt(b.minPa / div)} {unit}　Max face {fmt(b.maxPa / div)} {unit}
                <br />L {fmt(b.lengthM * 1e6)} µm　A {fmt(b.areaM2 * 1e12)} µm²
              </p>
            )}
            {num('viscosityPaS', 'Viscosity', 'mPa·s', 1000)}
            {num('densityKgM3', 'Density', 'kg/m³')}
            <small>Density only screens for inertia.</small>
            {header('Independent comparisons')}
            {(['reverse', 'refine'] as const).map((k, i) => (
              <label key={k} className="pconfirm">
                <input
                  type="checkbox"
                  checked={draft[k]}
                  onChange={(e) => edit({ [k]: e.target.checked })}
                />
                {[' Reverse reservoirs', ' Compare h / 2 · same marks'][i]}
              </label>
            ))}
            {header('ZIP contents')}
            <small>Summary, selected section and profile</small>
            <label className="pconfirm">
              <input
                type="checkbox"
                checked={mask}
                disabled={!view}
                onChange={(e) => pack(e.target.checked)}
              />{' '}
              Include solid mask
            </label>
            <label className="pconfirm">
              <input
                type="checkbox"
                checked={full}
                disabled={!allowed}
                onChange={(e) => fields(e.target.checked)}
              />{' '}
              Include full base fields
            </label>
            {b && !allowed && <small>Full fields exceed 4 MiB. Section export available.</small>}
          </fieldset>
        </aside>
      </div>
      <div className="mbar" role="status">
        {note || 'Temporary · export before leaving'}
        <span className="spacer" />
        Stokes 1.0 · local session
      </div>
    </div>
  );
}
function Field({
  view: v,
  b,
  disabled,
  section,
  kpa,
}: {
  view: Slice;
  b: Study;
  disabled: boolean;
  section: (p: string, i?: number) => void;
  kpa: boolean;
}) {
  const [key, show] = useState('pressure'),
    [arrows, toggle] = useState(true),
    [probe, read] = useState<number>(),
    [pos, select] = useState(v.index);
  const canvas = useRef<HTMLCanvasElement>(null);
  const { width: w, height: h, labels, plane, values } = v;
  const a = values[key],
    pressure = key === 'pressure',
    signed = ['X', 'Y', 'Z', 'divergence'].includes(key);
  const scaleBy = pressure ? (kpa ? 0.001 : 1) : key === 'divergence' ? 1 : 1e6;
  const units = pressure ? (kpa ? 'kPa' : 'Pa') : key === 'divergence' ? 's⁻¹' : 'µm/s';
  const ok = a.filter((x, j): x is number => x != null && labels[j] > 0);
  const limit = Math.max(0, ...ok.map(Math.abs));
  const lo = signed ? -limit : pressure && ok.length ? Math.min(...ok) : 0;
  const hi = pressure && ok.length ? Math.max(...ok) : limit;
  const axis = planes.indexOf(plane),
    count = b.shapeZYX[axis];
  const dx = values[plane[0]] as number[],
    dy = values[plane[1]] as number[];
  const peak = Math.max(...dx.map((x, i) => Math.hypot(x, dy[i])));
  const step = Math.max(1, Math.ceil(Math.max(w, h) / 14));
  const ref = step * 0.82;
  const vectors = [];
  if (arrows && peak)
    for (let j = Math.floor(step / 2); j < h; j += step)
      for (let i = Math.floor(step / 2); i < w; i += step) {
        const k = j * w + i,
          x = (dx[k] * ref) / peak,
          y = (-dy[k] * ref) / peak;
        const len = Math.hypot(x, y);
        if (len < 0.04 * ref) continue;
        vectors.push(
          <path
            key={k}
            transform={
              'translate(' +
              (i + 0.5) +
              ' ' +
              (h - j - 0.5) +
              ') rotate(' +
              (Math.atan2(y, x) * 180) / Math.PI +
              ')'
            }
            d={
              'M0 0H' +
              len +
              'l' +
              -0.25 * len +
              ' ' +
              0.17 * len +
              'm0 ' +
              -0.34 * len +
              ' ' +
              0.25 * len +
              ' ' +
              0.17 * len
            }
            stroke="#fff"
            fill="none"
            strokeWidth={step * 0.047}
          />,
        );
      }
  useEffect(() => {
    select(v.index);
    read(undefined);
  }, [v]);
  useEffect(() => {
    const ctx = canvas.current!.getContext('2d')!,
      image = ctx.createImageData(w, h);
    a.forEach((x, k) => {
      const t = hi === lo ? 0.5 : ((x ?? lo) - lo) / (hi - lo);
      const rgb = !labels[k]
        ? [12, 18, 25]
        : labels[k] === 1
          ? [153, 114, 176]
          : signed
            ? [34 + 210 * t, 96 + 112 * (1 - Math.abs(2 * t - 1)), 230 - 200 * t]
            : t < 0.5
              ? [35 - 40 * t, 65 + 246 * t, 156 + 38 * t]
              : [15 + 468 * (t - 0.5), 188 + 78 * (t - 0.5), 175 - 258 * (t - 0.5)];
      image.data.set([...rgb, 255], 4 * ((h - 1 - Math.floor(k / w)) * w + (k % w)));
    });
    ctx.putImageData(image, 0, 0);
  }, [v, key]);
  const change = (i: number) => {
    if (i !== v.index) section(plane, i);
  };
  return (
    <>
      <div className="mbar">
        {components.map((k, i) => (
          <button key={k} aria-pressed={k === key} onClick={() => show(k)}>
            {['Pressure', 'Speed', 'uX', 'uY', 'uZ', 'Divergence'][i]}
          </button>
        ))}
        <span className="spacer" />
        <label>
          <input type="checkbox" checked={arrows} onChange={(e) => toggle(e.target.checked)} />{' '}
          Vectors
        </label>
      </div>
      <div className="mbar">
        {planes.map((p) => (
          <button
            disabled={disabled}
            key={p}
            aria-pressed={p === plane}
            onClick={() => {
              if (p !== plane) section(p);
            }}
          >
            {p}
          </button>
        ))}
        <input
          type="range"
          aria-label="Hydraulic section"
          disabled={disabled}
          min={0}
          max={count - 1}
          value={pos}
          onChange={(e) => {
            select(+e.target.value);
            if (!e.currentTarget.matches(':active')) change(+e.target.value);
          }}
          onPointerUp={(e) => change(+e.currentTarget.value)}
          onKeyUp={(e) => change(+e.currentTarget.value)}
        />
        <code>
          {'ZYX'[axis]} {pos + 1}/{count}　{fmt(v.positionUM)} µm
        </code>
      </div>
      <div className="hydstage">
        <code>
          {plane[1]} ↑　{plane[0]} →<br />
          {fmt(w * b.pitchM * 1e6)} × {fmt(h * b.pitchM * 1e6)} µm
        </code>
        <div style={{ width: 'min(84%, ' + (258 * w) / h + 'px)' }}>
          <canvas
            ref={canvas}
            width={w}
            height={h}
            onMouseLeave={() => read(undefined)}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const x = Math.floor(((e.clientX - rect.x) * w) / rect.width),
                y = h - 1 - Math.floor(((e.clientY - rect.y) * h) / rect.height);
              if (x >= 0 && x < w && y >= 0 && y < h) read(y * w + x);
            }}
          />
          <svg viewBox={'0 0 ' + w + ' ' + h}>{vectors}</svg>
        </div>
        {arrows && (
          <code>
            In-plane vectors
            <br />
            {peak ? fmt(peak * 1e6) + ' µm/s = ' + fmt(ref, 3) + ' cells' : 'Zero projection'}
          </code>
        )}
      </div>
      <div className="trlegend">
        {ok.length ? (
          <>
            {fmt(lo * scaleBy)}{' '}
            <i
              className={signed ? 'signed' : ''}
              style={lo === hi ? { background: signed ? '#8bd07b' : '#0fbcaf' } : {}}
            />{' '}
            {fmt(hi * scaleBy)} {units}
          </>
        ) : (
          'No defined pressure'
        )}
        　□ Solid　<span>■ Isolated</span>　
        {probe === undefined
          ? 'Hover to probe'
          : !labels[probe]
            ? 'Solid'
            : labels[probe] === 1
              ? 'Isolated'
              : fmt(scale(a[probe], scaleBy)) + ' ' + units}
      </div>
    </>
  );
}
