// Presentation only. Keep raw values, uncertainty bounds and record units untouched.
const scales: Record<string, [number, string][]> = {
  m: [
    [1, 'm'],
    [1e-3, 'mm'],
    [1e-6, 'µm'],
    [1e-9, 'nm'],
  ],
  kg: [
    [1, 'kg'],
    [1e-3, 'g'],
    [1e-6, 'mg'],
    [1e-9, 'µg'],
  ],
  'm³': [
    [1, 'm³'],
    [1e-3, 'L'],
    [1e-6, 'mL'],
    [1e-9, 'µL'],
    [1e-12, 'nL'],
    [1e-15, 'pL'],
  ],
  'm²': [
    [1, 'm²'],
    [1e-6, 'mm²'],
    [1e-12, 'µm²'],
  ],
  Pa: [
    [1e6, 'MPa'],
    [1e3, 'kPa'],
    [1, 'Pa'],
  ],
  'Pa s': [
    [1, 'Pa s'],
    [1e-3, 'mPa·s'],
  ],
  s: [
    [1, 's'],
    [0.001, 'ms'],
    [1e-6, 'µs'],
    [1e-9, 'ns'],
  ],
};
export function engineering(x: number, unit: string) {
  if (!Number.isFinite(x)) return 'Unavailable';
  if (x === 0) return '0 ' + unit;
  const options = scales[unit];
  function rounded(v: number) {
    const y = Number(v.toPrecision(6));
    return Number.isFinite(y) ? y : v;
  }
  if (!options || Math.abs(x) < options[options.length - 1][0] * 0.001 || Math.abs(x) >= 1e12)
    return rounded(x) + ' ' + unit;
  const [k, u] =
    options.find(([a]) => Math.abs(rounded(x / a)) >= 1) ?? options[options.length - 1];
  return rounded(x / k) + ' ' + u;
}
export const exportHint = (label: string) =>
  /ZIP/i.test(label)
    ? 'Reproducibility bundle · check included fields and checksums'
    : /SVG/.test(label)
      ? 'Vector figure · save to your browser download location'
      : /JSON/.test(label)
        ? 'Scientific record · original units and study metadata'
        : 'Numerical table · retain the manifest with this file';
