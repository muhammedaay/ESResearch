export type Mode = 'teaching' | 'research';
export type Row = Record<string, string>;
export type Entry = {
  value: string | number | boolean | Row[] | null;
  source: string;
  origin: string;
  verification: string;
  kind?: string;
  basis?: string;
  original?: string;
  unit?: string;
  method?: string;
  reason?: string;
  ancestors?: string[];
  std_u?: string;
  limit?: string;
  temperature_ref?: string;
};
export type Inputs = Record<string, Entry>;
export type Field = {
  kind?: string;
  basis?: string;
  units?: string[];
  options?: string[];
  optional: boolean;
};
export type Card = {
  id: string;
  version: string;
  unit: string;
  evidence: string;
  equation: string;
  reference: string;
  assumptions: string;
};
export type Page = {
  title: string;
  group: string;
  card: Card;
  fields: Record<string, Field>;
  initial: Inputs;
};
export type Catalog = {
  pages: Record<string, Page>;
  origins: string[];
  states: string[];
  empty: string[];
  schema: string;
};
export type Bound = {
  lower: number | null;
  upper: number | null;
  lower_inclusive: boolean;
  upper_inclusive: boolean;
};
export type Output = {
  value: number | Bound | null;
  model: Card;
  unit: string;
  availability: string;
  support: string;
  evidence_class: string;
  calibration: string;
  reason: string | null;
  dependencies: Record<string, Partial<Entry>>;
  warnings: string[];
  limitations: string[];
  qualifiers: Row;
};
export type Snapshot = {
  input: { mode: Mode; synthetic: boolean; inputs: Inputs };
  calculation: {
    outputs: Record<string, Output>;
    normalized: Record<string, { value: number; unit: string }>;
  };
  science_sha256: string;
  input_sha256: string;
  record_sha256: string;
};
export const human = (s: string) =>
  s === 'teaching_only'
    ? 'Scenario only'
    : s.replaceAll('_', ' ').replace(/^./, (m) => m.toUpperCase());
export const fmt = (n: number) => Number(n.toPrecision(7)).toString();
export const display = (o: Output) => {
  const v = o.value;
  if (v === null) return 'No value';
  if (typeof v === 'number') return fmt(v) + ' ' + o.unit;
  if (v.upper === null && v.lower !== null)
    return (v.lower_inclusive ? '≥ ' : '> ') + fmt(v.lower) + ' ' + o.unit;
  if (v.lower === null && v.upper !== null)
    return (v.upper_inclusive ? '≤ ' : '< ') + fmt(v.upper) + ' ' + o.unit;
  return (
    (v.lower_inclusive ? '[' : '(') +
    (v.lower === null ? '−∞' : fmt(v.lower)) +
    ', ' +
    (v.upper === null ? '+∞' : fmt(v.upper)) +
    (v.upper_inclusive ? ']' : ')') +
    ' ' +
    o.unit
  );
};
export class Problem extends Error {
  constructor(
    message: string,
    readonly code = 'operation.failed',
    readonly category = 'operation',
    readonly field?: string,
  ) {
    super(message);
  }
}
let ticket = location.hash.slice(1);
history.replaceState(null, '', location.pathname);
const session = fetch('/api/session', {
  method: 'POST',
  headers: { Authorization: 'Bearer ' + ticket, 'Content-Type': 'application/json' },
  body: '{}',
})
  .then(async (r) => (r.ok ? (await r.json()).session : null))
  .catch(() => null);
ticket = '';
export async function request(action: string, body: object): Promise<Response> {
  const key = await session;
  if (!key)
    throw new Problem('Session expired. Restart the launcher.', 'session.expired', 'session');
  const res = await fetch('/api/' + action, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + key, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Problem(
      res.status === 401
        ? 'Session unavailable. Restart the launcher.'
        : data.error || 'Request failed. Check the local session.',
      data.code ?? 'http.' + res.status,
      res.status === 401
        ? 'session'
        : (data.category ?? (res.status === 409 ? 'expired' : 'operation')),
      data.field,
    );
  }
  return res;
}
export async function api<T>(action: string, body: object = {}): Promise<T> {
  return (await request(action, body)).json();
}

export const hidden = new Set(
  'validation_target void_validation_target ref_id test_id support_id ps_mat pet_mat ps_coupon pet_coupon'.split(
    ' ',
  ),
);
export function physical(inputs: Inputs): Inputs {
  return Object.fromEntries(
    Object.entries(inputs)
      .filter(([k, e]) => !hidden.has(k) && e.value != null)
      .map(([k, e]) => [
        k,
        {
          value: e.value,
          ...(e.unit
            ? { unit: e.unit.replace('µ', 'u').replace('³', '^3').replace('²', '^2') }
            : {}),
        },
      ]),
  ) as Inputs;
}
export function initial(p: Page, m: Mode): Inputs {
  return p.card.id === 'M05.field' ? structuredClone(p.initial) : {};
}
