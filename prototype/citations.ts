import data from './literature.json';

export type Source = (typeof data.sources)[number];
export type ModelLink = (typeof data.links)[number];
export type Publication = Extract<Source, { citation: string }>;
export function publication(source: Source): source is Publication {
  return 'citation' in source;
}

// Only canonical resolver links and reviewed, exact book sections may leave the app.
const sections = new Set([
  'https://openstax.org/books/university-physics-volume-1/pages/14-1-fluids-density-and-pressure',
]);
export function publicationUrl(s: Pick<Source, 'kind' | 'doi' | 'url'>) {
  if (s.kind === 'textbook' && s.doi === null && s.url && sections.has(s.url)) return s.url;
  if (
    s.kind !== 'paper' ||
    !s.doi ||
    !/^10\.\d{4,9}\/[A-Za-z0-9][A-Za-z0-9._();-]*(?:\/[A-Za-z0-9][A-Za-z0-9._();-]*)*$/.test(s.doi)
  )
    return null;
  const href = 'https://doi.org/' + s.doi;
  return href === s.url && new URL(href).href === href ? href : null;
}
export function sourceFor(link: ModelLink) {
  return data.sources.find((s) => s.source_id === link.source_id)!;
}
export function originFor(id: string) {
  const origin = data.links.find((l) => l.model_id === id && l.role === 'formula_origin');
  return origin ? publicationUrl(sourceFor(origin)) : null;
}
export function relationship(l: ModelLink) {
  if (l.role === 'formula_origin') return 'Direct formula origin';
  if (l.role === 'related_research') return 'Related research';
  if (l.role === 'operational_definition') return 'Operational definition';
  return sourceFor(l).kind === 'project_derivation'
    ? 'Project-derived expression'
    : 'Foundational reference';
}
