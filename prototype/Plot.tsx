import { useEffect, useRef, useState } from 'react';
import Plotly from 'plotly.js-basic-dist-min';

type Props = {
  x: number[];
  y: (number | null)[];
  xlabel: string;
  ylabel: string;
  dark: boolean;
  id: string;
  observed?: boolean;
  marker?: number[];
  revision: object;
};
export function Plot({ x, y, xlabel, ylabel, dark, id, revision: version, marker, observed }: Props) {
  const revision = useRef('');
  const plot = useRef<HTMLDivElement>(null),
    [draw, drawn] = useState(0),
    [drag, setDrag] = useState('zoom');
  useEffect(() => {
    const node = plot.current!;
    let frame = 0;
    const watcher = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        if (node.clientWidth) Plotly.Plots.resize(node);
      });
    });
    watcher.observe(node);
    return () => {
      watcher.disconnect();
      cancelAnimationFrame(frame);
      Plotly.purge(node);
    };
  }, []);
  useEffect(() => {
    const node = plot.current!,
      bg = dark ? '#080B0D' : '#FFFFFF',
      fg = dark ? '#D4DCE4' : '#20242A';
    let live = true;
    const points: object[] = [
      {
        x,
        y,
        type: 'scatter',
        mode: observed?'markers':'lines+markers',
        connectgaps: false,
        marker: { size: observed?8:4, color: dark ? '#8BE66C' : '#156037' },
        line: { width: 2, color: dark ? '#8BE66C' : '#156037' },
        hovertemplate: xlabel + ' · %{x:.6g}<br>' + ylabel + ' · %{y:.6g}<extra>'+(observed?'Recorded':'Scenario')+'</extra>',
      },
    ];
    if (marker)
      points.push({
        x: [marker[0]],
        y: [marker[1]],
        mode: 'markers',
        marker: { size: 11, color: dark ? '#59C7F0' : '#2448A4', symbol: 'diamond' },
        hovertemplate: xlabel + ' · %{x:.6g}<br>' + ylabel + ' · %{y:.6g}<extra>Applied</extra>',
      });
    const keep = (key: string) => {
      const axis = (
        node as unknown as { layout?: Record<string, { autorange: boolean; range: number[] }> }
      ).layout?.[key];
      return revision.current === id && axis && !axis.autorange
        ? { autorange: false, range: axis.range.slice() }
        : { autorange: true };
    };
    const horizontal = keep('xaxis'),
      vertical = keep('yaxis');
    revision.current = id;
    Plotly.react(
      node,
      points,
      {
        uirevision: id,
        dragmode: drag,
        showlegend: false,
        margin: { l: 68, r: 18, t: 14, b: 54 },
        paper_bgcolor: bg,
        plot_bgcolor: bg,
        font: { color: fg, family: 'Helvetica Neue, sans-serif', size: 12 },
        xaxis: {
          ...horizontal,
          title: { text: xlabel },
          gridcolor: dark ? '#3B4851' : '#CDD5DB',
          zerolinecolor: fg,
          automargin: true,
        },
        yaxis: {
          ...vertical,
          title: { text: ylabel },
          automargin: true,
          zerolinecolor: fg,
          gridcolor: dark ? '#3B4851' : '#d9dbd8',
        },
      },
      {
        displaylogo: false,
        displayModeBar: false,
        scrollZoom: false,
        doubleClick: 'autosize',
        showTips: false,
      },
    ).then(() => {
      if (live) drawn((n) => n + 1);
    });
    return () => {
      live = false;
    };
  }, [id, version, drag, dark, marker?.join(), xlabel, ylabel]);
  function zoom() {
    const [a, b] = (plot.current as unknown as { layout: { xaxis: { range: number[] } } }).layout
      .xaxis.range;
    Plotly.relayout(plot.current!, { 'xaxis.range': [a + (b - a) / 4, b - (b - a) / 4] });
  }
  return (
    <>
      <div className="actions tools">
        <button aria-pressed={drag === 'zoom'} onClick={() => setDrag('zoom')}>
          Box zoom
        </button>
        <button aria-pressed={drag === 'pan'} onClick={() => setDrag('pan')}>
          Pan
        </button>
        <button disabled={!draw} onClick={zoom}>
          Zoom in
        </button>
        <button
          onClick={() =>
            Plotly.relayout(plot.current!, { 'xaxis.autorange': true, 'yaxis.autorange': true })
          }
        >
          Reset axes
        </button>
      </div>
      <div role="img" id="plot" ref={plot} data-draw={draw} aria-label={ylabel + ' by ' + xlabel} />
    </>
  );
}
