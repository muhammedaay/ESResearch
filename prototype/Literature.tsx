import { CitationActions, Supplement } from './Methods';
import { useState } from 'react';
import data from './literature.json';
import { Card, human, Page } from './domain';
import { content, math } from './Article';
import {
  Source,
  Publication,
  ModelLink,
  publication,
  publicationUrl,
  sourceFor,
  relationship,
} from './citations';

const links = (s: Source) => data.links.filter((l) => l.source_id === s.source_id);
const kinds = [...new Set(data.sources.map((s) => s.kind))];
const states = [...new Set(data.links.map((l) => l.equation_status))];
const roles = [...new Set(data.links.map(relationship))];
const status = (v: string) =>
  v === 'card_attribution_only'
    ? 'Card attribution only · pending'
    : v === 'context_only'
      ? 'Context only'
      : human(v);

function Citation({ source: s }: { source: Source }) {
  return (
    <div className="citation">
      <div className="tag">
        {human(s.kind)}　/　<code>{s.source_id}</code>
      </div>
      <h2>{s.title}</h2>
      {publication(s) ? (
        <>
          <p>{s.authors.join(', ')}</p>
          <p>
            <b>{s.journal || s.publisher}</b> · {s.year}
            {s.journal && (
              <>
                {' '}
                · {s.volume}
                {s.issue ? '(' + s.issue + ')' : ''}, {s.pages || s.article_number}
              </>
            )}
          </p>
          <p>
            {s.doi && (
              <>
                DOI <code>{s.doi}</code>
              </>
            )}
            {s.pmid && (
              <>
                {' · '}PMID <code>{s.pmid}</code>
              </>
            )}
            {s.isbn && (
              <>
                ISBN <code>{s.isbn}</code>
              </>
            )}
          </p>
          <CitationActions s={s} />
          <small>
            Metadata · {s.metadata_status}　/　{human(s.access)}
          </small>
        </>
      ) : (
        <p>Local scientific basis · no specific paper attribution established</p>
      )}
    </div>
  );
}
function Review({ source: s }: { source: Source }) {
  return (
    <details>
      <summary>Review evidence · {s.review_date}</summary>
      {publication(s) && (
        <>
          <b>Formatted citation</b>
          <p>{s.citation}</p>
          <p>{s.discovery}</p>
        </>
      )}
      <p>{s.evidence}</p>
      <p>{s.notes}</p>
      <p>{s.rights}</p>
      <p>
        Independent scientific review pending. Bibliographic status does not change calculation
        support or calibration.
      </p>
    </details>
  );
}
function Reference({ link: l, find }: { link: ModelLink; find: (id: string) => void }) {
  const s = sourceFor(l);
  return (
    <section>
      <div className="actions relation">
        <b>{relationship(l)}</b>
        <span className="spacer" />
        <button onClick={() => find(s.source_id)}>View linked models</button>
      </div>
      <Citation source={s} />
      {'section_locator' in l && l.section_locator && <p>{l.section_locator}</p>}
      {'relationship' in l && <p className="relevance">{l.relationship}</p>}
      {l.original_locator && (
        <p className="sourceStatus caution">
          {l.original_locator} · {status(l.equation_status)}. Original expression unverified.
        </p>
      )}
      <Review source={s} />
    </section>
  );
}
export function Literature({ card, find }: { card: Card; find: (q: string) => void }) {
  const all = data.links.filter((l) => l.model_id === card.id);
  const references = all.filter((l) => publication(sourceFor(l)));
  const bases = all.filter((l) => 'implemented_expression' in l);
  const basis = bases[0];
  return (
    <article className="literature">
      <div className="actions">
        <code>
          {card.id} · v{card.version}
        </code>
        <span className="spacer" />
        <button onClick={() => find(card.id)}>Find in library</button>
      </div>
      <h1>Publications</h1>
      <p className="basisLine">
        Model basis · <b>{relationship(basis)}</b>
        {status(basis.equation_status) !== relationship(basis) &&
          ' · ' + status(basis.equation_status)}
      </p>
      {references.map((l) => (
        <Reference key={l.source_id} link={l} find={find} />
      ))}
      <h2>Scientific basis</h2>
      {bases
        .filter((l) => !publication(sourceFor(l)))
        .map((l) => (
          <Reference key={l.source_id} link={l} find={find} />
        ))}
      <h3>Implemented {card.evidence === 'observation_summary' ? 'rule' : 'expression'}</h3>
      {math(content[card.id][1].at(-1)!, 0)}
      <code className="literal">{basis.implemented_expression}</code>
      <h3>Model card reference</h3>
      <p>{basis.card_reference}</p>
      {bases.map((l) => (
        <div key={l.source_id}>
          <h3>{l.role === 'formula_origin' ? 'Project adaptation' : sourceFor(l).title}</h3>
          <p>{l.adaptation}</p>
          {l.discrepancy && <p className="caution">{l.discrepancy}</p>}
          <h3>Validity limits</h3>
          <p>{l.validity}</p>
          <small>{l.context}</small>
        </div>
      ))}
      <h3>Assumptions</h3>
      <p>{basis.assumptions}</p>
    </article>
  );
}

