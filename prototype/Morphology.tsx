import { Reader } from './Methods';
import { Transfer, Feedback } from './Controls';
import type { Frozen } from './Transport';
import { useEffect, useRef, useState } from 'react';
import { api, request, fmt, human } from './domain';
import { browserDownload } from './Downloads';
import { Split } from './Instrument';
import { Volume, Slice, planes, Viewer } from './Volume';
import './morph.css';

type Mark = { d: number; length: number; weight: number };
type Layer = {
  stream: number;
  label: string;
  thickness: number;
  marks: Mark[];
  orientation: string;
  angle: number;
  spread: number;
  mode: string;
  value: number;
  density: number | null;
  source: string | null;
};
type Draft = {
  schema: string;
  unit: string;
  width: number;
  depth: number;
  h: number;
  seed: number;
  connect: boolean;
  layers: Layer[];
};
type Source = {
  id: string;
  index: number;
  studio: string;
  values: Partial<Layer>;
};
type Catalog = { presets: Draft[]; sources: Source[] };
type Slab = Layer & {
  shape: number[];
  offset: number;
  target: number;
  rate: number;
  void: number;
  proposed: number;
  intersecting: number;
  cutGrains: number;
  voxelHits: number;
  clippedLength: number;
  solidVolume: number;
  voidVolume: number;
  state: string;
  realizedMarks: (Mark & { proposed: number; intersecting: number })[];
  orientationSample: { tensor: number[][] | null; histogram: number[] };
  mass: { kg: number; scenarioM07ThicknessM: number | null } | null;
};
type Connectivity = {
  components: number;
  denominatorVoid: number;
  largest: number;
  fractionXYZ: number[] | null;
};
type Applied = {
  manifest: {
    metrics: {
      layers: Slab[];
      target: number;
      void: number;
      h: number;
      dimensions: number[];
      shape: number[];
      depthVoid: number[];
      connectivity: Connectivity | null;
      solidCells: number;
      solidVolume: number;
      voidVolume: number;
      maskSHA256: string;
    };
    request: Draft;
    limitations: string[];
  };
  viewer: Viewer;
  elapsedMs: number;
};
type Comparison = {
  kind: string;
  rows: {
    seed: number;
    h: number;
    void: number;
    layerVoid: number[];
    connectivity: Connectivity | null;
  }[];
  mean: number;
  sd: number;
  minimum: number;
  maximum: number;
  delta: number;
};

type Props = {
  analyze: (s: Frozen) => void;
  tree: React.ReactNode;
  dry?: { id: string; request: object; diameter: number };
};
export function Morphology(props: Props) {
  const [cat, set] = useState<Catalog>(),
    [error, fail] = useState('');
  useEffect(() => {
    api<Catalog>('morphology', { action: 'catalog' })
      .then(set)
      .catch((e) => fail(e.message));
  }, []);
  return cat ? <Bench cat={cat} {...props} /> : <main>{error || 'Loading morphology…'}</main>;
}
const f = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? '—' : fmt(x));
function Num({
  label,
  value,
  edit,
  unit = '',
}: {
  label: string;
  value: number | null;
  edit: (n: number) => void;
  unit?: string;
}) {
  return (
    <label className="mnum">
      <span>{label}</span>
      <input
        type="number"
        aria-label={label}
        step="any"
        autoComplete="off"
        value={value == null || Number.isNaN(value) ? '' : value}
        onChange={(e) => edit(e.target.valueAsNumber)}
      />
      <small>{unit}</small>
    </label>
  );
}
function Graph({
  data,
  title,
  axis,
  bars = false,
}: {
  data: number[];
  title: string;
  axis: string;
  bars?: boolean;
}) {
  const max = bars ? Math.max(1, ...data) : 1;
  const x = (i: number) => 29 + ((i + 0.5) * 260) / data.length;
  return (
    <div className="mgraph">
      <b>{title}</b>
      <svg viewBox="0 0 300 116" role="img" aria-label={title}>
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line x1="29" x2="290" y1={89 - 76 * t} y2={89 - 76 * t} stroke="#364452" />
            <text x="24" y={92 - 76 * t} textAnchor="end">
              {f(t * max)}
            </text>
          </g>
        ))}
        {bars ? (
          data.map((v, i) => (
            <rect
              key={i}
              x={x(i) - 9}
              width="18"
              y={89 - (v / max) * 76}
              height={(v / max) * 76}
              fill="#67c5ee"
            >
              <title>
                {i * 15}° to {(i + 1) * 15}° · {v}
              </title>
            </rect>
          ))
        ) : (
          <polyline
            points={data.map((v, i) => x(i) + ',' + (89 - v * 76)).join(' ')}
            fill="none"
            stroke="#9bdf80"
            strokeWidth="1.7"
          />
        )}
        <text x="155" y="109" textAnchor="middle">
          {axis}
        </text>
      </svg>
    </div>
  );
}

