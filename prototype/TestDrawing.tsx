import { Case, brief } from './Layers';
import { reading } from './ProcessDrawing';
import { Inputs, Output, display } from './domain';
const notes = [
  'Advancing angle through liquid · signed liquid minus gas pressure · ideal circular throat',
  'Static column relative to declared datum · independent of capillary entry',
  'Step protocol · open lower and closed upper where present · illustration only',
  'Fresh sibling coupons of one synthetic composite · receiving-face event only',
];
export const models = ['M11.entry', 'M11.head', 'M11.ramp', 'M13.delta'];
export function TestDrawing({
  c,
  revision,
  o,
  inputs,
}: {
  c: Case;
  revision?: number;
  o?: Output;
  inputs?: Inputs;
}) {
  const n = models.indexOf(c.model),
    v = (k: string) => brief(reading(inputs || {}, k), 17);
  const h = o?.value,
    interval = typeof h === 'object' && h;
  return (
    <div className="drawing">
      <div className="sheetTop">
        <span>{c.model}　/　PROTOCOL</span>
        <span>{revision ? 'APPLIED · R' + revision : 'NO APPLIED VALUES'}</span>
      </div>
      <svg role="img" viewBox="0 0 680 248" aria-label={notes[n]}>
        {n === 0 ? (
          <>
            <path d="M48 32h66v182H48zM249 32h66v182h-66z" fill="currentColor" fillOpacity=".07" />
            {Array.from({ length: 9 }, (_, i) => (
              <path key={i} className="hair" d={'M48 ' + (55 + 18 * i) + 'l30-22m171 22 30-22'} />
            ))}
            <path d="M114 32v80q67 38 135 0V32" fill="var(--water)" fillOpacity=".22" />
            <path className="hair" d="M181 20v210" strokeDasharray="7 6" />
            <path d="M114 112l87 52m-49-29q12-25-6-49M249 112H367l25-19h223M114 192h135m-125-6-10 6 10 6m115-12 10 6-10 6" />
            <text x="135" y="69">
              Liquid
            </text>
            <text x="137" y="229">
              Vented gas
            </text>
            <text x="160" y="106">
              θ
            </text>
            <text x="395" y="43">
              Connected throat
            </text>
            <text x="395" y="74">
              θ adv · {v('wall_angle')}
            </text>
            <text x="395" y="126">
              γ · {v('surface_tension')}
            </text>
            <text x="395" y="161">
              Radius · {v('throat_radius')}
            </text>
            <text x="395" y="193">
              Diameter · {v('throat_diameter')}
            </text>
          </>
        ) : n === 1 || n === 2 ? (
          <>
            <path
              d="M48 22v184h115V22M48 67q29-5 58 0t57 0v139H48z"
              fill="var(--water)"
              fillOpacity=".16"
            />
            <path className="hair" d="M28 206h282M167 67h105" strokeDasharray="6 5" />
            <path d="M226 67v139m-6-130 6-9 6 9m-12 120 6 10 6-10M76 207v18h58v-18" />
            {Array.from({ length: 13 }, (_, i) => (
              <path className="hair" key={i} d={'M48 ' + (30 + 13 * i) + 'h' + (i % 3 ? 10 : 22)} />
            ))}
            <text x="239" y="142">
              h
            </text>
            <text x="188" y="230">
              Datum · {v('datum')}
            </text>
            {n === 1 ? (
              <>
                <text x="320" y="54">
                  Static head · {v('head')}
                </text>
                <text x="320" y="97">
                  ρ · {v('liquid_density')}
                </text>
                <text x="320" y="134">
                  g · {v('gravity')}
                </text>
                <text x="320" y="180">
                  Δp · {o ? display(o) : '—'}
                </text>
              </>
            ) : (
              <>
                <text x="314" y="29">
                  Last no · {v('last_no')}
                </text>
                <text x="314" y="56">
                  First yes · {v('first_yes')}
                </text>
                <path className="hair" d="M327 77v91h305m-6-5 6 5-6 5" />
                <path d="M343 153h72v-33h90V84h99" strokeDasharray="6 5" />
                {interval && interval.lower !== null && (
                  <circle cx="415" cy="120" r="6" fill="var(--drawing)" />
                )}
                {interval && interval.upper !== null && (
                  <circle cx="505" cy="84" r="6" fill="currentColor" />
                )}
                <text x="345" y="190">
                  Dwell · {v('dwell')} / step
                </text>
                <text x="448" y="230">
                  δh · {v('resolution')}
                </text>
              </>
            )}
          </>
        ) : (
          <>
            {['ps', 'pet'].map((k, i) => (
              <g key={k} transform={'translate(' + i * 333 + ',0)'}>
                <text x="162" y="22" textAnchor="middle">
                  {k.toUpperCase()} up · {i ? 'B' : 'A'}
                </text>
                <path d="M151 34q-31 42 0 42t0-42" fill="var(--water)" fillOpacity=".4" />
                <path d="M42 75h32v61H42zM232 75h32v61h-32zM81 143v18h144v-18" />
                {[0, 1].map((j) => (
                  <rect
                    key={j}
                    x="74"
                    y={88 + 19 * j}
                    width="158"
                    height="19"
                    fill={(i + j) % 2 ? 'var(--pet)' : 'var(--ps)'}
                    fillOpacity=".72"
                  />
                ))}
                <text x="155" y="184" textAnchor="middle">
                  Receiving · {i ? 'PS' : 'PET'}
                </text>
                <text x="155" y="212" textAnchor="middle">
                  {v(k + '_status')}　{v(k + '_time')}
                </text>
              </g>
            ))}
            <path d="M330 15v200" strokeDasharray="4 6" className="hair" />
            <text x="337" y="240" textAnchor="middle">
              Window · {v('window')}
            </text>
          </>
        )}
      </svg>
      <div className="sheetNote">{notes[n]} · schematic, no solved geometry</div>
    </div>
  );
}
