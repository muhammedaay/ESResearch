import { originFor } from './citations';
import * as katex from 'katex';
import { Card } from './domain';
type Entry = [string, string[], string, string];
const t = String.raw;
const feed =
  'Q volumetric rate (m³/s), c dry solids per final feed volume (kg/m³), η captured fraction, t active feed time (s)';
const volume =
  'm net dry mass (kg), A footprint (m²), H envelope thickness (m), ρₛ true solid density (kg/m³), ε void fraction';
export const content: Record<string, Entry> = {
  'M01.loading': [
    'Relate dry polymer charge to the volume of solvent added.',
    [t`C_{\rm load}=\frac{m_p}{V_{\rm charged}}`],
    'mₚ polymer mass (kg), V charged solvent (m³)',
    'Divide the charged mass by solvent volume before accounting for solution volume changes. A loading cannot establish the final solution concentration.',
  ],
  'M01.wt': [
    'Find the polymer share of the closed charge.',
    [t`m_\Sigma=m_p+\sum_i m_i`, t`w_p=100\,m_p/m_\Sigma`],
    'mₚ polymer and mᵢ other component masses (kg), wₚ mass percent',
    'Include each solvent and additive once. Sum the inventory, then express the polymer share per hundred mass units. Confirm completeness and closure separately.',
  ],
  'M01.wv': [
    'Express retained polymer per 100 mL of final solution.',
    [t`c_{w/v}=\frac{m_{\rm retained}\,[g]}{V_{\rm final}\,[dL]}`],
    'm retained polymer (g), V final volume (dL)',
    'Use retained mass directly or document full retention of the initial charge. A concurrent initial mass constrains retained mass. Omit the unused route.',
  ],
  'M03.active': [
    'Account for recorded active periods within elapsed time.',
    [t`T_{\rm active}=\sum_i(b_i-a_i)`],
    'aᵢ start and bᵢ stop in elapsed seconds since first contact',
    'Order positive, disjoint intervals and sum their durations. Adjacent periods may touch. Synthetic histories remain recorded only. An absent log cannot establish zero activity.',
  ],
  'M03.readiness': [
    'Bracket the time at which one endpoint rule was met.',
    [t`t_{\rm last\,fail}<t_*\le t_{\rm first\,pass}`],
    't* endpoint time (s), checks measured since first contact',
    'Order checks, retain the last failure and require a later confirming pass. Without a failure only the upper bound survives. Failures alone give a strict lower bound. Missing checks add no evidence. A later failure contradicts a pass.',
  ],
  'M05.field': [
    'Estimate the mean potential gradient across the electrode gap.',
    [t`E_{\rm nom}=\frac{|\Delta V|}{L}`],
    'ΔV signed potential difference (V), L positive gap (m), E nominal magnitude (V/m)',
    'Take the magnitude of the applied difference and distribute it over the separation. Reversing the sign leaves this scalar unchanged. Local geometry can concentrate the field.',
  ],
  'M05.ratio': [
    'Compare relative wet jet scales under comparable conditions.',
    [
      t`\frac{r_2}{r_1}=\left[\frac{\gamma_2}{\gamma_1}\frac{\epsilon_2}{\epsilon_1}\left(\frac{Q_2}{Q_1}\right)^2\left(\frac{I_1}{I_2}\right)^2\right]^{1/3}`,
    ],
    '1 reference, 2 test. γ tension (N/m), ε permittivity (F/m), Q flow (m³/s), I jet current magnitude (A)',
    'Divide the two wet scales so the common prefactor cancels. Use each jet current excluding leakage. Equal medium cancels permittivity. Applied voltage cannot replace jet current.',
  ],
  'M07.predicted_mass': [
    'Estimate captured solids during active delivery.',
    [t`\dot m=\eta Q c`, t`m=\eta Q c t`],
    feed,
    'Start at zero captured mass, then integrate the constant captured rate over active time. The result depends on the stated capture fraction.',
  ],
  'M07.weighed_mass': [
    'Isolate dry deposit mass from its support.',
    [t`m=m_{\rm gross}-m_{\rm tare}`],
    'm gross and tare readings in kg',
    'Use the same support for gross and tare. Confirm dry conditioning and subtract the same support tare. Supply net dry mass separately for downstream models.',
  ],
  'M07.predicted_basis': [
    'Distribute predicted capture over a fixed footprint.',
    [t`m=\eta Qct`, t`b=m/A`],
    feed + ', A area (m²)',
    'Integrate captured solids and divide by the associated footprint. A different collection area changes the basis and requires its own record.',
  ],
  'M07.basis': [
    'Normalize a dry mass by its associated area.',
    [t`b=m_{\rm dry}/A`],
    'm dry net deposit (kg), A area (m²), b basis weight (kg/m²)',
    'Confirm conditioning, then divide the independently supplied net mass by its area. G1 can transfer a compatible gross-minus-tare result explicitly.',
  ],
  'M07.thickness': [
    'Estimate a homogeneous envelope from the volume occupied by solids.',
    [t`V_s=m/\rho_s`, t`V_s=AH(1-\epsilon)`, t`H=\frac{m}{A\rho_s(1-\epsilon)}`],
    volume,
    'Equate solid volumes and isolate thickness. The denominator approaches zero at unit void fraction. Declare ancestors and any validation target. Reusing an inverse estimate creates circular evidence.',
  ],
  'M08.void': [
    'Infer the unoccupied share of a measured envelope.',
    [t`V_v=AH-m/\rho_s`, t`\epsilon=1-\frac{m}{AH\rho_s}`],
    volume,
    'Subtract solid volume from the envelope, then normalize by envelope volume. Record gauge load and method with thickness. Screen shared ancestry before interpreting a comparison.',
  ],
  'M11.entry': [
    'Estimate signed liquid-minus-gas pressure at a circular throat.',
    [t`\Delta p\,\pi r^2=-2\pi r\gamma\cos\theta_a`, t`\Delta p=-2\gamma\cos\theta_a/r`],
    'r throat radius (m), γ surface tension (N/m), θₐ advancing wall angle (rad)',
    'Balance pressure force with the axial contact-line force. Use one geometry route, with diameter twice the radius. Preserve the sign across 90°. Apparent mat angle cannot stand in for wall angle.',
  ],
  'M11.head': [
    'Translate a liquid height above a documented zero into pressure.',
    [t`\Delta p=\rho g h`],
    'ρ liquid density (kg/m³), g gravity (m/s²), h height (m)',
    'Accumulate the constant hydrostatic gradient from the calibrated datum. Supply density and gravity explicitly. This pressure alone does not determine breakthrough.',
  ],
  'M11.ramp': [
    'Bracket breakthrough using observed pressure steps.',
    [t`\rho g h_{\rm no}<p_*\le\rho g h_{\rm yes}`],
    'h heights (m), ρ density (kg/m³), g gravity (m/s²), p* threshold (Pa)',
    'At a fixed dwell, retain the last negative and first positive step. First-step breakthrough gives only an inclusive upper endpoint. For a completed ramp without breakthrough omit the positive step and declare completion.',
  ],
  'M13.delta': [
    'Compare arrival times in two matched orientations.',
    [t`\Delta t=t_{\rm PET\,up}-t_{\rm PS\,up}`],
    't arrival times (s), W matched observation window (s)',
    'Subtract PS-up from PET-up. A positive value means later PET-up arrival. A censored time exceeds W, so censoring PET gives a strict lower bound and censoring PS a strict upper bound. Omit censored times. Two censored observations cannot order arrivals.',
  ],
};
export function math(tex: string, i: number) {
  try {
    return (
      <div className="math" key={i}>
        <span
          dangerouslySetInnerHTML={{
            __html: katex.renderToString(tex, {
              displayMode: true,
              trust: false,
              throwOnError: true,
              strict: 'error',
            }),
          }}
        />
        <small>({i + 1})</small>
      </div>
    );
  } catch {
    return (
      <p role="alert" key={i}>
        Equation rendering failed · {tex}
      </p>
    );
  }
}
export function Article({ card, detail = false }: { card: Card; detail?: boolean }) {
  const [purpose, eq, symbols, steps] = content[card.id];
  const publication = originFor(card.id);
  return detail ? (
    <section className="reason">
      <h2>{card.evidence === 'observation_summary' ? 'Operational rule' : 'Reasoning'}</h2>
      {eq.length > 1 && eq.map(math)}
      <p>{steps}</p>
      <h2>Conditions & limits</h2>
      <p>{card.assumptions}</p>
      <h2>Reference</h2>
      <p>{card.reference}</p>
      {publication && (
        <p>
          <a href={publication} target="_blank" rel="noopener noreferrer">
            DOI · external link
          </a>{' '}
          · card attribution · see Literature for verification status.
        </p>
      )}
      <details>
        <summary>
          Local catalogue 1.1.0 · {card.id} v{card.version}
        </summary>
        <pre>{JSON.stringify(card, null, 2)}</pre>
      </details>
      <p>Educational interpretation pending independent review.</p>
    </section>
  ) : (
    <>
      <p>{purpose}</p>
      {math(eq[eq.length - 1], eq.length - 1)}
      <p className="symbols">
        {symbols} · Output {card.unit}
      </p>
    </>
  );
}
