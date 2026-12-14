import type { Preview } from './surface';
import { useEffect, useRef, useState } from 'react';
import { fmt } from './domain';

export type Viewer = {
  faces: string[];
  continuous: { total: number; cap: number; buffers: string[] };
  colors: string[];
  mask: string;
  faceCounts: number[];
  stride: number;
};
export type Box = {
  h: number;
  shape: number[];
  layers: { offset: number; shape: number[]; label: string }[];
};
export const planes = ['XY', 'XZ', 'YZ'];
const decode = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const home = { yaw: 0.57, pitch: 0.57, x: 0, y: 0, zoom: 1 };
const dot = (v: number[], u: number[]) => v.reduce((sum, x, i) => sum + x * u[i], 0);
type Props = {
  box: Box;
  data: Viewer;
  visible: boolean[];
  plane: number;
  slice: number;
  cut: boolean;
};
const vertex = `#version 300 es
precision highp float;
layout(location=0) in vec4 cell;
uniform vec3 halfBox,rightAxis,upAxis,front;
uniform vec2 scale,pan;
uniform vec3 tint;
out vec3 color;
void main(){
 int side=int(cell.w);
 int axis=side/2;
 vec3 n=vec3(0.);
 n[axis]=side%2==0?-1.:1.;
 int j=gl_VertexID;
 vec3 v=cell.xyz+vec3(.5)+.5*n-halfBox;
 v[(axis+1)%3]+=j==0||j==3||j==5?-.5:.5;
 v[(axis+2)%3]+=j==0||j==1||j==3?-.5:.5;
 float z=dot(v,front)/length(halfBox);
 gl_Position=vec4(vec2(dot(v,rightAxis),dot(v,upAxis))*scale+pan,-z*.9,1.);
 float luminosity=.51+.30*dot(n,normalize(vec3(-.24,-.52,1.0)))+.18*abs(dot(n,front));
 color=tint*luminosity*(.92+.22*z);
}`;
const fragment = `#version 300 es
precision highp float;
in vec3 color;
out vec4 pixel;
void main(){pixel=vec4(color,1.);}`;

// Per-instance screen rectangle around the projected segment. Units are voxel pitches.
const capsuleVertex = `#version 300 es
precision highp float;
layout(location=0) in vec3 endpointA;
layout(location=1) in vec3 endpointB;
layout(location=2) in float radius;
uniform vec3 halfBox,rightAxis,upAxis;
uniform vec2 scale,pan;
flat out vec3 a,b;
flat out float r;
out vec3 base;
vec2 project(vec3 q){return vec2(dot(q,rightAxis),dot(q,upAxis));}
void main(){
 a=endpointA-halfBox;b=endpointB-halfBox;r=radius;
 vec2 u=project(a),v=project(b),d=v-u;
 vec2 t=length(d)>1.e-6?normalize(d):vec2(1.,0.);
 int i=gl_VertexID;
 vec2 p=(i==0||i==3||i==5?u-r*t:v+r*t)+vec2(-t.y,t.x)*(i==0||i==1||i==3?-r:r);
 base=rightAxis*p.x+upAxis*p.y;
 gl_Position=vec4(p*scale+pan,0.,1.);
}`;
const capsuleFragment = `#version 300 es
precision highp float;
flat in vec3 a,b;
flat in float r;
in vec3 base;
uniform vec3 halfBox,front,tint,upAxis,rightAxis;
uniform vec2 slab;
out vec4 pixel;
// Intersect the ray base+t*front with slab bounds and the union of both
// endpoint balls and the finite cylinder. This union is convex.
void main(){
 vec3 lo=-halfBox,hi=halfBox;
 lo.z=slab.x-halfBox.z; hi.z=slab.y-halfBox.z;
 vec3 face=vec3(0.);
 float nearBox=-1.e8,farBox=1.e8;
 for(int k=0;k<3;k++){
  if(abs(front[k])<1.e-7){if(base[k]<lo[k]||base[k]>hi[k])discard;}
  else{
   float x=(lo[k]-base[k])/front[k],y=(hi[k]-base[k])/front[k];
   nearBox=max(nearBox,min(x,y));
   if(max(x,y)<farBox){farBox=max(x,y);face=vec3(0.);face[k]=sign(front[k]);}
  }
 }
 if(nearBox>farBox)discard;
 float l=length(b-a);
 vec3 axis=l>0.?(b-a)/l:vec3(0.,0.,1.);
 vec3 q=base-a;
 float u=dot(q,axis),v=dot(front,axis);
 vec3 p=q-u*axis,d=front-v*axis;
 float low=1.e8, high=-1.e8;
 float dd=dot(d,d);
 if(dd>1.e-12){
   float t=-dot(p,d)/dd;
   vec3 w=p+t*d;
   float det=r*r-dot(w,w);
   if(det>=0.){
    float ext=sqrt(det/dd);
    low=t-ext;high=t+ext;
    if(abs(v)>1.e-7){
     float x=-u/v,y=(l-u)/v;
     low=max(low,min(x,y));high=min(high,max(x,y));
    }else if(u<0.||u>l)low=1.e8;
    if(low>high){low=1.e8;high=-1.e8;}
   }
 }else if(dot(p,p)<=r*r){ low=min(-u/v,(l-u)/v);high=max(-u/v,(l-u)/v); }
 for(int j=0;j<2;j++){
  vec3 m=(j==0?a:b)-base;
  float t=dot(m,front);
  vec3 delta=m-t*front;
  float disc=r*r-dot(delta,delta);
  if(disc>=0.){float e=sqrt(disc);low=min(low,t-e);high=max(high,t+e);}
 }
 float t=min(farBox,high);
 if(t<max(low,nearBox)) discard;
 vec3 s=q+t*front;
 vec3 n=high>farBox?face:normalize(s-axis*clamp(dot(s,axis),0.,l));
 float z=t/length(halfBox);
 gl_FragDepth=.5-.45*z;
 vec3 light=normalize(front*.72+upAxis*.8-rightAxis*.42);
 float diffuse=max(dot(n,light),0.);
 float sheen=pow(max(0.,dot(n,normalize(front+light))),24.);
 pixel=vec4(tint*(.31+.62*diffuse+.15*max(0.,dot(n,front)))*(.91+.25*z)+vec3(.22)*sheen,1.);
}`;