function GridHint({ q }: { q: Draft }) {
  const [note, update] = useState('');
  useEffect(() => {
    let live = true;
    update('');
    const timer = setTimeout(
      () =>
        api<{
          cells: number;
          maskBytes: number;
          ratio: number;
          expected: number;
          fine: boolean;
        }>('morphology', { action: 'preview', payload: q })
          .then((v) => {
            if (live)
              update(
                v.cells.toLocaleString() +
                  ' voxels · ' +
                  fmt(v.maskBytes / 1048576) +
                  ' MiB mask · min d/h ' +
                  fmt(v.ratio) +
                  ' · E[N] ' +
                  fmt(v.expected) +
                  (v.fine ? ' · h/2 fits grid' : ' · h/2 exceeds grid'),
              );
          })
          .catch(() => {
            if (live)
              update('Check inputs. Small ROI example · 4 × 4 × 2 µm, h 62.5 nm, d 250 nm.');
          }),
      180,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [q]);
  return <small style={{ display: 'block', minHeight: 40, lineHeight: 1.4 }}>{note}</small>;
}
function Bench({ analyze, cat, tree, dry }: { cat: Catalog } & Props) {
  const [draft, set] = useState<Draft>(() => {
      const q = structuredClone(cat.presets[0]);
      if (dry) {
        q.h = NaN;
        Object.assign(q.layers[0], {
          source: dry.id,
          label: 'S3 strand',
          marks: [{ d: Number(dry.diameter.toPrecision(15)), length: NaN, weight: 1 }],
          orientation: '',
          value: NaN,
        });
      }
      return q;
    }),
    [index, focus] = useState(0),
    [applied, display] = useState<Applied>(),
    [visible, lights] = useState<boolean[]>([]);
  const [busy, working] = useState(''),
    [error, fail] = useState<Error | string>(''),
    [note, say] = useState(''),
    [comp, compare] = useState<Comparison>(),
    [page, open] = useState('Statistics'),
    [plane, orient] = useState(0),
    [slices, seek] = useState([0, 0, 0]),
    [cut, overlay] = useState(false),
    [large, expand] = useState(false);
  const [left, lw] = useState(204),
    [right, rw] = useState(291),
    [bottom, bh] = useState(183);
  const session = useRef(''),
    epoch = useRef(0),
    timer = useRef(0);
  const metrics = applied?.manifest.metrics,
    selected = metrics?.layers[index],
    t = draft.layers[index],
    u = draft.unit === 'um' ? 'µm' : 'nm';
  const command = (action: string, payload: object, key = session.current) => ({
    action,
    payload,
    key,
  });
  function release() {
    ++epoch.current;
    clearTimeout(timer.current);
    if (session.current) api('morphology', command('cancel', {})).catch(() => {});
    session.current = '';
  }
  function invalidate() {
    release();
    display(undefined);
    compare(undefined);
    working('');
    fail('');
    say('');
    open('Statistics');
  }
  function edit(v: Partial<Draft>) {
    invalidate();
    set({ ...draft, ...v });
  }
  function layer(changes: Partial<Layer>) {
    const src = cat.sources.find((a) => a.id === t.source);
    if (
      src &&
      changes.source === undefined &&
      Object.keys(changes).some((k) => k in src.values || (k === 'mode' && 'value' in src.values))
    )
      changes.source = null;
    if (
      dry &&
      t.source === dry.id &&
      changes.marks &&
      (changes.marks.length !== 1 || changes.marks[0].d !== t.marks[0].d)
    )
      changes.source = null;
    edit({
      layers: draft.layers.map((a, i) => (i === index ? { ...a, ...changes } : a)),
    });
  }
  function select(i: number) {
    focus(i);
    if (metrics) {
      const a = metrics.layers[i];
      seek([a.offset + Math.floor(a.shape[2] / 2), slices[1], slices[2]]);
    }
  }
  function example(i: number) {
    const q = structuredClone(cat.presets[i]);
    focus(0);
    set(q);
    generate(q);
  }
  function alter(kind: string) {
    const a = [...draft.layers];
    if (kind === 'add') {
      a.push({
        ...structuredClone(t),
        stream: [0, 1, 2, 3, 4, 5, 6, 7].find((n) => !a.some((l) => l.stream === n))!,
        label: 'Layer ' + (a.length + 1),
        source: null,
      });
      focus(a.length - 1);
    } else if (kind === 'remove') {
      a.splice(index, 1);
      focus(Math.max(0, index - 1));
    } else if (kind === 'reverse') {
      a.reverse();
      focus(a.length - index - 1);
    }
    edit({ layers: a });
  }
  function run(label: string, task: (id: number) => Promise<void>) {
    const id = ++epoch.current;
    working(label);
    fail('');
    say('');
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      invalidate();
      say('Expired · generate again');
    }, 900000);
    task(id)
      .catch((e) => {
        if (epoch.current === id) fail(e);
      })
      .finally(() => {
        if (epoch.current === id) working('');
      });
  }
  function generate(q: Draft) {
    invalidate();
    run('Generating voxel union', async (id) => {
      const { key } = await api<{ key: string }>('morphology', {
        action: 'start',
      });
      if (id !== epoch.current) {
        await api('morphology', command('cancel', {}, key));
        return;
      }
      session.current = key;
      const linked = dry && q.layers.some((t) => t.source === dry.id);
      const a = await api<Applied>(
        'morphology',
        linked
          ? command('linked', { request: q, dry: { id: dry.id, request: dry.request } })
          : command('generate', q),
      );
      if (id !== epoch.current) return;
      lights(q.layers.map(() => true));
      seek(
        a.manifest.metrics.shape
          .slice()
          .reverse()
          .map((v) => Math.floor(v / 2)),
      );
      display(a);
    });
  }
  useEffect(() => {
    if (!dry) generate(draft);
    window.addEventListener('pagehide', release);
    return () => {
      window.removeEventListener('pagehide', release);
      release();
    };
  }, []);
  function study(kind: string) {
    run(kind === 'seeds' ? 'Comparing five seeds' : 'Refining the same grains', async (id) => {
      const a = await api<Comparison>('morphology', command('compare', { kind }));
      if (id === epoch.current) {
        compare(a);
        open('Comparison');
      }
    });
  }
  function save(format: string) {
    run('Checking download', async (id) => {
      const res = await request(
        'morphology',
        command('export', {
          format,
          plane: planes[plane],
          index: slices[plane],
        }),
      );
      if (id === epoch.current) {
        const name = await browserDownload(res, 'S1-morphology', () => epoch.current === id);
        if (id === epoch.current) say('Download sent · ' + name);
      }
    });
  }
  function copy(src: Source) {
    const a = src.values;
    layer({
      thickness: a.thickness == null ? NaN : a.thickness * (draft.unit === 'um' ? 1 : 1000),
      density: a.density ?? null,
      value: a.value ?? NaN,
      mode: 'void',
      source: src.id,
      marks: [{ d: NaN, length: NaN, weight: 1 }],
      orientation: '',
      angle: 0,
      spread: 0,
    });
  }
  function units(unit: string) {
    const scale = (n: number) => Number((n * (unit === 'um' ? 0.001 : 1000)).toPrecision(15));
    edit({
      unit,
      width: scale(draft.width),
      depth: scale(draft.depth),
      h: scale(draft.h),
      layers: draft.layers.map((a) => ({
        ...a,
        thickness: scale(a.thickness),
        marks: a.marks.map((v) => ({
          ...v,
          d: scale(v.d),
          length: scale(v.length),
        })),
      })),
    });
  }
  const locked = !!busy || !applied,
    pl = planes[plane],
    axis = 2 - plane;
  const head = (title: string) => <div className="mhead">{title}</div>;
  const cell = (key: string, v: string | number) => (
    <div>
      <small>{key}</small>
      <b>{v}</b>
    </div>
  );
  return (
    <div className="morph">
      <div className="mbar mtools">
        <Reader id={'S1.morphology'} />
        <b>S1　/　Morphology</b>
        <button className="primary" onClick={() => generate(draft)} disabled={!!busy}>
          Generate
        </button>
        <button
          disabled={!busy}
          onClick={() => {
            invalidate();
            say('Cancelled · geometry cleared');
          }}
        >
          Cancel
        </button>
        <button disabled={locked} onClick={() => study('seeds')}>
          Compare seeds
        </button>
        <button disabled={locked} onClick={() => study('resolution')}>
          Compare h / 2
        </button>
        <span className="spacer" />
        <small>Hypothetical geometry · temporary</small>
        {['freeze', 'freezeHydraulic'].map((action) => (
          <Transfer
            key={action}
            disabled={locked}
            label={action === 'freeze' ? 'Analyze diffusion' : 'Analyze hydraulic flow'}
            description={
              metrics
                ? 'Frozen voxel mask ' +
                  metrics.maskSHA256.slice(0, 16) +
                  ' · ' +
                  metrics.shape.join(' × ') +
                  ' cells at ' +
                  metrics.h +
                  ' µm. The preview mesh is excluded. Supply independent ' +
                  (action === 'freeze' ? 'tracer conditions.' : 'pressure and liquid inputs.')
                : 'Generate a mask first.'
            }
            apply={() =>
              run('Freezing S1', async (id) => {
                const s = await api<Frozen>('transport', {
                  action,
                  key: session.current,
                  maskSHA256: metrics!.maskSHA256,
                });
                if (epoch.current === id)
                  analyze({ ...s, hydraulic: action === 'freezeHydraulic' });
                else
                  api('transport', { action: 'cancel', key: s.key, payload: {} }).catch(() => {});
              })
            }
          />
        ))}
        <button disabled={locked} onClick={() => open('Downloads')}>
          Export geometry
        </button>
      </div>
      {error && <Feedback message={error} clear={() => fail('')} />}
      {busy && (
        <div className="mbar" role="status">
          <progress />
          {busy}…
        </div>
      )}
      <div className="workspace mbody">
        <aside style={{ width: left }} className="mleft">
          {tree}
          {head('Reference structures')}
          <fieldset disabled={!!busy}>
            {['Planar random', 'Aligned fibers', 'PET / PS bilayer', 'Nanofiber · 250 nm'].map(
              (n, i) => (
                <button className="mexample" key={n} onClick={() => example(i)}>
                  <svg width="33" height="24" viewBox="0 0 33 24" aria-hidden="true">
                    {[0, 1, 2, 3, 4, 5].map((j) => (
                      <line
                        key={j}
                        x1="3"
                        y1={4 + j * 3}
                        x2="30"
                        y2={
                          i === 0
                            ? [14, 3, 19, 22, 8, 13][j]
                            : i === 1
                              ? j * 3
                              : j < 3
                                ? j * 3
                                : 14 + (j - 2) * 3
                        }
                        stroke="currentColor"
                        strokeWidth="1.5"
                      />
                    ))}
                  </svg>
                  {n}
                </button>
              ),
            )}
          </fieldset>
          {head('Layers · bottom → top')}
          {draft.layers.map((item, i) => (
            <div key={i} className="mlayer">
              <input
                type="checkbox"
                aria-label={'Show layer ' + (i + 1)}
                disabled={locked}
                checked={visible[i] ?? true}
                onChange={() => lights(visible.map((v, j) => (i === j ? !v : v)))}
              />
              <button aria-pressed={i === index} onClick={() => select(i)}>
                <i
                  style={{
                    background: applied?.viewer.colors[i] || 'var(--edge)',
                  }}
                />
                {i + 1}　{item.label || 'Untitled'}
              </button>
            </div>
          ))}
          <div className="mrow">
            <button disabled={draft.layers.length >= 8 || !!busy} onClick={() => alter('add')}>
              + Layer
            </button>
            <button disabled={draft.layers.length < 2 || !!busy} onClick={() => alter('remove')}>
              Remove
            </button>
            <button disabled={draft.layers.length < 2 || !!busy} onClick={() => alter('reverse')}>
              Reverse
            </button>
          </div>
          <small>
            Visibility affects 3D only. Independent slab crops meet at plane interfaces.
          </small>
          {head('Copy applied assumptions')}
          {!cat.sources.length && (
            <p>Apply a compatible G1 mat or G2 stack first. No history required.</p>
          )}
          {cat.sources.map((a) => (
            <div key={a.id} className="msource">
              <Transfer
                disabled={!!busy}
                label={'Copy ' + a.studio + ' · layer ' + (a.index + 1)}
                apply={() => copy(a)}
                description={
                  'Source ' +
                  a.id.slice(0, 16) +
                  ' → slab ' +
                  (index + 1) +
                  '. ' +
                  Object.entries(a.values)
                    .map(
                      ([k, v]) =>
                        k +
                        ' ' +
                        f(Number(v)) +
                        (k === 'density' ? ' kg/m³' : k === 'thickness' ? ' µm' : ' fraction'),
                    )
                    .join(' · ') +
                  '. Supply independent dry marks and orientation.'
                }
              />
              <small>
                {Object.entries(a.values)
                  .map(([k, v]) =>
                    k === 'thickness'
                      ? f(Number(v)) + ' µm'
                      : k === 'density'
                        ? f(Number(v)) + ' kg/m³'
                        : 'ε ' + f(Number(v)),
                  )
                  .join(' · ')}
              </small>
            </div>
          ))}
          {!!cat.sources.length && (
            <p>
              Copy replaces selected assumptions. Specify dry marks and orientation independently.
            </p>
          )}
          {head('Geometry limits')}
          <p>
            ≤ 240 cells per axis
            <br />≤ 2 million cells
            <br />≤ 20,000 proposals
            <br />≤ 8 slabs · 25 s per job
          </p>
          <small>
            Virtual subdomains only. Choose explicit smaller dimensions if the grid exceeds limits.
          </small>
        </aside>
        <Split side="left" value={left} resize={lw} max={320} />
        <main className="mcenter">
          {applied && metrics ? (
            <>
              <Volume
                box={metrics}
                data={applied.viewer}
                visible={visible}
                plane={plane}
                slice={slices[plane]}
                cut={cut}
              />
              <div className="mbar">
                <b>Sections</b>
                <select
                  aria-label="Section plane"
                  value={plane}
                  onChange={(e) => orient(+e.target.value)}
                >
                  {planes.map((v, i) => (
                    <option value={i} key={v}>
                      {v}
                    </option>
                  ))}
                </select>
                <input
                  aria-label="Slice index"
                  type="range"
                  min={0}
                  max={metrics.shape[axis] - 1}
                  value={slices[plane]}
                  onChange={(e) => seek(slices.map((v, i) => (i === plane ? +e.target.value : v)))}
                />
                <code>
                  {slices[plane]} / {metrics.shape[axis] - 1}
                </code>
                <label>
                  <input
                    type="checkbox"
                    checked={cut}
                    onChange={(e) => overlay(e.target.checked)}
                  />{' '}
                  Plane
                </label>
                <button aria-pressed={large} onClick={() => expand(!large)}>
                  {large ? 'All slices' : 'Enlarge slice'}
                </button>
              </div>
              <div className={'mslices' + (large ? ' enlarged' : '')}>
                {planes.map(
                  (p, i) =>
                    (!large || plane === i) && (
                      <Slice
                        key={p}
                        box={metrics}
                        data={applied.viewer}
                        plane={i}
                        slice={slices[i]}
                        active={i === plane}
                        select={() => orient(i)}
                      />
                    ),
                )}
              </div>
            </>
          ) : (
            <div className="mblank">
              <b>{busy || 'Draft · no applied geometry'}</b>
              <p>
                {busy
                  ? 'Checking bounds and sampling…'
                  : 'Select Generate to calculate the current parameters.'}
              </p>
            </div>
          )}
        </main>
        <Split side="right" value={right} resize={rw} max={410} />
        <aside className="mright" style={{ width: right }}>
          <fieldset disabled={!!busy}>
            {head('Virtual domain')}
            {dry && t.source === dry.id && (
              <p className="conditional">
                S3 · Hypothetical diameter only. Enter pitch, target void, axis length and
                orientation. Changing diameter or adding a mark detaches the source.
              </p>
            )}
            <label className="mchoice">
              Length units
              <select
                aria-label="Length units"
                value={draft.unit}
                onChange={(e) => units(e.target.value)}
              >
                <option value="um">µm</option>
                <option value="nm">nm</option>
              </select>
            </label>
            <Num label="Width X" unit={u} value={draft.width} edit={(width) => edit({ width })} />
            <Num label="Depth Y" unit={u} value={draft.depth} edit={(depth) => edit({ depth })} />
            <Num label="Voxel pitch h" unit={u} value={draft.h} edit={(h) => edit({ h })} />
            <GridHint q={draft} />
            <Num label="Seed" unit="PCG64" value={draft.seed} edit={(seed) => edit({ seed })} />
            <label>
              <input
                type="checkbox"
                checked={draft.connect}
                onChange={(e) => edit({ connect: e.target.checked })}
              />{' '}
              6-face void connectivity
            </label>
            {head('Slab ' + (index + 1) + ' · independent inputs')}
            <label className="mchoice">
              Label
              <input
                maxLength={24}
                value={t.label}
                onChange={(e) => layer({ label: e.target.value })}
              />
            </label>
            {t.source && (
              <small title={t.source}>
                {t.source === dry?.id ? 'S3 · conditional dry diameter' : 'Copied'} ·{' '}
                {t.source.slice(0, 12)}　
                <button onClick={() => layer({ source: null })}>Detach</button>
              </small>
            )}
            <Num
              label="Thickness Z"
              unit={u}
              value={t.thickness}
              edit={(thickness) => layer({ thickness })}
            />
            <label className="mchoice">
              Specify
              <select
                aria-label="Occupancy mode"
                value={t.mode}
                onChange={(e) => layer({ mode: e.target.value, value: NaN })}
              >
                <option value="void">Target void</option>
                <option value="intensity">Intensity</option>
              </select>
            </label>
            <Num
              label={t.mode === 'void' ? 'Void ε' : 'Intensity λ'}
              value={t.value}
              unit={t.mode === 'void' ? 'fraction' : 'µm⁻³'}
              edit={(value) => layer({ value })}
            />
            <Num
              label="Density (opt.)"
              unit="kg/m³"
              value={t.density}
              edit={(v) => layer({ density: Number.isNaN(v) ? null : v })}
            />
            {head('Dry fiber marks · joint law')}
            {t.marks.map((mark, i) => {
              const patch = (v: Partial<Mark>) =>
                layer({
                  marks: t.marks.map((item, j) => (i === j ? { ...item, ...v } : item)),
                });
              return (
                <div key={i} className="mmark">
                  <Num label="Diameter" value={mark.d} edit={(d) => patch({ d })} unit={u} />
                  <Num
                    label="Axis length"
                    value={mark.length}
                    edit={(length) => patch({ length })}
                    unit={u}
                  />
                  {t.marks.length > 1 && (
                    <>
                      <Num
                        label="Weight"
                        value={mark.weight}
                        edit={(weight) => patch({ weight })}
                        unit="fraction"
                      />
                      <button
                        onClick={() => {
                          const a = t.marks.filter((_, j) => i !== j);
                          layer({
                            marks: a.length === 1 ? [{ ...a[0], weight: 1 }] : a,
                          });
                        }}
                      >
                        Remove pair
                      </button>
                    </>
                  )}
                </div>
              );
            })}
            <button
              disabled={t.marks.length >= 4}
              onClick={() =>
                layer({
                  marks: [...t.marks, { d: NaN, length: NaN, weight: NaN }],
                })
              }
            >
              + Joint pair
            </button>
            <small>　{t.marks.length > 1 ? 'Weights must sum to 1' : 'Fixed mark · d ≥ 2h'}</small>
            {head('Axial orientation')}
            <label className="mchoice">
              Distribution
              <select
                aria-label="Orientation"
                value={t.orientation}
                onChange={(e) => layer({ orientation: e.target.value, angle: 0, spread: 0 })}
              >
                <option disabled value="">
                  Choose…
                </option>
                <option value="planar">Uniform in XY</option>
                <option value="aligned">Preferred in XY</option>
                <option value="isotropic">Isotropic 3D</option>
              </select>
            </label>
            {t.orientation === 'aligned' && (
              <>
                <Num label="Axis" value={t.angle} edit={(angle) => layer({ angle })} unit="deg" />
                <Num
                  label="Half-spread"
                  value={t.spread}
                  edit={(spread) => layer({ spread })}
                  unit="deg"
                />
              </>
            )}
            <small>
              Material labels imply no physical properties. Length excludes hemispherical caps.
            </small>
          </fieldset>
        </aside>
      </div>

      <Split side="output" value={bottom} resize={bh} max={Math.max(140, innerHeight * 0.48)} />
      <section className="mresults" style={{ height: bottom }}>
        <div className="mbar">
          {['Statistics', 'Orientation', 'Connectivity', 'Comparison', 'Downloads', 'Method'].map(
            (k) => (
              <button key={k} aria-pressed={page === k} onClick={() => open(k)}>
                {k}
              </button>
            ),
          )}
          <span className="spacer" />
          {metrics && <code>{metrics.dimensions.map(f).join(' × ')} µm</code>}
        </div>
        <div className="mout">
          {page === 'Method' ? (
            <>
              <b>Stationary Poisson Boolean reference · 1.0</b>　v = πr²ℓ + 4πr³/3　·　ε = exp(−λ
              E[v])
              <p>
                Uniform Poisson centers in a box padded on every side by max(ℓ/2 + r). Independently
                crop each slab. Penetrations merge. Voxel centers inside or on a capsule count once.
                No periodic wrap, seed retry or density fitting. Planar azimuth is axial, aligned
                spread is uniform, isotropic sampling uses uniform direction cosine.
              </p>
              <p>
                Drag to orbit, Shift-drag to pan and scroll to zoom. Arrow keys, Shift-arrows, +, −
                and Home work in the viewport. The amber plane is a location guide. Sections show
                full occupancy, right and up along the named positive axes. The 3D renderer samples
                faces only above 300,000. No transport or performance inference.
              </p>
            </>
          ) : !metrics || !applied || !selected ? (
            <p>
              Generate a structure to inspect its results. Previous metrics and exports are cleared
              on edit.
            </p>
          ) : page === 'Statistics' ? (
            <div className="mstats">
              <div>
                <div className="mvalues">
                  {cell('Expected void', f(metrics.target))}
                  {cell('Realized void', f(metrics.void))}
                  {cell('Solid µm³', f(metrics.solidVolume))}
                  {cell('Void µm³', f(metrics.voidVolume))}
                  {cell('Seed', draft.seed)}
                </div>
                <table>
                  <thead>
                    <tr>
                      {[
                        'Slab',
                        'Z µm',
                        'ε target',
                        'ε grid',
                        'λ µm⁻³',
                        'Proposed',
                        'Intersect',
                        'Clipped',
                        'Hit cells¹',
                        'Length² µm',
                        'Mass kg',
                      ].map((s) => (
                        <th key={s}>{s}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.layers.map((a, i) => (
                      <tr key={i}>
                        <td>
                          {i + 1} {a.label}
                        </td>
                        <td>{f(a.thickness)}</td>
                        <td>{f(a.target)}</td>
                        <td>
                          {f(a.void)} {a.state !== 'mixed' && a.state}
                        </td>
                        <td>{f(a.rate)}</td>
                        <td>{a.proposed}</td>
                        <td>{a.intersecting}</td>
                        <td>{a.cutGrains}</td>
                        <td>{a.voxelHits}</td>
                        <td>{f(a.clippedLength)}</td>
                        <td>{f(a.mass?.kg)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <small>
                  ¹ Grains hitting ≥1 cell center. ² Sum of clipped axes. Mass uses declared density
                  and union volume only. Target is an expectation.
                </small>
              </div>
              <Graph
                data={metrics.depthVoid}
                title="Void fraction by depth"
                axis={'Z · bottom → ' + f(metrics.dimensions[2]) + ' µm'}
              />
            </div>
          ) : page === 'Orientation' ? (
            <div className="mstats">
              <div className="mtensor">
                <div>
                  <b>{selected.label} · T = mean(uuᵀ)</b>
                  {selected.orientationSample.tensor ? (
                    <table>
                      <tbody>
                        {selected.orientationSample.tensor.map((row, i) => (
                          <tr key={i}>
                            {row.map((v, j) => (
                              <td key={j}>{f(v)}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <p>No sampled axes</p>
                  )}
                  <small>XYZ · equal weights on all proposals</small>
                </div>
                <div>
                  <b>Joint marks · µm</b>
                  <table>
                    <thead>
                      <tr>
                        <th>d</th>
                        <th>ℓ</th>
                        <th>Weight</th>
                        <th>Proposed</th>
                        <th>Intersect</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selected.realizedMarks.map((m, i) => (
                        <tr key={i}>
                          <td>{f(m.d)}</td>
                          <td>{f(m.length)}</td>
                          <td>{f(m.weight)}</td>
                          <td>{m.proposed}</td>
                          <td>{m.intersecting}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <small>Intersection can bias the mark distribution.</small>
                </div>
              </div>
              <Graph
                bars
                data={selected.orientationSample.histogram}
                title="Proposed axial azimuth"
                axis="XY projection · 0–180° · 15° bins"
              />
            </div>
          ) : page === 'Connectivity' ? (
            metrics.connectivity ? (
              <>
                <div className="mvalues">
                  {cell('Void components', metrics.connectivity.components)}
                  {cell('Largest · cells', metrics.connectivity.largest)}
                  {cell('Void cells', metrics.connectivity.denominatorVoid)}
                  {['X', 'Y', 'Z'].map((k, i) => (
                    <div key={k}>
                      <small>Spanning {k} / void</small>
                      <b>{f(metrics.connectivity?.fractionXYZ?.[i])}</b>
                    </div>
                  ))}
                </div>
                <p>
                  Fraction of all void cells belonging to components touching both opposing faces.
                  Six shared-face neighbors within the full ROI, no exterior. Grid-dependent
                  geometry only. No permeability, hydraulic accessibility or directional transport
                  inference.
                </p>
              </>
            ) : (
              <p>
                Enable 6-face void connectivity and generate again. Diagonal contacts are excluded.
              </p>
            )
          ) : page === 'Comparison' ? (
            comp ? (
              <>
                <b>
                  {comp.kind === 'resolution'
                    ? 'Identical capsule set · Δ void (fine − base) ' + f(comp.delta)
                    : 'Five realizations · mean ' +
                      f(comp.mean) +
                      ' · sample SD ' +
                      f(comp.sd) +
                      ' · range ' +
                      f(comp.minimum) +
                      ' – ' +
                      f(comp.maximum)}
                </b>
                <table>
                  <thead>
                    <tr>
                      <th>Seed</th>
                      <th>h µm</th>
                      <th>Void</th>
                      <th>Per layer</th>
                      <th>Void components</th>
                      <th>Spanning / void · XYZ</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comp.rows.map((v, i) => (
                      <tr key={i}>
                        <td>{v.seed}</td>
                        <td>{f(v.h)}</td>
                        <td>{f(v.void)}</td>
                        <td>{v.layerVoid.map(f).join(' / ')}</td>
                        <td>{v.connectivity?.components ?? '—'}</td>
                        <td>{v.connectivity?.fractionXYZ?.map(f).join(' / ') || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <small>
                  Descriptive only. No confidence interval, convergence or representative-volume
                  claim. The viewport retains the base mask.
                </small>
              </>
            ) : (
              <p>
                Compare seeds for a five-realization summary or compare h / 2 for one frozen
                geometry.
              </p>
            )
          ) : (
            <>
              <div className="mrow">
                {['json', 'csv', 'svg', 'zip'].map((v, i) => (
                  <button key={v} disabled={locked} onClick={() => save(v)}>
                    {['Manifest JSON', 'Layers CSV', pl + ' slice SVG', 'Geometry ZIP'][i]}
                  </button>
                ))}
              </div>
              <p>
                ZIP includes the mask, layer labels, metrics, seed and central sections. SVG uses
                the selected index. All exports cover the full stack, including hidden slabs. Save
                outside the app.
              </p>
              <code>SHA-256 · solid.bits · {metrics.maskSHA256}</code>
            </>
          )}
        </div>
      </section>
      <footer>
        <span>Simulation · Poisson capsules 1.0</span>
        <span role="status">
          {note ||
            (applied
              ? 'Applied · ' + applied.elapsedMs + ' ms · ' + metrics?.solidCells + ' solid cells'
              : 'Draft')}
        </span>
        <span>Synthetic only · no transport prediction</span>
      </footer>
    </div>
  );
}
