import { useEffect, useState } from 'react';
import { Catalog, Inputs, Output, Snapshot, display, human } from './domain';
import { Case, Design, id, Library } from './Layers';
import { Editor } from './Editor';
import { models, TestDrawing } from './TestDrawing';
import { Axes, defaults, evaluateSeries, Exploration, Series } from './Exploration';
export type Applied = {
  uid: string;
  created: string;
  digest: string;
  scenario: Design;
  sources: Library;
  records: Record<string, Snapshot>;
  axes: Record<string, Axes>;
  blocked: Record<string, string>;
};
const labels: Record<string, string> = {
  throat_radius: 'Connected throat radius',
  throat_diameter: 'Connected throat diameter',
  wall_angle: 'Advancing wall angle · through liquid',
  apparent_angle: 'Apparent mat angle · context only',
  surface_tension: 'Invading liquid tension',
  head: 'Static head',
  datum: 'Zero reference',
  gravity: 'Gravitational acceleration',
  last_no: 'Last no-entry head',
  first_yes: 'First entry head',
  resolution: 'Head resolution',
  dwell: 'Dwell per step',
  ramp_complete: 'Complete ramp without entry',
  ps_mat: 'PS-up · parent mat',
  pet_mat: 'PET-up · parent mat',
  ps_coupon: 'PS-up · coupon ID',
  pet_coupon: 'PET-up · coupon ID',
  ps_time: 'PS-up · receiving time',
  pet_time: 'PET-up · receiving time',
  ps_status: 'PS-up · arrival',
  pet_status: 'PET-up · arrival',
  window: 'Common observation window',
  full_window: 'Full exposure through censoring',
  matched_protocol: 'Matched protocol',
  fresh_siblings: 'Two distinct, fresh sibling coupons',
  controls_valid: 'Valid controls',
  dose: 'Dose · include unit',
  aperture: 'Aperture · include unit',
  edge_seal: 'Edge sealing',
  gravity_direction: 'Gravity direction',
  receiving_face: 'Receiving-face definition',
  protocol: 'Protocol description',
};
export const stageFor = (m: string) => [2, 3, 3, 4][models.indexOf(m)];
export const group = (i: number) => models.filter((m) => stageFor(m) === i);
export function newCase(m: string, cat: Catalog): Case {
  return {
    id: 'C-' + id(),
    model: m,
    condition: cat.pages[m].title,
    target: 'stack',
    face: m === models[3] ? 'both' : 'top',
    inputs: {},
    context: {},
    parent: '',
  };
}
export function CaseControls({
  c,
  d,
  cat,
  stage,
  add,
  change,
  choose,
}: {
  c?: Case;
  d: Design;
  cat: Catalog;
  stage: number;
  add: (v: Case) => void;
  change: (v?: Case) => void;
  choose: (id: string) => void;
}) {
  const pair = c?.model === models[3],
    page = c && cat.pages[c.model];
  const ordered =
    c && page
      ? {
          ...page,
          fields: Object.fromEntries(
            (
              {
                'M11.entry':
                  'throat_radius throat_diameter wall_angle surface_tension apparent_angle',
                'M11.head': 'head liquid_density gravity datum',
                'M11.ramp':
                  'last_no first_yes ramp_complete dwell resolution liquid_density gravity datum',
                'M13.delta':
                  'window ps_status ps_time pet_status pet_time fresh_siblings full_window controls_valid matched_protocol',
              } as Record<string, string>
            )[c.model]
              .split(' ')
              .filter(
                (k) =>
                  !k.endsWith('_time') ||
                  c.inputs[k.replace('_time', '_status')]?.value === 'event',
              )
              .map((k) => [k, page.fields[k]]),
          ),
        }
      : page;
  function patch(part: Partial<Case>) {
    change({ ...c!, ...part });
  }
  const studio = { labels, times: [], errors: {} };
  return (
    <div className="scenario">
      <div className="pad">
        <strong>Conditions · {d.cases.length}/12</strong>
        <div className="actions">
          {group(stage).map((m) => (
            <button key={m} disabled={d.cases.length >= 12} onClick={() => add(newCase(m, cat))}>
              +{' '}
              {
                (
                  {
                    'M11.entry': 'Throat',
                    'M11.head': 'Static head',
                    'M11.ramp': 'Pressure ramp',
                    'M13.delta': 'Directional pair',
                  } as Record<string, string>
                )[m]
              }
            </button>
          ))}
        </div>
        {c && (
          <>
            <label>
              Active case
              <select value={c.id} onChange={(e) => choose(e.target.value)}>
                {d.cases
                  .filter((v) => stageFor(v.model) === stage)
                  .map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.condition} · {v.id.slice(-4)}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Test condition
              <input
                maxLength={60}
                value={c.condition}
                onChange={(e) => patch({ condition: e.target.value })}
              />
            </label>
            {!pair ? (
              <>
                <label>
                  Association
                  <select
                    value={c.target}
                    onChange={(e) =>
                      patch({
                        target: e.target.value,
                        face: e.target.value === 'stack' ? 'top' : 'A',
                      })
                    }
                  >
                    <option value="stack">Whole stack</option>
                    {d.layers.map((l, i) => (
                      <option key={l.mat} value={l.mat}>
                        {i + 1} · {l.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Face
                  <select value={c.face} onChange={(e) => patch({ face: e.target.value })}>
                    {(c.target === 'stack' ? ['top', 'bottom'] : ['A', 'B']).map((f) => (
                      <option key={f}>{f}</option>
                    ))}
                  </select>
                </label>
              </>
            ) : (
              <>
                <label className="assume">
                  <input
                    type="checkbox"
                    checked={!!c.parent}
                    onChange={(e) => {
                      if (c.parent && !confirm('Clear paired conditions?')) return;
                      patch({
                        parent: e.target.checked ? 'SYN-' + id() : '',
                        inputs: {},
                        context: {},
                      });
                    }}
                  />
                  Assume one hypothetical parent for PS-up and PET-up
                </label>
              </>
            )}
            <button
              onClick={() => {
                if (confirm('Remove this analysis case?')) change();
              }}
            >
              Remove case
            </button>
          </>
        )}
      </div>
      {page &&
        c &&
        (!pair ||
          (/^SYN-[A-Za-z0-9_-]{1,48}$/.test(c.parent) &&
            ![d.id, ...d.layers.map((l) => l.mat)].includes(c.parent))) && (
          <>
            <div className="strip">{c.model} · independent inputs</div>
            <p>
              {pair
                ? 'Use fresh sibling coupons. Omit the time for censored exposures.'
                : c.model === models[0]
                  ? 'Ideal vented circular throat · use one radius or diameter. Negative entry pressure retains its sign.'
                  : 'Specify the zero level. No default gravity or density.'}{' '}
              Leave unknowns blank.
            </p>
            <Editor
              key={c.id}
              {...{ cat, page: ordered!, studio }}
              inputs={c.inputs}
              change={(inputs) => {
                for (const p of ['ps', 'pet'])
                  if (inputs[p + '_status']?.value !== 'event') delete inputs[p + '_time'];
                patch({ inputs });
              }}
            />
            {pair && (
              <details className="gGroup">
                <summary>Optional protocol conditions</summary>
                <Editor
                  {...{ cat, studio }}
                  page={{
                    ...page,
                    fields: Object.fromEntries(
                      [
                        'dose',
                        'aperture',
                        'edge_seal',
                        'gravity_direction',
                        'receiving_face',
                        'protocol',
                      ].map((k) => [k, { optional: true }]),
                    ),
                  }}
                  inputs={c.context}
                  change={(context) => patch({ context })}
                />
              </details>
            )}
          </>
        )}
    </div>
  );
}
export function ResultGrid({ w, inspect }: { w?: Applied; inspect: (c: Case) => void }) {
  return !w ? (
    <p>Apply to evaluate independent cases.</p>
  ) : !w.scenario.cases.length ? (
    <p>
      No tests requested. The layer assembly alone supplies no pressure or transport measurement.
    </p>
  ) : (
    <div className="scroll gResults">
      <table aria-label="Applied membrane results">
        <thead>
          <tr>
            {['Case / model', 'Value or bound', 'Association', 'Availability', 'Evidence'].map(
              (k) => (
                <th key={k}>{k}</th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {w.scenario.cases.map((c) => {
            const o = w.records[c.id]?.calculation.outputs[c.model];
            return (
              <tr key={c.id}>
                <td>
                  <button onClick={() => inspect(c)}>
                    {c.model} · {c.condition}
                  </button>
                  <br />
                  <small>{c.id}</small>
                </td>
                <td>
                  <b>{o ? display(o) : '—'}</b>
                </td>
                <td>
                  {w.scenario.layers.find((l) => l.mat === c.target)?.label || 'Stack'} · {c.face}
                </td>
                <td className={o?.availability === 'available' ? 'ok' : 'caution'}>
                  {o ? human(o.availability) : 'G2 blocked'}
                  <br />
                  {o?.reason ? human(o.reason) : w.blocked[c.id]}
                </td>
                <td>
                  {o && (
                    <>
                      {human(o.evidence_class)}
                      <br />
                      <small>
                        {human(o.support)} · {human(o.calibration)}
                      </small>
                    </>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
function Sweep({
  r,
  axes,
  dark,
  invert,
}: {
  r: Snapshot;
  axes: Axes;
  dark: boolean;
  invert: () => void;
}) {
  const [range, set] = useState(() => defaults(axes)),
    [series, show] = useState<Series>(),
    [busy, loading] = useState(false),
    [error, fail] = useState('');
  async function run() {
    loading(true);
    fail('');
    try {
      show(await evaluateSeries(r, range));
    } catch (e) {
      fail(String(e));
    } finally {
      loading(false);
    }
  }
  useEffect(() => {
    run();
  }, []);
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <Exploration
        {...{ axes, range, series, busy, dark }}
        scan={run}
        light={invert}
        update={(v) => {
          set(v);
          show(undefined);
        }}
      />
    </>
  );
}
export function Analysis({
  c,
  d,
  w,
  choose,
  stage,
  dark,
  invert,
  inspect,
}: {
  c?: Case;
  d: Design;
  w?: Applied;
  choose: (id: string) => void;
  stage: number;
  dark: boolean;
  invert: () => void;
  inspect: (c: Case) => void;
}) {
  if (!c) return <p>Add a case in the Inspector to enter independent observations.</p>;
  const r = w?.records[c.id],
    o = r?.calculation.outputs[c.model],
    axes = w?.axes[c.id],
    why =
      c.model === 'M13.delta' && !c.parent && w
        ? 'Choose a common hypothetical parent and enter paired conditions.'
        : w?.blocked[c.id] || o?.reason;
  return (
    <>
      <div className="actions">
        {d.cases
          .filter((v) => stageFor(v.model) === stage)
          .map((v) => (
            <button key={v.id} aria-pressed={v.id === c.id} onClick={() => choose(v.id)}>
              {v.condition} · {v.id.slice(-4)}
            </button>
          ))}
      </div>
      <TestDrawing c={c} o={o} inputs={r?.input.inputs} revision={w?.scenario.revision} />
      <div className="gReadings">
        <div>
          <small>{c.model}</small>
          <b>{o ? display(o) : '—'}</b>
        </div>
        <div>
          <small>Availability</small>
          <b>{o ? human(o.availability) : why ? 'G2 blocked' : 'Draft'}</b>
        </div>
        <div>
          <small>Test face</small>
          <b>
            {d.layers.find((l) => l.mat === c.target)?.label || 'Stack'} · {c.face}
          </b>
        </div>
      </div>
      {why && <p className="gReason">{human(why)}</p>}
      {o && (
        <>
          <p>{[o.support, o.evidence_class, o.calibration].map(human).join(' · ')}</p>
          <details className="g2qual" open={o.availability !== 'available'}>
            <summary>
              Scope & qualifications · {o.warnings.length + o.limitations.length} notes
            </summary>
            <p>{o.model.assumptions}</p>
            {[...o.warnings, ...o.limitations].map((x) => (
              <p key={x} className="gReason">
                {human(x)}
              </p>
            ))}
          </details>
        </>
      )}
      <div className="g2proto">
        <button onClick={() => inspect(c)}>Record · derivation · literature</button>
        {axes && Object.keys(axes).length > 0 && (
          <button
            onClick={(e) =>
              e.currentTarget
                .closest('main')
                ?.querySelector('.explore')
                ?.scrollIntoView({ block: 'start' })
            }
          >
            Show plot ↓
          </button>
        )}
      </div>
      {r && axes && Object.keys(axes).length > 0 && (
        <Sweep key={r.record_sha256} {...{ r, axes, dark, invert }} />
      )}
    </>
  );
}