const netVertex = `#version 300 es
precision highp float;
layout(location=0) in vec3 pos;
layout(location=1) in vec3 normal;
layout(location=2) in float shade;
uniform vec3 halfBox,rightAxis,upAxis,front;
uniform vec2 scale,pan;
out vec3 N;
out float depth,occlusion;
void main(){
 vec3 r=pos-halfBox;
 depth=dot(r,front)/length(halfBox);
 gl_Position=vec4(vec2(dot(r,rightAxis),dot(r,upAxis))*scale+pan,-.9*depth,1.);
 N=vec3(dot(normal,rightAxis),dot(normal,upAxis),dot(normal,front));
 occlusion=shade;
}`;
const netFragment = `#version 300 es
precision highp float;
uniform vec3 tint;
in vec3 N;
in float depth,occlusion;
out vec4 pixel;
void main(){
 vec3 n=normalize(N+vec3(0.,0.,1e-8));
 vec3 key=normalize(vec3(-.45,.65,.72));
 float side=max(dot(n,normalize(vec3(.85,.35,-.15))),0.);
 float light=.33+.65*max(dot(n,key),0.)+.23*side;
 float sheen=.17*pow(max(dot(n,normalize(key+vec3(0,0,1))),0.),14.);
 vec3 base=mix(tint,vec3(.88,.92,.94),.18);
 pixel=vec4((base*light+sheen)*occlusion*(.92+.35*depth),1.);
}`;
function engine(
  canvas: HTMLCanvasElement,
  data: Viewer,
  box: Box,
  smooth: boolean,
  mesh?: Preview,
) {
  const g = canvas.getContext('webgl2', {
    alpha: true,
    antialias: true,
    preserveDrawingBuffer: true,
  });
  if (!g) throw Error();
  const program = g.createProgram()!;
  for (const [type, src] of [
    [g.VERTEX_SHADER, mesh ? netVertex : smooth ? capsuleVertex : vertex],
    [g.FRAGMENT_SHADER, mesh ? netFragment : smooth ? capsuleFragment : fragment],
  ] as const) {
    const s = g.createShader(type)!;
    g.shaderSource(s, src);
    g.compileShader(s);
    if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw Error();
    g.attachShader(program, s);
    g.deleteShader(s);
  }
  g.linkProgram(program);
  if (!g.getProgramParameter(program, g.LINK_STATUS)) throw Error();
  g.useProgram(program);
  g.enable(g.DEPTH_TEST);
  g.enableVertexAttribArray(0);
  g.vertexAttribDivisor(0, 1);
  const buffers = (smooth ? data.continuous.buffers : data.faces).map((f, i) => {
    const bytes = mesh ? mesh.layers[i].vertices : decode(f),
      buffer = g.createBuffer();
    g.bindBuffer(g.ARRAY_BUFFER, buffer);
    g.bufferData(g.ARRAY_BUFFER, bytes, g.STATIC_DRAW);
    const tint = data.colors[i]
      .slice(1)
      .match(/../g)!
      .map((x) => parseInt(x, 16) / 255);
    const elements = mesh ? g.createBuffer() : null;
    if (mesh) {
      g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, elements);
      g.bufferData(g.ELEMENT_ARRAY_BUFFER, mesh.layers[i].indices, g.STATIC_DRAW);
    }
    return {
      elements,
      buffer,
      count: mesh ? mesh.layers[i].indices.length : bytes.length / (smooth ? 28 : 4),
      tint,
    };
  });
  const loc = (k: string) => g.getUniformLocation(program, k);
  return {
    dispose() {
      buffers.forEach((b) => {
        g.deleteBuffer(b.buffer);
        g.deleteBuffer(b.elements);
      });
      g.deleteProgram(program);
    },
    draw(
      visible: boolean[],
      half: number[],
      right: number[],
      up: number[],
      front: number[],
      scale: number[],
      pan: number[],
    ) {
      g.viewport(0, 0, canvas.width, canvas.height);
      g.clearColor(0, 0, 0, 0);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      g.uniform3fv(loc('halfBox'), half);
      g.uniform3fv(loc('rightAxis'), right);
      g.uniform3fv(loc('upAxis'), up);
      g.uniform3fv(loc('front'), front);
      g.uniform2fv(loc('scale'), scale);
      g.uniform2fv(loc('pan'), pan);
      buffers.forEach((b, i) => {
        if (visible[i]) {
          g.uniform3fv(loc('tint'), b.tint);
          g.bindBuffer(g.ARRAY_BUFFER, b.buffer);
          if (mesh) {
            g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, b.elements);
            for (let j = 0; j < 3; j++) {
              g.enableVertexAttribArray(j);
              g.vertexAttribDivisor(j, 0);
              g.vertexAttribPointer(j, j === 2 ? 1 : 3, g.FLOAT, false, 28, j * 12);
            }
            g.drawElements(g.TRIANGLES, b.count, g.UNSIGNED_INT, 0);
            return;
          }
          if (smooth) {
            const layer = box.layers[i];
            g.uniform2f(loc('slab'), layer.offset, layer.offset + layer.shape[2]);
            for (let k = 0; k < 3; k++) {
              g.enableVertexAttribArray(k);
              g.vertexAttribDivisor(k, 1);
              g.vertexAttribPointer(k, k === 2 ? 1 : 3, g.FLOAT, false, 28, k * 12);
            }
          } else {
            g.disableVertexAttribArray(1);
            g.disableVertexAttribArray(2);
            g.vertexAttribPointer(0, 4, g.UNSIGNED_BYTE, false, 4, 0);
          }
          g.drawArraysInstanced(g.TRIANGLES, 0, 6, b.count);
        }
      });
      if (g.getError() !== g.NO_ERROR) throw Error();
    },
  };
}

