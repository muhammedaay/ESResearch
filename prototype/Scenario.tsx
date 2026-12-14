import { useState } from 'react';
import { api, physical, Entry, Catalog, Field, Inputs, Mode, human } from './domain';
import { Editor } from './Editor';

export type Scenario = {
  id: string;
  version: string;
  revision: number;
  mode: Mode;
  synthetic: true;
  lot: string;
  batch: string;
  run: string;
  mat: string;
  inputs: Inputs;
  context: Inputs;
};
export type Profile = {
  fields: Record<string, Field>;
  context: string[];
  models: string[];
  version: string;
  roles: Record<string, string[]>;
  sample: Pick<Scenario, 'inputs' | 'context'>;
};
export function blank(mode: Mode, version: string): Scenario {
  const suffix = crypto.randomUUID().slice(0, 12);
  return {
    version,
    mode,
    synthetic: true,
    id: 'SYN-' + suffix,
    revision: 1,
    inputs: {},
    context: {},
    lot: 'SYN-L-' + suffix,
    batch: 'SYN-B-' + suffix,
    run: 'SYN-R-' + suffix,
    mat: 'SYN-M-' + suffix,
  };
}
export const stages = [
  'Material & Solution',
  'Mixing & Readiness',
  'Electrospinning',
  'Deposition & Mat',
  'Results',
  'Compare process conditions',
];
export const groups = [['M01'], ['M03'], ['M05'], ['M07', 'M08']];
export const labels: Record<string, string> = {
  spinning_duration: 'Spinning duration',
  mix_duration: 'Continuous duration',
  collector: 'Collector type',
  needle_hint: 'Gauge with standard, or diameter',
  jet_flow: 'Jet flow',
  jet_current: 'Jet current',
  jet_tension: 'Surface tension',
  jet_permittivity: 'Exterior permittivity',
  polymer_mass: 'Dry polymer charge',
  charged_volume: 'Added solvent · total',
  final_volume: 'Final solution volume',
  retained_polymer: 'Retained polymer mass',
  complete_inventory: 'All component masses listed',
  closed_charge: 'Closed mass balance',
  full_retention: 'All polymer retained',
  material: 'Polymer label',
  supplier: 'Supplier',
  grade: 'Polymer grade',
  rotation_rate: 'Mixer rotation',
  observation_end: 'Observation window end',
  rule: 'Endpoint criterion',
  mixing: 'Recorded active periods',
  checks: 'Endpoint checks',
  mixing_complete: 'All periods recorded',
  voltage: 'Potential difference ΔV',
  gap: 'Electrode gap L',
  pump_setting: 'Pump setpoint',
  supply_setting: 'Supply setpoint',
  ambient: 'Ambient temperature',
  humidity: 'Relative humidity',
  collector_rpm: 'Collector rotation',
  needle: 'Needle specification',
  instrument: 'Spinner model',
  ref_id: 'Reference jet ID',
  test_id: 'Test jet ID',
  same_medium: 'Same exterior medium',
  credible_current: 'Jet current excludes leakage',
  comparable_jets: 'Comparable single jets',
  feed_flow: 'Actual feed rate',
  feed_time: 'Active feed duration',
  feed_concentration: 'Dry solids / final feed volume',
  capture: 'Footprint capture fraction',
  area: 'Collection footprint',
  dry_gross: 'Dry mass with support',
  tare: 'Support tare',
  dry_mass: 'Independent net dry mass',
  conditioned: 'Dry conditioning confirmed',
  solid_density: 'True solid density',
  thickness: 'Independent thickness',
  void_fraction: 'Input void fraction',
  mat_present: 'Mat presence confirmed',
  validation_target: 'Thickness comparator ID',
  void_validation_target: 'Void comparator ID',
  sem_diameter: 'SEM diameter descriptor',
  orientation: 'Orientation descriptor',
  support_id: 'Support ID',
  gauge_load: 'Thickness gauge load',
};
for (const side of ['ref', 'test'])
  for (const [key, label] of Object.entries({
    flow: 'jet flow',
    current: 'jet current',
    tension: 'solution tension',
    permittivity: 'exterior permittivity',
  }))
    labels[side + '_' + key] = (side === 'ref' ? 'A · ' : 'B · ') + label;
