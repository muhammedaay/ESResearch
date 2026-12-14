// Display coordinates are in canonical pitch units. No route back to the solver.
export type Mesh = { vertices: Float32Array; indices: Uint32Array };
export type Preview = {
  layers: Mesh[];
  triangles: number;
  pitch: number;
  bytes: number;
  ms: number;
  work: number;
  sites: number;
};
type Box = { shape: number[]; h: number; layers: { offset: number; shape: number[] }[] };
const demand = (ok: boolean, reason: string) => {
  if (!ok) throw Error(reason + ' · use the full voxel or capsule view.');
};
export function extract(box: Box, marks: Float32Array[], factor = 2): Preview {
  const start = performance.now();
  demand(
    marks.length === box.layers.length && marks.length > 0 && [2, 3, 4].includes(factor),
    'Missing visual geometry',
  );
  const pitch = 1 / factor;
  let sites = 0,
    work = 0,
    triangles = 0,
    bytes = 0,
    count = 0;
  const plans = box.layers.map(({ offset, shape }, k) => {
    const m = marks[k],
      dims = shape.map((x) => x * factor);
    demand(
      dims.every((v) => v > 0 && Number.isSafeInteger(v) && v <= 512) && m.length % 7 === 0,
      'Invalid visual grid',
    );
    const [nx, ny, nz] = dims;
    const total = (nx + 2) * (ny + 2) * (nz + 2);
    sites += total;
    demand(sites <= 2900000, 'Preview exceeds 2.9 million sites');
    const boxes = [];
    for (let i = 0; i < m.length; i += 7) {
      const [a, b, c, d, e, f, r] = m.subarray(i, i + 7);
      demand(
        ++count <= 4096 && [a, b, c, d, e, f, r].every(Number.isFinite) && r > 0,
        'Missing or invalid capsule data',
      );
      demand(r >= pitch, 'Under-resolved radius at visual pitch');
      const u = [a, b, c - offset],
        v = [d, e, f - offset],
        pad = r + 2 * pitch;
      const lo = u.map((x, j) => Math.max(1, Math.floor((Math.min(x, v[j]) - pad) * factor + 0.5)));
      const hi = u.map((x, j) =>
        Math.min(dims[j], Math.ceil((Math.max(x, v[j]) + pad) * factor + 0.5)),
      );
      work += hi.reduce((n, x, j) => n * Math.max(0, x - lo[j] + 1), 1);
      demand(work <= 45000000, 'Preview exceeds 45 million distance tests');
      boxes.push({ lo, hi, u, v, r });
    }
    return { offset, nx, ny, nz, total, boxes };
  });
  demand(count > 0, 'No intersecting capsules');
  const layers = plans.map(({ offset, nx, ny, nz, total, boxes }) => {
    const dx = nx + 2,
      dz = dx * (ny + 2),
      step = [1, dx, dz];
    // Narrow band around each segment. Exterior ghost values close the clipped slab.
    const field = new Float32Array(total).fill(2 * pitch);
    for (const { lo, hi, u, v, r } of boxes) {
      const [a, b, c] = u,
        [D, E, F] = v.map((x, i) => x - u[i]),
        norm = D * D + E * E + F * F;
      for (let z = lo[2]; z <= hi[2]; z++)
        for (let y = lo[1]; y <= hi[1]; y++)
          for (let x = lo[0]; x <= hi[0]; x++) {
            const X = (x - 0.5) * pitch - a,
              Y = (y - 0.5) * pitch - b,
              Z = (z - 0.5) * pitch - c;
            const t = norm ? Math.max(0, Math.min(1, (X * D + Y * E + Z * F) / norm)) : 0;
            const i = x + y * dx + z * dz;
            field[i] = Math.min(
              field[i],
              Math.sqrt((X - t * D) ** 2 + (Y - t * E) ** 2 + (Z - t * F) ** 2) - r,
            );
          }
    }
    const cells = new Int32Array(total).fill(-1);
    const offsets = [0, 1, dx, dx + 1, dz, dz + 1, dz + dx, dz + dx + 1];
    let n = 0,
      quads = 0;
    // Count dual vertices and faces before allocating any mesh buffer.
    for (let z = 0; z <= nz; z++)
      for (let y = 0; y <= ny; y++)
        for (let x = 0; x <= nx; x++) {
          const i = x + y * dx + z * dz,
            inside = field[i] < 0;
          for (let h = 1; h < 8; h++)
            if (field[i + offsets[h]] < 0 !== inside) {
              cells[i] = n++;
              break;
            }
          if (cells[i] >= 0)
            for (let k = 0; k < 3; k++) if (field[i + step[k]] < 0 !== inside) quads++;
        }
    bytes += n * 28 + quads * 24;
    triangles += 2 * quads;
    demand(
      bytes <= 24 * 1024 * 1024 && triangles <= 800000,
      'Preview mesh exceeds 24 MiB or 800k triangles',
    );
    const vertices = new Float32Array(n * 7),
      indices = new Uint32Array(quads * 6);
    let cursor = 0;
    function face(a: number, b: number, c: number) {
      if (Math.min(a, b, c) < 0) throw Error('Incomplete visual surface');
      indices[cursor++] = a;
      indices[cursor++] = b;
      indices[cursor++] = c;
      const p = 7 * a,
        q = 7 * b,
        l = 7 * c,
        V = vertices;
      const X = V[q] - V[p],
        Y = V[q + 1] - V[p + 1],
        Z = V[q + 2] - V[p + 2],
        U = V[l] - V[p],
        W = V[l + 1] - V[p + 1],
        T = V[l + 2] - V[p + 2];
      for (const j of [p, q, l]) {
        V[j + 3] += Y * T - Z * W;
        V[j + 4] += Z * U - X * T;
        V[j + 5] += X * W - Y * U;
      }
    }
    for (let z = 0; z <= nz; z++)
      for (let y = 0; y <= ny; y++)
        for (let x = 0; x <= nx; x++) {
          const i = x + y * dx + z * dz,
            id = cells[i];
          if (id < 0) continue;
          let X = 0,
            Y = 0,
            Z = 0,
            num = 0;
          for (let c = 0; c < 8; c++)
            for (let k = 0; k < 3; k++) {
              if (c & (1 << k)) continue;
              const j = i + offsets[c],
                l = field[j],
                h = field[j + step[k]];
              if (l < 0 === h < 0) continue;
              const t = l / (l - h);
              X += (c & 1) + (k === 0 ? t : 0);
              Y += ((c >> 1) & 1) + (k === 1 ? t : 0);
              Z += (c >> 2) + (k === 2 ? t : 0);
              num++;
            }
          const p = id * 7;
          vertices[p] = (x === 0 || x === nx ? x : x - 0.5 + X / num) * pitch;
          vertices[p + 1] = (y === 0 || y === ny ? y : y - 0.5 + Y / num) * pitch;
          vertices[p + 2] = offset + (z === 0 || z === nz ? z : z - 0.5 + Z / num) * pitch;
          // Short-range occupancy for contact shading, never included in metrics.
          let occ = 0;
          for (const s of [-3, 0, 3])
            for (const t of [-3, 0, 3])
              for (const u of [-3, 0, 3]) {
                if (
                  x + s > 0 &&
                  x + s <= nx &&
                  y + t > 0 &&
                  y + t <= ny &&
                  z + u > 0 &&
                  z + u <= nz &&
                  field[i + s + t * dx + u * dz] < 0
                )
                  occ++;
              }
          vertices[p + 6] = 1 - 0.022 * occ;
          for (let k = 0; k < 3; k++)
            if (field[i] < 0 !== field[i + step[k]] < 0) {
              const a = step[(k + 1) % 3],
                b = step[(k + 2) % 3],
                mid = cells[i - a - b];
              const left = cells[i - a],
                right = cells[i - b];
              if (field[i] < 0) {
                face(id, left, mid);
                face(id, mid, right);
              } else {
                face(id, right, mid);
                face(id, mid, left);
              }
            }
        }
    demand(cursor === indices.length && vertices.every(Number.isFinite), 'Invalid visual mesh');
    return { vertices, indices };
  });
  demand(triangles > 0, 'No surface at this pitch');
  return {
    layers,
    triangles,
    bytes,
    work,
    sites,
    pitch: box.h * pitch,
    ms: performance.now() - start,
  };
}
