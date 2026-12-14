import { Catalog, Field, Inputs, Mode, Output, display, human } from './domain';
import { Editor } from './Editor';
import { reading } from './ProcessDrawing';
import { labels } from './Scenario';

export type Layer = {
  kind: 'manual' | 'g1';
  mat: string;
  up: 'A' | 'B';
  label: string;
  digest?: string;
  evidence?: Inputs;
};
export type Case = {
  id: string;
  model: string;
  target: string;
  face: string;
  condition: string;
  parent: string;
  inputs: Inputs;
  context: Inputs;
};
export type Design = {
  id: string;
  version: string;
  revision: number;
  mode: Mode;
  synthetic: true;
  layers: Layer[];
  cases: Case[];
};
export type Source = {
  digest: string;
  sha256: string;
  handoff: {
    workflow: string;
    mat: string;
    lot: string;
    batch: string;
    run: string;
    scenario: string;
    revision: number;
    mode: string;
    evidence: Record<string, { entry: Inputs[string] | null }>;
    records: Record<string, { output: Output; run_id: string; science_sha256: string }>;
  };
};
export type Library = Record<string, Source>;
export type Profile = {
  draft: Design;
  examples: Case[];
  samples: Source[];
  manual: Record<string, Field>;
  prior: boolean;
};
export type Row = {
  uid: string;
  digest: string;
  created: string;
  material: string;
  mat: string;
  corrupt?: boolean;
};
export const id = () => crypto.randomUUID().slice(0, 8);
export function raw(l: Layer, s: Library): Inputs {
  if (l.evidence) return l.evidence;
  return Object.fromEntries(
    Object.entries(s[l.digest!].handoff.evidence)
      .filter(([, v]) => v.entry)
      .map(([k, v]) => [k, v.entry!]),
  );
}
export const name = (l: Layer, s: Library) => reading(raw(l, s), 'material');
export const opposite = (x: 'A' | 'B') => (x === 'A' ? 'B' : 'A');
export const brief = (x: string, n = 16) => (x.length > n ? x.slice(0, n - 1) + '…' : x);
const ink = (label: string) =>
  /^r?pet$/i.test(label) ? 'var(--pet)' : /^r?ps$/i.test(label) ? 'var(--ps)' : 'var(--blue)';
