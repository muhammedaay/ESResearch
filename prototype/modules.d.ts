declare module 'plotly.js-basic-dist-min' {
  const Plotly: {
    react(el: HTMLElement, data: unknown[], layout: object, config: object): Promise<void>;
    purge(el: HTMLElement): void;
    relayout(el: HTMLElement, options: object): void;
    Plots: { resize(el: HTMLElement): void };
  };
  export { Plotly as default };
}
