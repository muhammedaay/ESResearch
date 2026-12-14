import { useEffect, useRef, useState } from 'react';
import data from './methods.json';
import original from './literature.json';
import { publicationUrl, publication } from './citations';
import { content, math } from './Article';
import './refine.css';
export const book = data.studies;
const approved = new Set([
  'https://stoch.math.kit.edu/297.php',
  'https://itl.nist.gov/div898/handbook/pmd/section1/pmd143.htm',
]);
function citation(id: string) {
  const r = data.sources.find((v) => v.id === id);
  if (r)
    return {
      ...r,
      citation: r.authors + ' (' + r.year + '). ' + r.title + '. ' + r.venue + '. ' + r.url,
    };
  const s = original.sources.find((v) => v.source_id === id)!;
  return {
    title: s.title,
    authors: s.authors?.join(', ') || 'ESResearch',
    year: s.year,
    venue: s.journal || 'Model cards',
    doi: s.doi || null,
    url: publication(s) ? publicationUrl(s) : null,
    citation: publication(s) ? s.citation : s.title,
    access: 'Original registry ' + original.schema + ' · ' + id,
    role: 'Related basis',
    relation:
      id === 'li-2023'
        ? 'Experimental motivation only. No material values transferred.'
        : id === 'fridrikh-2003'
          ? 'Relative attribution pending. Excluded from this calculation.'
          : 'See the original card for scope. The expression above is derived for this study.',
  };
}
export function Reader({
  id,
  label = 'Method & Literature',
  group,
}: {
  id: string;
  label?: string;
  group?: string;
}) {
  const [open, set] = useState(false),
    [selected, pick] = useState(id);
  const trigger = useRef<HTMLButtonElement>(null),
    panel = useRef<HTMLElement>(null);
  const study = book.find((s) => s.id === selected);
  const cards = Object.keys(content).filter((k) =>
    group === 'G1' ? /^M0/.test(k) : /^M1/.test(k),
  );
  const list =
    group === 'G1'
      ? book.slice(0, 7)
      : group === 'G2'
        ? book.filter((s) => s.id.startsWith('S4') || s.id.startsWith('S1'))
        : book.filter((s) => s.id.split('.')[0] === id.split('.')[0]);
  function close() {
    set(false);
    trigger.current?.focus();
  }
  useEffect(() => {
    if (open) {
      panel.current?.focus();
      panel.current?.scrollTo(0, 0);
    }
  }, [open, selected]);
  useEffect(() => {
    if (open) pick(id);
  }, [id]);
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => {
          pick(id);
          set(!open);
        }}
        ref={trigger}
      >
        {label}
      </button>
      {open && (
        <aside
          className="read06"
          aria-label="Method reader"
          ref={panel}
          tabIndex={-1}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              e.stopPropagation();
              close();
            }
          }}
        >
          <div className="readnav">
            <select
              aria-label="Study method"
              value={selected}
              onChange={(e) => pick(e.target.value)}
            >
              {group && cards.map((k) => <option key={k}>{k}</option>)}
              {list.map((r) => (
                <option value={r.id} key={r.id}>
                  {r.id} · {r.name}
                </option>
              ))}
            </select>
            <button onClick={close}>Return to study</button>
          </div>
          {study ? (
            <article>
              <small>
                METHOD {data.revision}　/　{study.id}　·　synthetic only
              </small>
              <h2>{study.name}</h2>
              {math(study.equation, 0)}
              <p>{study.symbols}</p>
              {study.id === 'S3.charged' && (
                <>
                  {math(
                    String.raw`\rho vv'=\rho g+3\eta(R^2v')'/R^2+\gamma R'/R^2+\sigma\sigma'/\epsilon_a+(\epsilon_l-\epsilon_a)EE'+2\sigma E/R`,
                    1,
                  )}
                  {math(String.raw`E=E_{ext}-\ln\chi[(\sigma R)'/\epsilon_a-\beta(ER^2)''/2]`, 2)}
                  <p>
                    Prime denotes axial derivative. Density ρ in kg/m³, g in m/s², viscosity η in Pa
                    s, tension γ in N/m, permittivities in F/m, β = εₗ/εₐ − 1, χ = span / inlet
                    radius. Use log radius and convective current fraction to solve the boundary
                    problem.
                  </p>
                </>
              )}
              {study.id === 'S4.janus' && (
                <>
                  {math(
                    String.raw`V=\pi H(3a^2+H^2)/6,\quad p_c=-2\gamma\cos\theta/r,\quad -\Delta E=\sum p_c\Delta V+\int\sum Rq^2 dt`,
                    1,
                  )}
                  <p>
                    θ is the internal advancing angle. R is the wetted resistance in Pa s/m³. The
                    apparent drop angle is 2 atan(H/a). Work in J is signed.
                  </p>
                </>
              )}
              <h3>Assumptions & computation</h3>
              <p>{study.method}</p>
              <h3>Interpretation</h3>
              <p className="scope06">{study.limits}</p>
              <small>Verification · {study.verification.join(' / ')}</small>
              <h3>Evidence · {data.reviewDate}</h3>
              <p>
                Project derivation unless a direct equation is identified. Index and abstract checks
                leave the original equation unverified.
              </p>
              {study.sources.map((k) => (
                <Reference id={k} key={k} />
              ))}
            </article>
          ) : (
            <article>
              <h2>{selected}</h2>
              {content[selected][1].map(math)}
              <p>{content[selected][2]}</p>
              <p>{content[selected][3]}</p>
              {original.links
                .filter((l) => l.model_id === selected)
                .map((l) => (
                  <Reference key={l.source_id} id={l.source_id} />
                ))}
            </article>
          )}
        </aside>
      )}
    </>
  );
}
function Reference({ id }: { id: string }) {
  const s = citation(id);
  return (
    <section className="ref06">
      <small>
        {s.role} · {id}
      </small>
      <h4>{s.title}</h4>
      <div>
        {s.authors} · {s.venue} {s.year}
      </div>
      <p>{s.access}</p>
      <p>{s.relation}</p>
      {s.url && <CitationActions s={s} />}
    </section>
  );
}
export function Supplement({ term }: { term: string }) {
  const matches = book.filter((r) =>
    [r.id, r.name, r.symbols, r.method, ...r.sources.map((k) => citation(k).citation)]
      .join(' ')
      .toLowerCase()
      .includes(term),
  );
  return (
    <details className="extra06" open={!!term && matches.length > 0}>
      <summary>
        Simulation & Calibration · {matches.length} of {book.length} methods · {data.sources.length}{' '}
        supplemental references　v{data.version}
      </summary>
      <div>
        {matches.map((s) => (
          <Reader id={s.id} label={s.id + ' · ' + s.name} key={s.id} />
        ))}
      </div>
      {!matches.length && <p>No supplemental match.</p>}
    </details>
  );
}
export function CitationActions({
  s,
}: {
  s: { doi?: string | null; url?: string | null; citation: string; kind?: string };
}) {
  const [notice, setNotice] = useState(''),
    [fallback, manual] = useState('');
  const url = s.kind
    ? publicationUrl(s as Parameters<typeof publicationUrl>[0])
    : s.doi
      ? publicationUrl({ kind: 'paper', doi: s.doi, url: s.url || null })
      : s.url && approved.has(s.url)
        ? s.url
        : null;
  async function copy(value: string, name: string) {
    manual('');
    try {
      await navigator.clipboard.writeText(value);
      setNotice(name + ' copied.');
    } catch {
      manual(value);
      setNotice('Clipboard unavailable. Select the text below and copy it manually.');
    }
  }
  return (
    <>
      <div className="actions citeActions">
        {url ? (
          <a
            href={url}
            aria-label="Open publication"
            target="_blank"
            rel="noopener noreferrer"
            referrerPolicy="no-referrer"
            title="Open external publication in a new tab"
          >
            Open publication ↗
          </a>
        ) : (
          <span className="caution">Link unavailable</span>
        )}
        {s.doi && <button onClick={() => copy(s.doi!, 'DOI')}>Copy DOI</button>}
        <button onClick={() => copy(s.citation, 'Citation')}>Copy formatted citation</button>
      </div>
      <p role="status">{notice}</p>
      {fallback && (
        <textarea
          aria-label="Text to copy"
          readOnly
          value={fallback}
          onFocus={(e) => e.currentTarget.select()}
          rows={4}
        />
      )}
    </>
  );
}