const preferred: Record<string, string> = {
  polymer_mass: 'g',
  component_mass: 'g',
  charged_volume: 'mL',
  final_volume: 'mL',
  retained_polymer: 'g',
  voltage: 'kV',
  gap: 'cm',
  elapsed: 'min',
  temperature: '°C',
  flow: 'mL/h',
  current: 'uA',
  tension: 'mN/m',
  feed_flow: 'mL/h',
  feed_concentration: 'g/L',
  feed_time: 'min',
  capture: '%',
  dry_mass: 'mg',
  dry_gross: 'mg',
  tare: 'mg',
  thickness: 'um',
};
type Props = {
  applied?: Scenario;
  cat: Catalog;
  p: Profile;
  d: Scenario;
  stage: number;
  edit: (d: Scenario) => void;
  errors: Record<string, string>;
};
export function ScenarioEditor({ applied, cat, p, d, stage, edit, errors }: Props) {
  const times = Object.keys(d.inputs).filter((k) => k.startsWith('elapsed.'));
  const components = [
    ...new Set([
      ...Object.keys({ ...d.inputs, ...d.context })
        .filter((k) => k.startsWith('component'))
        .map((k) => k.split('.')[1]),
    ]),
  ];
  if (!components.length) components.push('solvent');
  const next = 'r' + crypto.randomUUID().slice(0, 12);
  function rows(
    keys: string,
    group: 'inputs' | 'context' = 'inputs',
    custom: Record<string, string> = {},
  ) {
    if (!keys) return null;
    const names = keys.split(' '),
      fields: Record<string, Field> = {},
      inputs: Inputs = {};
    for (const k of names) {
      const spec =
        p.fields[k] ||
        p.fields[
          k.startsWith('elapsed.')
            ? 'elapsed.t0'
            : k.startsWith('component.')
              ? 'component.solvent'
              : k.split('.')[0] + '.*'
        ];
      const first = preferred[spec.kind || ''];
      fields[k] = {
        ...spec,
        units: spec.units?.includes(first)
          ? [first, ...spec.units.filter((u) => u !== first)]
          : spec.units,
      };
      if (d[group][k]) inputs[k] = d[group][k];
    }
    return (
      <Editor
        cat={cat}
        page={{ ...cat.pages['M01.loading'], fields }}
        inputs={inputs}
        studio={{ times, errors, labels: { ...labels, ...custom } }}
        change={(values) => {
          const all = { ...d[group] };
          for (const k of names) {
            if (values[k]) all[k] = values[k];
            else delete all[k];
          }
          edit({ ...d, [group]: all });
        }}
      />
    );
  }
  const [saved, list] = useState<{ workflow: string; created: string; digest: string }[]>([]);
  const [notice, say] = useState('');
  const [pending, wait] = useState(false);
  const i = d.inputs,
    c = d.context;
  const ctx = (names: string) => rows(names, 'context');
  const optional = (title: string, names: string, context = false) => (
    <details className="gGroup">
      <summary>{title}</summary>
      {context ? ctx(names) : rows(names)}
    </details>
  );
  function assumption(k: string, text: string) {
    return (
      <label className="assume">
        <input
          type="checkbox"
          checked={!!c[k]}
          onChange={(e) => {
            const context = { ...c };
            if (e.target.checked) context[k] = field('Yes');
            else delete context[k];
            edit({ ...d, context });
          }}
        />
        {text}
      </label>
    );
  }
  function remove(s: string) {
    const trim = (a: Inputs) =>
      Object.fromEntries(
        Object.entries(a).filter(([k]) => !k.endsWith('.' + s) || !k.startsWith('component')),
      );
    edit({ ...d, context: trim(c), inputs: trim(i) });
  }
  function periods(checks: boolean) {
    const key = checks ? 'checks' : 'mixing',
      entries = i[key]?.value;
    const records = Array.isArray(entries) ? entries : [];
    function replace(n: number, outcome?: string) {
      const context = { ...c },
        inputs = { ...i },
        r = records[n],
        nextRows = records.filter((_, j) => j !== n);
      if (r) {
        if (outcome) nextRows.splice(n, 0, { ...r, outcome });
        else
          for (const t of checks ? [r.at] : [r.start, r.stop]) {
            if (
              ![
                ...nextRows,
                ...(Array.isArray(i[checks ? 'mixing' : 'checks']?.value)
                  ? (i[checks ? 'mixing' : 'checks'].value as Record<string, string>[])
                  : []),
              ].some((x) => Object.values(x).includes(t))
            )
              delete inputs[t];
          }
      } else {
        const at = 'elapsed.' + next;
        if (!checks && context.mix_duration) {
          if (!confirm('Replace continuous duration with active periods?')) return;
          delete context.mix_duration;
        }
        inputs[at] = field('', 'min');
        if (checks) nextRows.push({ at, outcome: 'missing' });
        else {
          inputs[at + 'b'] = field('', 'min');
          nextRows.push({ start: at, stop: at + 'b' });
        }
      }
      if (nextRows.length) inputs[key] = field(nextRows);
      else {
        delete inputs[key];
        if (!checks) delete inputs.mixing_complete;
      }
      edit({ ...d, inputs, context });
    }
    return (
      <>
        {records.map((r, n) => (
          <div className="component" key={n}>
            <div className="row">
              <b>
                {checks ? 'Check' : 'Period'} {n + 1}
              </b>
              <span className="spacer" />
              <button onClick={() => replace(n)}>Remove</button>
            </div>
            {checks ? (
              <>
                {rows(r.at, 'inputs', { [r.at]: 'Time after contact' })}
                <select
                  aria-label={'Outcome ' + (n + 1)}
                  value={r.outcome}
                  onChange={(e) => replace(n, e.target.value)}
                >
                  {['missing', 'fail', 'pass'].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </>
            ) : (
              rows(r.start + ' ' + r.stop, 'inputs', { [r.start]: 'Start', [r.stop]: 'Stop' })
            )}
          </div>
        ))}
        <button disabled={times.length + (checks ? 1 : 2) > 40} onClick={() => replace(-1)}>
          + {checks ? 'Endpoint check' : 'Active period'}
        </button>
      </>
    );
  }
  if (stage === 0)
    return (
      <div className="scenario">
        <div className="strip">Starting charge</div>
        {ctx('material')}
        {rows('polymer_mass')}
        <p>
          Nominal wt% assumes all listed starting masses and no charge loss. Use one amount per row.
          Density is optional for m = ρV.
        </p>
        {components.map((n, index) => {
          const role = 'component_role.' + n;
          return (
            <div key={n} className="component">
              <div className="row">
                <select
                  aria-label={'Component ' + (index + 1) + ' type'}
                  value={String(c[role]?.value || 'Solvent')}
                  onChange={(e) => edit({ ...d, context: { ...c, [role]: field(e.target.value) } })}
                >
                  <option>Solvent</option>
                  <option>Additive</option>
                </select>
                <span className="spacer" />
                <button onClick={() => remove(n)}>Remove</button>
              </div>
              {rows('component_label.' + n, 'context', { ['component_label.' + n]: 'Name' })}
              <div className="pair">
                {rows('component.' + n, 'inputs', { ['component.' + n]: 'Mass' })}
                {rows('component_volume.' + n, 'context', { ['component_volume.' + n]: 'Volume' })}
              </div>
              {rows('component_density.' + n, 'context', {
                ['component_density.' + n]: 'Density at charge · optional',
              })}
              <details>
                <summary>Density basis & grade</summary>
                {rows('component_temp.' + n + ' component_grade.' + n, 'context', {
                  ['component_temp.' + n]: 'Charge temperature',
                  ['component_grade.' + n]: 'Grade',
                })}
              </details>
            </div>
          );
        })}
        <button
          disabled={components.length >= 40}
          onClick={() =>
            edit({
              ...d,
              context: {
                ...c,
                ...Object.fromEntries(
                  components.map((n) => [
                    'component_role.' + n,
                    c['component_role.' + n] || field('Solvent'),
                  ]),
                ),
                ['component_role.' + next]: field('Solvent'),
              },
            })
          }
        >
          + Component
        </button>
        {optional('Alternative · total only, no solvent volumes', 'charged_volume')}
        <div className="strip">Final solution · optional</div>
        <p>Final volume is independent. Supply a retained mass or assume all polymer retained.</p>
        {rows('final_volume full_retention retained_polymer')}
        {optional('Polymer details', 'grade supplier molecular_weight', true)}
      </div>
    );
  if (stage === 1)
    return (
      <div className="scenario">
        <div className="strip">Mixing · time from first contact</div>
        {rows('rotation_rate temperature')}
        <p>Speed and temperature alone cannot establish readiness.</p>
        {!i.mixing && (
          <>
            {ctx('mix_duration')}
            {assumption('continuous_mix', 'Continuous mixing from first contact')}
          </>
        )}
        {!c.continuous_mix && (
          <>
            {periods(false)}
            {i.mixing && rows('mixing_complete')}
          </>
        )}
        {rows('observation_end')}
        <details className="gGroup" open={!!i.checks}>
          <summary>Optional · Endpoint analysis</summary>
          <p>A pass needs a confirming check. Enter times in order.</p>
          {rows('rule')}
          {periods(true)}
        </details>
      </div>
    );
  if (stage === 2)
    return (
      <div className="scenario">
        <div className="strip">Applied field</div>
        {rows('voltage gap')}
        <div className="strip">Equipment & environment</div>
        <p>Recorded context · no current model. Specify needle standard or diameter.</p>
        {ctx('pump_setting needle collector collector_rpm spinning_duration ambient humidity')}
        <div className="strip">Feed assumptions · optional</div>
        {!i.feed_flow && assumption('feed_from_setting', 'Use pump setpoint as scenario feed')}
        {!i.feed_time && assumption('continuous_feed', 'Continuous feed throughout spinning')}
        {!c.feed_from_setting && rows('feed_flow')}
        {!c.continuous_feed && rows('feed_time')}
        {optional(
          'Jet & solution properties',
          'jet_flow jet_current jet_tension jet_permittivity viscosity conductivity',
          true,
        )}
        {optional(
          'Supply & collector dimensions',
          'supply_setting instrument collector_width collector_length',
          true,
        )}
      </div>
    );
  if (stage === 3)
    return (
      <div className="scenario">
        <div className="strip">Delivery · shared feed</div>
        {c.feed_from_setting ? ctx('pump_setting') : rows('feed_flow')}
        {c.continuous_feed ? ctx('spinning_duration') : rows('feed_time')}
        <p>
          Leave concentration blank to review eligible transfer from the final solution after Run.
        </p>
        {rows('feed_concentration capture area')}
        <div className="strip">Independent dry mat</div>
        {rows('conditioned dry_mass')}
        {optional('Alternative · dry gross and tare', 'dry_gross tare')}
        {rows('solid_density')}
        <p>Use an independent value for each inverse route. Predicted mass is never substituted.</p>
        {optional('Estimate thickness from porosity', 'void_fraction')}
        {optional('Estimate porosity from thickness', 'mat_present thickness')}
        {optional('Optional mat descriptors', 'gauge_load sem_diameter orientation', true)}
      </div>
    );
  async function load(workflow?: string) {
    wait(true);
    say('');
    try {
      if (workflow) {
        const w = await api<{ scenario: Scenario }>('g1-saved', { workflow, action: 'open' });
        copy('test', w.scenario);
      } else {
        const r = await api<{ rows: typeof saved }>('g1-history');
        list(r.rows.filter((x) => x.digest));
        say(r.rows.length ? 'Select a saved scenario below.' : 'No saved scenarios.');
      }
    } catch (e) {
      say(String(e));
    } finally {
      wait(false);
    }
  }
  function copy(side: string, src: Scenario) {
    const context = { ...c },
      inputs = { ...i },
      patch = jet(src, side);
    if (!Object.keys(patch).length) {
      say('No jet properties in that scenario. Enter hypothetical values.');
      return;
    }
    if (
      Object.keys(inputs).some((k) => k.startsWith(side + '_')) &&
      !confirm('Replace these jet values with provisional scenario values?')
    )
      return;
    for (const k of Object.keys(inputs)) if (k.startsWith(side + '_')) delete inputs[k];
    for (const k of ['same_medium', 'comparable_jets', 'credible_current']) delete inputs[k];
    edit({ ...d, inputs: { ...inputs, ...patch } });
    say('Copied as assumptions. Check comparability again.');
  }
  return (
    <fieldset className="scenario" disabled={pending}>
      <p>Optional · use jet quantities, not pump settings or total supply current.</p>
      <div className="strip">Condition A</div>
      <button disabled={!applied} onClick={() => applied && copy('ref', applied)}>
        Use applied jet
      </button>
      {rows('ref_flow ref_current ref_tension ref_permittivity')}
      <div className="strip">Condition B</div>
      <button onClick={() => load()}>Choose saved scenario</button>
      {notice && <p role="status">{notice}</p>}
      {saved.map((r) => (
        <button key={r.workflow} onClick={() => load(r.workflow)}>
          {r.created.slice(0, 16)} · {r.digest.slice(0, 7)}
        </button>
      ))}
      {rows('test_flow test_current test_tension test_permittivity')}
      <div className="strip">Comparison assumptions</div>
      {rows('same_medium credible_current comparable_jets')}
    </fieldset>
  );
}
function field(value: Entry['value'], unit?: string) {
  return { value, unit } as Entry;
}
export function jet(src: Scenario, side: string) {
  const values: Inputs = {};
  for (const key of ['flow', 'current', 'tension', 'permittivity']) {
    const useActual = Object.keys(src.context).some((k) => k.startsWith('jet_'));
    const e = useActual ? src.context['jet_' + key] : src.inputs['ref_' + key];
    if (e) values[side + '_' + key] = e;
  }
  return physical(values);
}
export function submit(d: Scenario) {
  const inputs = physical(d.inputs),
    context = physical(d.context);
  for (const k of Object.keys({ ...inputs, ...context }))
    if (k.startsWith('component') && String((inputs[k] || context[k]).value) !== '') {
      const role = 'component_role.' + k.split('.')[1];
      context[role] ??= field('Solvent');
    }
  return { ...d, inputs, context };
}
export function original(a: Inputs) {
  return physical(Object.fromEntries(Object.entries(a).filter(([, v]) => v.origin !== 'derived')));
}
