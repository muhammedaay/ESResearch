import { extract } from './surface';
self.onmessage = ({ data }) => {
  try {
    const mesh = extract(data.box, data.marks);
    self.postMessage(mesh, {
      transfer: mesh.layers.flatMap((m) => [m.vertices.buffer, m.indices.buffer]),
    });
  } catch (e) {
    self.postMessage({ error: (e as Error).message });
  }
};
