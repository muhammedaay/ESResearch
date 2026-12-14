import { hidden, Catalog, Entry, Inputs, Page, Field, Row, human } from './domain';
function choice(label: string, v: string, items: string[], edit: (s: string) => void) {
  return (
    <select aria-label={label} value={v} onChange={(e) => edit(e.target.value)}>
      {!items.includes(v) && <option value={v}>{v || 'Select…'}</option>}
      {items.map((s) => (
        <option key={s} value={s}>
          {s === 'true' ? 'Yes' : s === 'false' ? 'No' : s}
        </option>
      ))}
    </select>
  );
}
function Sequence({
  name,
  rows,
  times,
  edit,
}: {
  name: string;
  rows: Row[];
  times: string[];
  edit: (r: Row[]) => void;
}) {
  const checks = name === 'checks',
    keys = checks ? ['at', 'outcome'] : ['start', 'stop'];
  return (
    <>
      <p>{checks ? 'Time → outcome' : 'Start → stop'} · in order</p>
      {rows.map((r, i) => (
        <div className="row" key={i}>
          {keys.map((k) => (
            <span key={k}>
              {choice(
                k + ' ' + (i + 1),
                r[k],
                k === 'outcome' ? ['fail', 'pass', 'missing'] : times,
                (v) => edit(rows.map((x, j) => (i === j ? { ...x, [k]: v } : x))),
              )}
            </span>
          ))}
          <button
            aria-label={'Remove row ' + (i + 1)}
            onClick={() => edit(rows.filter((_, j) => j !== i))}
          >
            −
          </button>
        </div>
      ))}
      <button
        disabled={rows.length >= 100}
        onClick={() =>
          edit([
            ...rows,
            checks ? ({ at: '', outcome: 'missing' } as Row) : ({ start: '', stop: '' } as Row),
          ])
        }
      >
        Add row
      </button>
    </>
  );
}
export function Editor({
  cat,
  page,
  inputs,
  change,
  studio,
}: {
  studio?: { labels: Record<string, string>; times: string[]; errors: Record<string, string> };
  cat: Catalog;
  page: Page;
  inputs: Inputs;
  change: (d: Inputs) => void;
}) {
  const times = studio?.times || Object.keys(inputs).filter((k) => k.startsWith('elapsed.'));
  const repeat = studio
    ? ''
    : page.card.id === 'M01.wt'
      ? 'component.'
      : page.card.id.startsWith('M03.')
        ? 'elapsed.'
        : '';
  const spec = (k: string) =>
    page.fields[k] || {
      ...page.fields[repeat === 'elapsed.' ? 'elapsed.t0' : 'component.solvent'],
      optional: true,
    };
  function fresh(k: string, d: Field): Entry {
    const value = k === 'checks' || k === 'mixing' ? [] : '';
    return {
      value,
      origin: 'assumed',
      verification: 'provisional',
      source: 'SYN-' + k,
      ...(d.units ? { kind: d.kind, basis: d.basis, unit: d.units[0], original: '' } : {}),
    };
  }
  return (
    <>
      {[...new Set([...Object.keys(page.fields), ...Object.keys(inputs)])].map((k) => {
        if (hidden.has(k)) return null;
        const d = spec(k),
          present = inputs[k],
          f = present || fresh(k, d),
          label =
            studio?.labels[k] ||
            (
              {
                fresh_siblings: 'Fresh, distinct coupons from one parent',
                datum: 'Pressure reference level',
                rule: 'Endpoint criterion',
              } as Record<string, string>
            )[k] ||
            human(k),
          numeric = !!d.units,
          empty = f && cat.empty.includes(f.verification);
        const patch = (a: Partial<Entry>) => change({ ...inputs, [k]: { ...f, ...a } });
        function update(value: Entry['value'], unit = f.unit) {
          patch({
            value,
            ...(numeric ? { unit, original: String(value) + ' ' + unit } : {}),
            ...(f.origin === 'observed' || f.verification === 'verified'
              ? { origin: 'assumed', verification: 'provisional', source: 'SYN-edit-' + k }
              : {}),
          });
        }
        const text = (title: string, v: string, edit: (s: string) => void) => (
          <input
            aria-label={title}
            maxLength={240}
            value={v}
            onChange={(e) => edit(e.target.value)}
          />
        );
        return (
          <div className="field" data-field={k} key={k}>
            <div className="row">
              <b>{label}</b>
              <span className="spacer" />
              {!studio && <small>{d.optional ? 'Route / optional' : 'Required'}</small>}
              <button
                className="plain"
                hidden={!present}
                aria-label={(present ? 'Omit ' : 'Include ') + k}
                onClick={() => {
                  const n = { ...inputs };
                  if (present) delete n[k];
                  else n[k] = fresh(k, d);
                  change(n);
                }}
              >
                {present ? '−' : 'Add'}
              </button>
            </div>
            {f && (
              <>
                {studio?.errors[k] && <p role="alert">{studio.errors[k]}</p>}
                {!studio && d.basis && <p>{human(d.basis)}</p>}
                {empty ? (
                  <p>No value · {human(f.verification)}</p>
                ) : Array.isArray(f.value) ? (
                  <Sequence name={k} rows={f.value} times={times} edit={(v) => update(v)} />
                ) : d.options?.length ? (
                  choice(k, String(f.value), d.options, (s) =>
                    update(s === 'true' ? true : s === 'false' ? false : s),
                  )
                ) : (
                  <div className="inputs">
                    {text(k, String(f.value ?? ''), (s) => update(s))}
                    {d.units &&
                      choice(k + ' unit', f.unit!, d.units, (s) => {
                        if (
                          f.value === '' ||
                          confirm('Reinterpret ' + f.value + ' as ' + s + ' without converting?')
                        )
                          update(f.value, s);
                      })}
                  </div>
                )}
                {numeric && !empty && String(f.value).includes(',') && (
                  <strong>Use a decimal point.</strong>
                )}
              </>
            )}
          </div>
        );
      })}
      {repeat && (
        <div className="row">
          <button
            disabled={Object.keys(inputs).length >= 79}
            onClick={() => {
              const k =
                repeat +
                't' +
                Array.from({ length: 81 }, (_, n) => n).find(
                  (n) => !inputs[repeat + 't' + n] && !page.fields[repeat + 't' + n],
                );
              change({ ...inputs, [k]: fresh(k, spec(k)) });
            }}
          >
            Add {repeat.slice(0, -1)}
          </button>
        </div>
      )}
    </>
  );
}
