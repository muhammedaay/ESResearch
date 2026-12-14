import { Inputs, Snapshot, fmt } from './domain';
import { Scenario, stages } from './Scenario';

export function reading(inputs: Inputs, k: string) {
  const f = inputs[k];
  if (!f) return '—';
  if (f.value == null || f.verification === 'disputed') return f.verification;
  return (
    (typeof f.value === 'number' ? fmt(f.value) : String(f.value)) + (f.unit ? ' ' + f.unit : '')
  );
}
const short = (s: string) => (s.length > 13 ? 'See record' : s);
function Timeline({ records }: { records: Record<string, Snapshot> }) {
  const active = records['M03.active'],
    ready = records['M03.readiness'];
  const p = active?.input.inputs || {},
    q = ready?.input.inputs || {};
  const values = { ...active?.calculation.normalized, ...ready?.calculation.normalized };
  const seg = p.mixing?.value,
    checks = q.checks?.value;
  const horizon = p.observation_end || q.observation_end;
  const declared =
    horizon?.verification !== 'disputed' && values.observation_end?.value >= 0
      ? values.observation_end.value
      : undefined;
  const span =
    declared ??
    Math.max(
      0,
      ...Object.keys(values)
        .filter((k) => k.startsWith('elapsed.'))
        .map((k) => values[k].value),
    );
  const x = (k: string) => 210 + Math.max(0, Math.min(1, values[k]?.value / (span || 1))) * 343;
  const activeOK = active?.calculation.outputs['M03.active'].availability === 'available';
  return (
    <>
      <path d="M46 55V30h80v25H46Zm40 0v81m-27-4 27 4 27-4M30 70l5 6v78q0 9 9 9h84q9 0 9-9V76l5-6M35 99q25-6 51 0t51 0M23 174h126v12H23z" />
      <path
        className="hair"
        d="M49 86h10m-10 12h6m-6 12h10m-10 12h6m-6 12h10M72 79q3 6 15 6t15-6l-1 6m1-6-6 1"
      />
      <text x="86" y="47" textAnchor="middle">
        {short(reading(p, 'rotation_rate'))}
      </text>
      <text x="86" y="207" textAnchor="middle">
        {short(reading(p, 'temperature'))}
      </text>
      <text x="210" y="30">
        Recorded mixing
      </text>
      <path d="M210 68H553M210 152H553" strokeDasharray="3 5" className="hair" />
      {activeOK &&
        Array.isArray(seg) &&
        seg.map((row, i) => (
          <g key={i}>
            <rect
              x={x(row.start)}
              width={x(row.stop) - x(row.start)}
              y="59"
              height="18"
              fill="currentColor"
              fillOpacity=".25"
            />
            <path d={'M' + x(row.start) + ' 51v33 M' + x(row.stop) + ' 51v33'} />
          </g>
        ))}
      <text x="210" y="110">
        Endpoint checks
      </text>
      {Array.isArray(checks) &&
        checks.slice(0, 32).map((row, i) =>
          q.checks?.verification !== 'disputed' &&
          values[row.at] &&
          values[row.at].value >= 0 &&
          values[row.at].value <= span &&
          q[row.at]?.verification !== 'disputed' ? (
            <g key={i} transform={'translate(' + x(row.at) + ',152)'}>
              <circle r="6" fill="var(--drawing)" />
              <text y={i % 2 ? -15 : 26} textAnchor="middle">
                {row.outcome}
              </text>
            </g>
          ) : null,
        )}
      <text x="210" y="207">
        0 s
      </text>
      <text x="553" y="207" textAnchor="end">
        {span ? fmt(span) + ' s' : 'No time base'} ·{' '}
        {declared !== undefined ? 'window' : 'last time'}
      </text>
    </>
  );
}
export function ProcessDrawing({
  stage,
  d,
  records,
}: {
  stage: number;
  d?: Scenario;
  records: Record<string, Snapshot>;
}) {
  const v = (k: string) => short(reading(d?.inputs || {}, k));
  const c = (k: string) => short(reading(d?.context || {}, k));
  return (
    <div className="drawing">
      <div className="sheetTop">
        <span>G1 / 0{stage + 1}</span>
        <span>{d ? 'APPLIED · R' + d.revision : 'AWAITING INPUT'}</span>
      </div>
      <svg role="img" aria-label={stages[stage] + ' schematic'} viewBox="0 0 610 228">
        {stage === 0 ? (
          <>
            <path d="M45 72h113l-21 47H66zM101 119v15M56 134h90v12H56zM41 152h120v32H41zM81 162h40v11H81z" />
            <path
              className="hair"
              d="M55 91q30-25 52-10t41 10M64 101h73M84 93l2-2m17 3 2-2m10-6 2-2"
            />
            <text x="101" y="32" textAnchor="middle">
              Polymer
            </text>
            <text x="101" y="54" textAnchor="middle">
              {v('polymer_mass')}
            </text>
            <path d="M261 69l7 7v96h48V76l7-7M256 172h72v9h-72zM268 105h48" />
            {Array.from({ length: 8 }, (_, i) => (
              <path key={i} className="hair" d={'M268 ' + (84 + i * 11) + 'h' + (i % 2 ? 8 : 16)} />
            ))}
            <text x="291" y="32" textAnchor="middle">
              Added solvent
            </text>
            <text x="291" y="54" textAnchor="middle">
              {v('charged_volume')}
            </text>
            <path d="M483 69v36l-39 60q-9 16 9 16h103q16 0 7-16l-39-60V69M476 69h55M462 137q20-4 41 0t41 0" />
            <path
              className="hair"
              d="M481 93h45M172 122h61l-7-6m7 6-7 6M343 122h82l-7-6m7 6-7 6"
              strokeDasharray="6 3"
            />
            <text x="504" y="32" textAnchor="middle">
              Final solution
            </text>
            <text x="504" y="54" textAnchor="middle">
              {v('final_volume')}
            </text>
            <text x="101" y="209" textAnchor="middle">
              {c('material')}
            </text>
            <text x="291" y="209" textAnchor="middle">
              Charged volume
            </text>
            <text x="504" y="209" textAnchor="middle">
              Separate reading
            </text>
          </>
        ) : stage === 1 ? (
          <Timeline records={records} />
        ) : stage === 2 ? (
          <>
            <path d="M243 18h92M289 6v12M254 18v45h70V18M260 63l21 18v27h16V81l21-18M254 45H80v52m0 44v49h74M80 97a22 22 0 1 1 0 44 22 22 0 0 1 0-44M154 190h268v13H154zM289 203v12" />
            <path
              className="hair"
              d="M74 109h12m-6-6v12m-6 13h12M333 45h37M311 108h93M382 108v82m-6-73 6-9 6 9m-12 64 6 9 6-9M289 215h-15 30m-25 5h20m-15 5h10"
            />
            <path className="hair" d="M289 26v159M270 30h38m-38 10h38" strokeDasharray="5 5" />
            <text x="18" y="24">
              Q set · {c('pump_setting')}
            </text>
            <text x="104" y="174">
              {c('ambient')} · {c('humidity')}
            </text>
            <text x="381" y="50">
              Needle · {c('needle')}
            </text>
            <text x="114" y="125">
              ΔV = {v('voltage')}
            </text>
            <text x="398" y="154">
              L = {v('gap')}
            </text>
            <text x="437" y="202">
              {d?.context.collector ? c('collector') : 'Collector'}
            </text>
          </>
        ) : (
          <>
            <path d="M64 55h115v20H64zM121 75v30m-40 0h80M47 134h150v10H47zM42 144h160v35H42zM95 155h54v12H95z" />
            <path className="hair" d="M121 105v25" strokeDasharray="3 4" />
            <text x="121" y="34" textAnchor="middle">
              Dry gravimetry
            </text>
            <text x="121" y="205" textAnchor="middle">
              Tare · {v('tare')}
            </text>
            <path d="M257 95h195l69-46H326zM257 95v39h195l69-46V49m-69 46v39M257 134v9h195l69-46v-9M452 134v9" />
            {Array.from({ length: 5 }, (_, i) => (
              <path
                key={i}
                className="hair"
                d={'M' + (278 + i * 36) + ' 89q-8-17 37-17t26-16m-28 32q17-12-4-17t13-16'}
              />
            ))}
            <path
              className="hair"
              d="M532 49h37m-37 39h37m-12-39v39m-5-31 5-8 5 8m-10 23 5 8 5-8M257 161v20m195-20v20m-195-10h195m-187-5-8 5 8 5m179-10 8 5-8 5"
            />
            <text x="410" y="31" textAnchor="middle">
              Single mat · conceptual fibers
            </text>
            <text x="599" y="164" textAnchor="end">
              H · {v('thickness')}
            </text>
            <text x="355" y="203" textAnchor="middle">
              Footprint · {v('area')}
            </text>
          </>
        )}
      </svg>
      <div className="sheetNote">
        {
          [
            'Independent quantities · liquid levels illustrative',
            'Dashed gaps are unconfirmed · up to 32 check markers',
            'Mean gap only · no solved field or jet trajectory',
            'Envelope schematic · no pore or fiber prediction',
          ][stage]
        }
      </div>
    </div>
  );
}
