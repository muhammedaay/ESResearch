import { useId } from 'react';
import { Inputs } from './domain';

export function Schematic({ id, inputs }: { id: string; inputs?: Inputs }) {
  const uid = useId().replaceAll(':', '');
  const label = (key: string, symbol: string) => {
    const f = inputs?.[key];
    return f && f.value != null && String(f.value).length < 10
      ? symbol + ' = ' + f.value + ' ' + f.unit
      : symbol;
  };
  let title, description, body;
  switch (id) {
    case 'M05.field':
      title = 'Electrode gap';
      description =
        'Potential difference ΔV across separation L from needle tip to collector. No field distribution or trajectory is inferred.';
      body = (
        <>
          <path d="M91 9v24h36V9M85 9h48M94 33l10 9v16h10V42l10-9M109 9V3M50 118h134v7H50zM109 125v6" />
          <path
            className="fine"
            d="M109 16v34M99 16h20M99 22h8m4 0h8M109 58v7 M109 85v33"
            strokeDasharray="4 4"
          />
          <path d="M91 24H38v36m0 26v32h12M38 60a13 13 0 1 1 0 26 13 13 0 0 1 0-26" />
          <path className="fine" d="M122 58h45m-12 0v60m-4-53 4-7 4 7m-8 46 4 7 4-7M128 26h13" />
          <text x="149" y="29">
            Needle
          </text>
          <text x="60" y="78" textAnchor="start">
            {label('voltage', 'ΔV')}
          </text>
          <text x="164" y="95">
            {label('gap', 'L')}
          </text>
          <text x="192" y="124">
            Collector
          </text>
        </>
      );
      break;
    case 'M07.thickness':
    case 'M08.void':
      title = 'Envelope balance';
      description =
        'Footprint A times thickness H gives envelope volume. Solid and void volumes partition this envelope.';
      body = (
        <>
          <path d="M25 58l55-35h137l-55 35zM25 58v49h137V58m0 49 55-35V23M37 103l17-17m3 17 17-17m4 17 17-17m4 17 17-17m4 17 17-17m4 17 17-17" />
          <path
            className="fine"
            d="M25 84h137l55-35M169 107h67m-12-49h12m-6 0v49m-4-42 4-7 4 7m-8 35 4 7 4-7"
          />
          <text x="82" y="45">
            Footprint A
          </text>
          <text x="52" y="76">
            Void fraction ε
          </text>
          <text x="243" y="87">
            H
          </text>
          <text x="32" y="126">
            Solid volume m / ρₛ
          </text>
        </>
      );
      break;
    case 'M11.entry':
      title = 'Circular throat · section';
      description =
        'Advancing contact angle through the liquid in a vented throat. Pressure is liquid minus gas. The illustrative angle is fixed.';
      body = (
        <>
          <path d="M15 33h238M15 101h238M22 33l8-8m8 8 8-8m8 8 8-8m8 8 8-8M22 109l8-8m8 8 8-8m8 8 8-8m8 8 8-8M125 33Q165 67 125 101" />
          <path
            className="fine"
            d="M125 33l37 32M101 33a24 24 0 0 0 42 16M176 67h75M221 67V33m-4 7 4-7 4 7m-8 20 4 7 4-7"
          />
          <text x="100" y="71">
            θₐ
          </text>
          <text x="30" y="76">
            Liquid
          </text>
          <text x="181" y="89">
            Gas
          </text>
          <text x="233" y="55">
            r
          </text>
          <text x="87" y="126">
            Δp = pₗ − pᵍ
          </text>
        </>
      );
      break;
    case 'M13.delta':
      title = 'Matched fresh coupons';
      description =
        'Separate PS-up and PET-up observations over a common window. Arrival must be observed on the receiving face.';
      body = (
        <>
          {[0, 1].map((i) => (
            <g key={i} transform={'translate(' + (18 + i * 130) + ' 0)'}>
              <path d="M0 42h108v48H0zM0 66h108M54 21v16m-4-5 4 5 4-5" />
              <rect className={i ? 'pet' : 'ps'} x="3" y="45" width="102" height="18" />
              <rect className={i ? 'ps' : 'pet'} x="3" y="69" width="102" height="18" />
              <text x="54" y="15" textAnchor="middle">
                Dose
              </text>
              <text x="54" y="59" textAnchor="middle">
                {i ? 'PET' : 'PS'}
              </text>
              <text x="54" y="83" textAnchor="middle">
                {i ? 'PS' : 'PET'}
              </text>
              <text x="54" y="109" textAnchor="middle">
                Receiving face
              </text>
              <text x="54" y="127" textAnchor="middle">
                {i ? 't (PET up)' : 't (PS up)'}
              </text>
            </g>
          ))}
        </>
      );
      break;
    default:
      return null;
  }
  return (
    <figure>
      <svg viewBox="0 0 275 136" role="img" aria-labelledby={uid + 'name ' + uid + 'desc'}>
        <title id={uid + 'name'}>{title}</title>
        <desc id={uid + 'desc'}>{description}</desc>
        <defs>
          <pattern id={uid} width="10" height="10" patternUnits="userSpaceOnUse">
            <circle cx="5" cy="5" r=".85" fill="currentColor" opacity=".26" />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill={'url(#' + uid + ')'} />
        {body}
      </svg>
      <figcaption>Schematic — not a solved field/geometry</figcaption>
    </figure>
  );
}