export function StackDrawing({
  d,
  s,
  pick,
  index,
  move,
  flip,
}: {
  d: Design;
  s: Library;
  pick: (i: number) => void;
  index: number;
  move: (from: number, to: number) => void;
  flip: () => void;
}) {
  const n = d.layers.length,
    step = n < 3 ? 102 : 73,
    height = Math.max(290, 101 + step * n);
  return (
    <>
      <div className="drawing lamina">
        <div className="sheetTop">
          <span>G2 / LAYOUT　·　R{d.revision}</span>
          <span>CONCEPTUAL　/　NTS</span>
        </div>
        {n ? (
          <svg
            role="group"
            aria-label="Select a layer in the exploded stack"
            viewBox={'0 0 700 ' + height}
          >
            <defs>
              {['pet', 'ps', 'other'].map((k, i) => (
                <pattern
                  key={k}
                  id={'weave' + k}
                  width="12"
                  height="12"
                  patternUnits="userSpaceOnUse"
                  patternTransform={'rotate(' + (i === 1 ? 35 : -35) + ')'}
                >
                  <path d="M0 0V12" stroke={ink(k)} strokeWidth={i === 1 ? 4 : 2} opacity=".65" />
                </pattern>
              ))}
            </defs>
            <g className="hair">
              <path
                d={
                  'M113 79v' +
                  (step * (n - 1) + 29) +
                  'M328 79v' +
                  (step * (n - 1) + 29) +
                  'M404 45v' +
                  (step * (n - 1) + 29)
                }
                strokeDasharray="6 5"
              />
              <path d="M254 14v23m-6-6 6 6 6-6M474 23h177M474 26v-6m177 6v-6" />
              <text x="108" y="24">
                EXPOSED · TOP
              </text>
              <text x="563" y="47" textAnchor="middle">
                Section A–A
              </text>
            </g>
            {d.layers.map((l, i) => {
              const y = 45 + i * step,
                m = name(l, s),
                color = ink(m),
                active = i === index,
                fill =
                  'url(#weave' +
                  (color === ink('ps') ? 'ps' : color === ink('pet') ? 'pet' : 'other') +
                  ')';
              return (
                <g
                  key={l.mat}
                  className="plate"
                  tabIndex={0}
                  role="button"
                  aria-label={'Select layer ' + (i + 1) + ' ' + l.label}
                  aria-pressed={active}
                  onClick={() => pick(i)}
                  onKeyDown={(e) => {
                    if (['Enter', ' '].includes(e.key)) {
                      e.preventDefault();
                      pick(i);
                    }
                  }}
                >
                  <g transform={'translate(0 ' + y + ')'}>
                    <path d="M113 34l76-34h215l-76 34z" fill="var(--drawing)" />
                    <path
                      d="M113 34l76-34h215l-76 34z"
                      fill={fill}
                      strokeWidth={active ? 3 : 1.5}
                    />
                    <path d="M113 34h215v20H113ZM328 34l76-34v20l-76 34Z" fill="var(--drawing)" />
                    <path
                      d="M113 34h215v20H113ZM328 34l76-34v20l-76 34Z"
                      fill={color}
                      fillOpacity={active ? 0.56 : 0.19}
                      strokeWidth={active ? 3 : 1.5}
                    />
                    <path
                      className="hair"
                      d="M28 26h49l35 17m-8 1 8-1-4-7M414 4h13v46h-13M427 27h20"
                    />
                    <text x="25" y="18">
                      {'L0' + (i + 1)}
                    </text>
                    <text x="124" y="49">
                      {brief(m)} · {l.up} up
                    </text>
                    <text x="455" y="32">
                      {brief(reading(raw(l, s), 'thickness'), 12)}
                    </text>
                  </g>
                  <g transform={'translate(563 ' + (height / 2 + (i - n / 2) * 24) + ')'}>
                    <rect
                      width="110"
                      height="24"
                      fill={color}
                      fillOpacity={active ? 0.6 : 0.17}
                      strokeWidth={active ? 3 : 1.4}
                    />
                    <text x="55" y="17" textAnchor="middle">
                      {'L0' + (i + 1) + ' · ' + brief(m, 6)}
                    </text>
                  </g>
                </g>
              );
            })}
            <path className="hair" d={'M113 ' + (height - 38) + 'h215m-215-6v12m215-12v12'} />
            <text x="220" y={height - 14} textAnchor="middle">
              BOTTOM · {opposite(d.layers[n - 1].up)} face
            </text>
            <text x="666" y={height - 14} textAnchor="end">
              Envelope inputs · separate
            </text>
          </svg>
        ) : (
          <p className="noStack">
            Start with a manual layer, a saved G1 mat or the PS / PET example.
          </p>
        )}
        <div className="sheetNote">
          Exaggerated thickness · illustrative section · no solved microstructure or bonding
        </div>
      </div>
      <div className="actions">
        <button disabled={!n} onClick={flip}>
          ⇅ Reverse stack
        </button>
        <button disabled={index <= 0} onClick={() => move(index, index - 1)}>
          ↑ Move up
        </button>
        <button disabled={!n || index >= n - 1} onClick={() => move(index, index + 1)}>
          ↓ Move down
        </button>
        <span className="spacer" />
        <small>{n} / 8 layers</small>
      </div>
      <div className="scroll gResults">
        <table aria-label="Layer order">
          <thead>
            <tr>
              {['Position', 'Layer', 'Up / down', 'Envelope input', 'Source'].map((v) => (
                <th key={v}>{v}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.layers.map((l, i) => (
              <tr key={l.mat} className={index === i ? 'picked' : ''}>
                <td>
                  <button onClick={() => pick(i)}>
                    {i + 1} · {i === 0 ? 'Top' : i === n - 1 ? 'Bottom' : 'Internal'}
                  </button>
                </td>
                <td>{l.label}</td>
                <td>
                  {l.up} / {opposite(l.up)}
                </td>
                <td>{reading(raw(l, s), 'thickness')}</td>
                <td>{l.digest ? 'G1 · ' + l.digest.slice(0, 9) : 'Manual'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Layer values are independent evidence candidates. No stack totals, composite properties or
        transport follow from this arrangement.
      </p>
    </>
  );
}

export function Evidence({ l, s, select }: { l: Layer; s: Library; select: (m: string) => void }) {
  const e = raw(l, s),
    src = l.digest ? s[l.digest] : undefined,
    h = src?.handoff;
  return (
    <>
      <h2>
        {l.label} · {name(l, s)}
      </h2>
      <p>
        {l.mat} · {l.up} up / {opposite(l.up)} down ·{' '}
        {h ? 'Frozen G1 handoff 1.0.0' : 'Manual scenario layer'}
      </p>
      {h && (
        <p>
          {h.scenario} · r{h.revision} · {h.lot} / {h.batch} / {h.run}
        </p>
      )}
      <div className="strip">Original evidence · supplied does not establish measurement</div>
      <div className="scroll gResults">
        <table>
          <thead>
            <tr>
              {['Property', 'Candidate', 'Origin', 'Verification', 'Source'].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(e).map(([k, v]) => (
              <tr key={k}>
                <td>{labels[k] || human(k)}</td>
                <td>{reading(e, k)}</td>
                <td>{human(v.origin || 'assumed')}</td>
                <td>{human(v.verification || 'provisional')}</td>
                <td>{v.source || 'Draft'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {h && (
        <>
          <h3>G1 · Derived outcomes</h3>
          <div className="scroll gResults">
            <table>
              <thead>
                <tr>
                  {['Model', 'Value', 'Availability', 'Support', 'Class'].map((x) => (
                    <th key={x}>{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {Object.entries(h.records).map(([m, r]) => (
                  <tr key={m}>
                    <td>
                      <button onClick={() => select(m)}>{m}</button>
                    </td>
                    <td>{display(r.output)}</td>
                    <td>{human(r.output.availability)}</td>
                    <td>{human(r.output.support)}</td>
                    <td>{human(r.output.evidence_class)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Predicted mass and net readings remain distinct. M07.thickness is inverse geometry. Void
            fraction cannot determine throat size.
          </p>
          <p>Workflow · {h.workflow}</p>
          <code>{src.digest}</code>
        </>
      )}
      <details>
        <summary>Original units, methods, ancestry and full source evidence</summary>
        <pre>{JSON.stringify(src || e, null, 2)}</pre>
      </details>
    </>
  );
}

export function LayerControls({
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
}: {
  profile: Profile;
  pick: (i: number) => void;
  d: Design;
  s: Library;
  index: number;
  add: (l: Layer) => void;
  update: (l?: Layer) => void;
  cat: Catalog;
  load: (origin: string) => void;
  rows?: Row[];
  source: string;
  select: (r: Row) => void;
  busy: boolean;
}) {
  const l = d.layers[index],
    disabled = busy || d.layers.length >= 8;
  return (
    <div className="scenario">
      <div className="pad">
        <strong>Add layer</strong>
        <div className="actions">
          {profile.samples.map((x) => (
            <button
              key={x.digest}
              disabled={disabled || d.layers.some((v) => v.mat === x.handoff.mat)}
              onClick={() => add(profile.draft.layers.find((v) => v.digest === x.digest)!)}
            >
              + {x.handoff.evidence.material.entry!.value as string}
            </button>
          ))}
          <button
            disabled={disabled}
            onClick={() => {
              const mat = 'SYN-manual-' + id();
              add({
                mat,
                kind: 'manual',
                label: 'Layer ' + (d.layers.length + 1),
                up: 'A',
                evidence: {
                  material: {
                    value: '',
                    source: mat,
                    origin: 'assumed',
                    verification: 'provisional',
                  },
                },
              });
            }}
          >
            + Manual
          </button>
        </div>
        <small>PS and PET are hypothetical G1 mats.</small>
        <div className="actions">
          {profile.prior && (
            <button disabled={disabled} onClick={() => load('prior')}>
              Browse G1
            </button>
          )}
          <button disabled={disabled} onClick={() => load('local')}>
            Local workflows
          </button>
        </div>
        {rows && (
          <div className="g2sources">
            <b>{source === 'prior' ? 'Phase 03A · read only' : 'G1 in this workspace'}</b>
            {rows.length === 0 && <p>No matching saved G1 workflows.</p>}
            {rows.map((r) => (
              <button
                title={r.uid}
                disabled={r.corrupt || disabled || d.layers.some((v) => v.mat === r.mat)}
                key={r.uid}
                onClick={() => select(r)}
              >
                {r.corrupt
                  ? 'Rejected · ' + r.uid.slice(0, 8)
                  : (r.material || 'Unspecified') + ' · ' + r.digest.slice(0, 8)}
              </button>
            ))}
          </div>
        )}
      </div>
      {l && (
        <>
          <div className="strip">
            Layer {index + 1} · {l.kind === 'manual' ? 'Manual' : 'G1 · frozen'}
          </div>
          <div className="pad">
            <label>
              Selected layer
              <select value={index} onChange={(e) => pick(+e.target.value)}>
                {d.layers.map((a, i) => (
                  <option key={a.mat} value={i}>
                    {i + 1} · {a.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Display label
              <input
                maxLength={40}
                value={l.label}
                onChange={(e) => update({ ...l, label: e.target.value })}
              />
            </label>
            <label>
              Upward face
              <select value={l.up} onChange={() => update({ ...l, up: opposite(l.up) })}>
                <option value="A">A up / B down</option>
                <option value="B">B up / A down</option>
              </select>
            </label>
            <small>
              {name(l, s)} · face {l.up} up
            </small>
            <div className="actions">
              <button onClick={() => update({ ...l, up: opposite(l.up) })}>Flip layer</button>
              <button onClick={() => update()}>Remove layer</button>
            </div>
          </div>
          {l.evidence ? (
            <Editor
              cat={cat}
              page={{ ...cat.pages['M07.basis'], fields: profile.manual }}
              studio={{ labels, times: [], errors: {} }}
              inputs={l.evidence}
              change={(evidence) => update({ ...l, evidence })}
            />
          ) : (
            <div className="pad">
              <b>Source fingerprint</b>
              <p>
                <code>{l.digest}</code>
              </p>
              <small>See Layer Evidence for the six model records and supplied quantities.</small>
            </div>
          )}
        </>
      )}
    </div>
  );
}