export function Library({
  initial,
  pages,
  visit,
}: {
  initial: string;
  pages: Page[];
  visit: (id: string) => void;
}) {
  const [query, search] = useState(initial),
    [kind, type] = useState(''),
    [state, filter] = useState(''),
    [role, choose] = useState('');
  const term = query.trim().toLowerCase();
  const exact = data.sources.find((s) => s.source_id === term);
  const matches = data.sources
    .flatMap((s) => {
      if ((kind && s.kind !== kind) || (exact && s !== exact)) return [];
      const terms = [
        s.title,
        s.kind,
        s.source_id,
        s.doi,
        s.journal,
        s.year,
        ...(s.authors || []),
        publication(s) ? s.citation + ' ' + (s.pmid || '') : '',
      ];
      const general = terms.join(' ').toLowerCase().includes(term);
      const relevant = links(s).filter((l) => {
        const model = l.model_id + ' ' + pages.find((p) => p.card.id === l.model_id)?.title;
        return (
          (!role || relationship(l) === role) &&
          (!state || state === l.equation_status) &&
          (general || model.toLowerCase().includes(term))
        );
      });
      return relevant.length ? [{ s, relevant }] : [];
    })
    .sort((a, b) => Number(publication(b.s)) - Number(publication(a.s)));
  return (
    <div className="library">
      <div className="filters">
        <h1>Literature Library</h1>
        <p role="status">
          Local registry {data.schema} · {pages.length} models · {matches.length} of{' '}
          {data.sources.length} sources and methods
        </p>
        <div className="actions">
          <label>
            Search
            <input
              type="search"
              aria-label="Search literature"
              placeholder="Title, author, DOI, ID or year"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <label>
            Source type
            <select value={kind} onChange={(e) => type(e.target.value)}>
              <option value="">All types</option>
              {kinds.map((k) => (
                <option value={k} key={k}>
                  {human(k)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Relationship
            <select value={role} onChange={(e) => choose(e.target.value)}>
              <option value="">All relationships</option>
              {roles.map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <label>
            Equation status
            <select value={state} onChange={(e) => filter(e.target.value)}>
              <option value="">All statuses</option>
              {states.map((k) => (
                <option value={k} key={k}>
                  {status(k)}
                </option>
              ))}
            </select>
          </label>
          <button
            onClick={() => {
              search('');
              type('');
              filter('');
              choose('');
            }}
          >
            Clear filters
          </button>
        </div>
      </div>
      <div className="sources" key={JSON.stringify([query, kind, state, role])}>
        {!kind && !role && !state && <Supplement term={term} />}
        {!matches.length && (
          <p role="status">
            No matching original model sources. Clear filters or search by model ID.
          </p>
        )}
        {matches.map(({ s, relevant }) => (
          <section className="source" key={s.source_id}>
            <Citation source={s} />
            <div>
              {[...new Set(relevant.map(relationship))].map((r) => (
                <div key={r}>
                  <b>{r}</b>
                  <p className={r === 'Direct formula origin' ? 'caution' : ''}>
                    {[
                      ...new Set(
                        relevant
                          .filter((l) => relationship(l) === r)
                          .map((l) => status(l.equation_status)),
                      ),
                    ].join(' · ')}
                  </p>
                  <div className="actions">
                    {relevant
                      .filter((l) => relationship(l) === r)
                      .map((l) => (
                        <button key={l.model_id} onClick={() => visit(l.model_id)}>
                          {l.model_id}
                        </button>
                      ))}
                  </div>
                </div>
              ))}
              <Review source={s} />
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