export function Volume({ box, data, visible, plane, slice, cut }: Props) {
  const ref = useRef<HTMLCanvasElement>(null),
    frame = useRef<HTMLDivElement>(null),
    renderer = useRef<ReturnType<typeof engine> | undefined>(undefined),
    drag = useRef<{ x: number; y: number; pan: boolean } | undefined>(undefined);
  const [fallback, unavailable] = useState(false),
    [cam, set] = useState(home),
    [wantSmooth, mode] = useState(true),
    [move, panMode] = useState(false),
    [sz, resize] = useState([640, 420]);
  const pending = useRef<Worker | null>(null);
  const [busy, working] = useState(false),
    [notice, say] = useState(''),
    [preview, setMesh] = useState<{ source: Viewer; mesh: Preview }>();
  const mesh = preview?.source === data ? preview.mesh : undefined;
  const [refined, show] = useState(false);
  const surface = refined ? mesh : undefined;
  function stop() {
    pending.current?.terminate();
    pending.current = null;
    working(false);
  }
  useEffect(() => {
    setMesh(undefined);
    show(false);
    say('');
    working(false);
    return () => {
      pending.current?.terminate();
      pending.current = null;
    };
  }, [data]);
  function refine() {
    if (mesh) {
      show(true);
      return;
    }
    stop();
    say('');
    working(true);
    const worker = new Worker(new URL('./mesh.worker.ts', import.meta.url), { type: 'module' });
    pending.current = worker;
    worker.onmessage = (e) => {
      if (pending.current !== worker) return;
      stop();
      if (e.data.error) {
        say(e.data.error);
        return;
      }
      setMesh({ source: data, mesh: e.data });
      show(true);
    };
    worker.onerror = () => {
      if (pending.current === worker) {
        stop();
        say('Surface worker unavailable · use original views');
      }
    };
    const marks = data.continuous.buffers.map((s) => new Float32Array(decode(s).buffer));
    worker.postMessage(
      { box, marks },
      marks.map((m) => m.buffer),
    );
  }
  function original(v: boolean) {
    stop();
    say('');
    show(false);
    mode(v);
  }
  const smooth = !surface && wantSmooth && !!data.continuous.buffers.length;
  const [w, h] = sz,
    half = box.shape.map((v) => v / 2);
  const c = Math.cos(cam.yaw),
    s = Math.sin(cam.yaw),
    e = Math.sin(cam.pitch),
    f = Math.cos(cam.pitch);
  const right = [c, s, 0],
    up = [-s * e, c * e, f],
    front = [s * f, -c * f, e];
  const fixedWidth = Math.hypot(box.shape[0], box.shape[1]);
  const unit =
    0.82 * Math.min(w / fixedWidth, h / (0.54 * fixedWidth + 0.85 * box.shape[2])) * cam.zoom;
  const center = [w / 2 + cam.x, h / 2 + cam.y - 3];
  const project = (v: number[]) => [
    center[0] + unit * dot(right, v),
    center[1] - unit * dot(up, v),
  ];
  const corners = Array.from({ length: 8 }, (_, i) => half.map((n, j) => (i & (1 << j) ? n : -n)));
  const axis = 2 - plane;
  const poly = [0, 1, 3, 2]
    .map((i) => {
      const v = [...half];
      v[axis] = slice + 0.5 - half[axis];
      v[(axis + 1) % 3] *= i & 1 ? 1 : -1;
      v[(axis + 2) % 3] *= i & 2 ? 1 : -1;
      return project(v).join(',');
    })
    .join(' ');
  const scaleLength =
    box.h * Math.min(Math.max(0.01, Math.round(Math.min(w * 0.18, 96) / unit)), 100 / unit);
  function zoom(factor: number) {
    set((o) => ({ ...o, zoom: Math.max(0.35, Math.min(10, o.zoom * factor)) }));
  }
  function shift(x: number, y: number, pan: boolean) {
    set((o) =>
      pan
        ? { ...o, x: o.x + x, y: o.y + y }
        : {
            ...o,
            yaw: o.yaw - x * 0.009,
            pitch: Math.min(1.56, Math.max(-1.56, o.pitch + y * 0.009)),
          },
    );
  }
  useEffect(() => {
    const node = frame.current!,
      canvas = ref.current!;
    const obs = new ResizeObserver(() =>
      resize([Math.max(1, node.clientWidth), Math.max(1, node.clientHeight)]),
    );
    obs.observe(node);
    function fail() {
      unavailable(true);
    }
    function wheel(e: WheelEvent) {
      e.preventDefault();
      zoom(Math.exp(-e.deltaY * 0.002));
    }
    canvas.addEventListener('webglcontextlost', fail);
    node.addEventListener('wheel', wheel, { passive: false });
    try {
      renderer.current = engine(canvas, data, box, smooth, surface);
      unavailable(false);
    } catch {
      fail();
    }
    return () => {
      obs.disconnect();
      renderer.current?.dispose();
      renderer.current = undefined;
      canvas.removeEventListener('webglcontextlost', fail);
      node.removeEventListener('wheel', wheel);
    };
  }, [data, smooth, surface]);
  useEffect(() => {
    const canvas = ref.current!;
    if (fallback) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2, 2048 / Math.max(w, h));
    const a = Math.round(w * ratio),
      b = Math.round(h * ratio);
    if (a !== canvas.width || b !== canvas.height) {
      canvas.width = a;
      canvas.height = b;
    }
    try {
      renderer.current?.draw(
        visible,
        half,
        right,
        up,
        front,
        [(2 * unit) / w, (2 * unit) / h],
        [(2 * center[0]) / w - 1, 1 - (2 * center[1]) / h],
      );
    } catch {
      unavailable(true);
    }
  }, [cam, sz, visible, data, fallback, smooth, surface]);
  return (
    <div className="vol">
      <div className="mbar">
        <b>3D</b>
        <button aria-pressed={!surface && !smooth} onClick={() => original(false)}>
          Voxel union
        </button>
        <button
          disabled={!data.continuous.buffers.length}
          aria-pressed={smooth}
          onClick={() => original(true)}
        >
          Smooth fibers
        </button>
        <button
          disabled={!data.continuous.buffers.length}
          aria-pressed={!!surface}
          title="Display only · half-pitch signed distance sampling of the same capsule union"
          onClick={refine}
        >
          Refined surface
        </button>
        {busy && (
          <button
            onClick={() => {
              stop();
              say('Surface cancelled');
            }}
          >
            Cancel surface
          </button>
        )}
        {notice && <small role="status">{notice}</small>}
        <span className="spacer" />
        <button aria-pressed={!move} onClick={() => panMode(false)}>
          Orbit
        </button>
        <button aria-pressed={move} onClick={() => panMode(true)}>
          Pan
        </button>
        <button aria-label="Zoom out" onClick={() => zoom(1 / 1.25)}>
          −
        </button>
        <button aria-label="Zoom in" onClick={() => zoom(1.25)}>
          +
        </button>
        <button onClick={() => set(home)}>Reset view</button>
      </div>
      <div
        ref={frame}
        className="volstage"
        tabIndex={0}
        role="application"
        aria-label="Voxel camera. Arrows orbit, Shift and arrows pan, plus and minus zoom, Home resets."
        onKeyDown={(e) => {
          if (e.key === 'Home') set(home);
          else if (e.key === '+' || e.key === '=') zoom(1.25);
          else if (e.key === '-') zoom(0.8);
          else if (e.key.startsWith('Arrow'))
            shift(
              e.key === 'ArrowLeft' ? -12 : e.key === 'ArrowRight' ? 12 : 0,
              e.key === 'ArrowUp' ? -12 : e.key === 'ArrowDown' ? 12 : 0,
              e.shiftKey || move,
            );
          else return;
          e.preventDefault();
        }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = {
            x: e.clientX,
            y: e.clientY,
            pan: move || e.shiftKey || e.button === 1,
          };
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
          shift(e.clientX - d.x, e.clientY - d.y, d.pan);
          d.x = e.clientX;
          d.y = e.clientY;
        }}
        onPointerUp={() => (drag.current = undefined)}
        onPointerCancel={() => (drag.current = undefined)}
        onLostPointerCapture={() => (drag.current = undefined)}
        onDoubleClick={() => set(home)}
      >
        <canvas ref={ref} aria-label="WebGL2 morphology" />
        {fallback ? (
          <div className="mfail">
            3D unavailable · WebGL2 disabled or lost. Inspect the full-resolution sections below.
            Metrics and downloads remain available.
          </div>
        ) : (
          <>
            <svg width={w} height={h} aria-hidden="true">
              {corners.flatMap((v, i) =>
                [0, 1, 2]
                  .filter((k) => !(i & (1 << k)))
                  .map((k) => {
                    const a = project(v),
                      b = project(corners[i | (1 << k)]);
                    return (
                      <line
                        data-edge={i + '-' + k}
                        key={i + '-' + k}
                        x1={a[0]}
                        y1={a[1]}
                        x2={b[0]}
                        y2={b[1]}
                        stroke="#91c4e4"
                        opacity=".48"
                        strokeDasharray="4 3"
                      />
                    );
                  }),
              )}
              {cut && (
                <polygon
                  points={poly}
                  fill="#efbc5d"
                  fillOpacity=".12"
                  stroke="#ffc660"
                  strokeWidth="1.6"
                />
              )}
              {['X', 'Y', 'Z'].map((name, i) => (
                <g
                  key={name}
                  transform={'translate(47 ' + (h - 47) + ')'}
                  fill={['#ef996d', '#96dc99', '#78c9ff'][i]}
                >
                  <line
                    x2={right[i] * 28}
                    y2={-up[i] * 28}
                    stroke="currentColor"
                    style={{ color: ['#ef996d', '#96dc99', '#78c9ff'][i] }}
                    strokeWidth="2"
                  />
                  <text x={right[i] * 37} y={-up[i] * 37 + 4} textAnchor="middle">
                    {name}
                  </text>
                </g>
              ))}
              <path
                d={
                  'M' +
                  (w - 23 - (scaleLength / box.h) * unit) +
                  ' ' +
                  (h - 22) +
                  'v6m0 -3h' +
                  (scaleLength / box.h) * unit +
                  'm0 -3v6'
                }
                stroke="#dce9ec"
                strokeWidth={2}
                fill="none"
              />
              <text x={w - 23} y={h - 30} fill="#dce9ec" textAnchor="end">
                {fmt(scaleLength)} µm
              </text>
            </svg>
            <div className="smoothnote">
              {surface
                ? 'Display only · h/2 · pitch ' +
                  fmt(surface.pitch) +
                  ' µm · full box · slab clipped · sections use original h'
                : smooth
                  ? 'Continuous marks · overlap allowed · sections and metrics use voxels'
                  : !data.continuous.buffers.length
                    ? 'Smooth unavailable · exceeds ' + data.continuous.cap + ' marks'
                    : ''}
            </div>
            <div
              className="volnote"
              data-mesh={
                surface
                  ? JSON.stringify([
                      surface.triangles,
                      surface.bytes,
                      surface.sites,
                      surface.work,
                      surface.ms,
                    ])
                  : undefined
              }
            >
              {surface
                ? 'REFINED · ' +
                  surface.triangles +
                  ' triangles · ' +
                  Math.round(surface.ms) +
                  ' ms'
                : smooth
                  ? 'CAPSULES · ' + data.continuous.total
                  : data.stride === 1
                    ? 'VOXEL FACES'
                    : 'PREVIEW · 1 IN ' + data.stride + ' FACES'}
              {'  |  '}
              {box.shape.join(' × ')}　 h {fmt(box.h)} µm
            </div>
            {visible.some(Boolean) &&
              !(surface || smooth ? data.continuous.buffers : data.faces).some(
                (v, i) => visible[i] && v.length > 0,
              ) && (
                <div className="mfail">
                  No visible geometry · check occupancy and layer visibility
                </div>
              )}
            {!visible.some(Boolean) && <div className="mfail">All layers hidden</div>}
            <div className="mcamera">
              {Math.round((cam.yaw * 180) / Math.PI)}° / {Math.round((cam.pitch * 180) / Math.PI)}°
              · {fmt(cam.zoom)}×
            </div>
          </>
        )}
      </div>
    </div>
  );
}
export function Slice({
  box,
  data,
  plane,
  slice,
  active,
  select,
}: {
  box: Box;
  data: Viewer;
  plane: number;
  slice: number;
  active: boolean;
  select: () => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [nx, ny, nz] = box.shape,
    w = plane === 2 ? ny : nx,
    h = plane === 0 ? ny : nz;
  useEffect(() => {
    const ctx = canvas.current!.getContext('2d')!;
    const bytes = decode(data.mask),
      im = ctx.createImageData(w, h);
    const colors = data.colors.map((c) =>
      c
        .slice(1)
        .match(/../g)!
        .map((s) => parseInt(s, 16)),
    );
    const tint = box.layers.flatMap((a, i) => Array(a.shape[2]).fill(colors[i]));
    for (let j = 0; j < h; j++)
      for (let i = 0; i < w; i++) {
        const [x, y, z] = plane === 0 ? [i, j, slice] : plane === 1 ? [i, slice, j] : [slice, i, j];
        const k = (z * ny + y) * nx + x;
        if (bytes[k >> 3] & (1 << k % 8)) im.data.set([...tint[z], 255], ((h - j - 1) * w + i) * 4);
      }
    ctx.putImageData(im, 0, 0);
  }, [box, data, slice, plane]);
  return (
    <button
      onClick={select}
      aria-pressed={active}
      className="mslice"
      aria-label={planes[plane] + ' section'}
    >
      <span>
        {planes[plane]}　{'ZYX'[plane]} {fmt((slice + 0.5) * box.h)} µm
      </span>
      <canvas ref={canvas} width={w} height={h} />
    </button>
  );
}
