import { useEffect, useRef, useId, type ReactNode } from 'react';
import ledger from './methods.json';
import app from './package.json';
import { Problem } from './domain';
import { book } from './Methods';
function modalKeys(e: React.KeyboardEvent<HTMLDialogElement>) {
  e.stopPropagation();
  if (e.key !== 'Tab') return;
  const focusable = Array.from(
    e.currentTarget.querySelectorAll<HTMLElement>(
      'button:enabled, input:enabled, select:enabled, textarea:enabled, a[href], [tabindex]',
    ),
  ).filter((el) => el.tabIndex >= 0 && el.getClientRects().length > 0);
  const first = focusable[0],
    last = focusable.at(-1);
  if (
    !first ||
    !last ||
    !focusable.includes(document.activeElement as HTMLElement) ||
    document.activeElement === (e.shiftKey ? first : last)
  ) {
    e.preventDefault();
    (e.shiftKey ? last : first)?.focus();
  }
}
const approvals = new Map<string, string>();
window.addEventListener('pagehide', () => approvals.clear());
export function Calculate({
  id,
  scope,
  disabled,
  submit,
  children,
}: {
  id: string;
  scope?: unknown;
  disabled: boolean;
  submit: () => void;
  children: ReactNode;
}) {
  const study = book.find((s) => s.id === id);
  const token = JSON.stringify([
    id,
    ledger.revision,
    study?.equation,
    study?.method,
    study?.limits,
    scope,
  ]);
  const ref = useRef<HTMLDialogElement>(null),
    trigger = useRef<HTMLButtonElement>(null),
    active = useRef(false);
  const title = useId(),
    body = useId();
  function close() {
    ref.current?.close();
    trigger.current?.focus();
  }
  useEffect(() => {
    if (ref.current?.open) close();
  }, [token, disabled]);
  if (!study) return <span role="alert">Method unavailable. Calculation disabled.</span>;
  const start = () => {
    if (active.current || disabled) return;
    active.current = true;
    submit();
    requestAnimationFrame(() => {
      active.current = false;
    });
  };
  return (
    <>
      <button
        className="primary"
        ref={trigger}
        disabled={disabled}
        onClick={() => {
          if (approvals.get(id) === token) start();
          else ref.current?.showModal();
        }}
      >
        {children}
      </button>
      <dialog
        className="confirm06"
        aria-labelledby={title}
        aria-describedby={body}
        ref={ref}
        onCancel={(e) => {
          e.preventDefault();
          close();
        }}
        onKeyDown={modalKeys}
      >
        <small>
          {id}　/　PHYSICAL ASSUMPTIONS　·　{ledger.revision}
        </small>
        <h2 id={title}>{study.name}</h2>
        <div id={body}>
          <p>{study.method}</p>
          <p className="scope06">{study.limits}</p>
          <p>
            Applies to this study and configuration in this session. Changing a value still requires
            a new calculation.
          </p>
        </div>
        <footer>
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button
            type="button"
            className="primary"
            disabled={disabled}
            onClick={() => {
              if (!ref.current?.open || disabled) return;
              close();
              approvals.set(id, token);
              start();
            }}
          >
            Accept &amp; calculate
          </button>
        </footer>
      </dialog>
    </>
  );
}
export function Feedback({ message, clear }: { message: Error | string; clear: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const info =
    message instanceof Problem
      ? message
      : new Problem(typeof message === 'string' ? message : message.message);
  const id = useId();
  useEffect(() => {
    if (!(message instanceof Problem) || message.category !== 'input' || !message.field) return;
    const nodes = Array.from(
      ref.current?.closest('main,.morph')?.querySelectorAll<HTMLElement>('[data-field]') ?? [],
    ).filter((el) => el.dataset.field === message.field && el.getClientRects().length > 0);
    if (nodes.length !== 1) return;
    const el = nodes[0];
    const prev = el.getAttribute('aria-describedby');
    el.setAttribute('aria-invalid', 'true');
    el.setAttribute('aria-describedby', [prev, id].filter(Boolean).join(' '));
    el.focus();
    el.scrollIntoView({ block: 'nearest' });
    return () => {
      el.removeAttribute('aria-invalid');
      if (prev) el.setAttribute('aria-describedby', prev);
      else el.removeAttribute('aria-describedby');
    };
  }, [message, id]);
  const label: Record<string, string> = {
    input: 'Check input',
    resource: 'Resource limit',
    expired: 'Expired result',
    solver: 'Numerical failure',
    session: 'Session unavailable',
    operation: 'Operation failed',
  };
  return (
    <div role="alert" data-code={info.code} ref={ref}>
      <span id={id}>
        <strong>{label[info.category] || 'Study unavailable'} · </strong>
        {info.message}
      </span>{' '}
      <button onClick={clear}>Dismiss</button>
    </div>
  );
}
export function Guide() {
  const ref = useRef<HTMLDialogElement>(null),
    trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button
        title="First run, transfers and file formats"
        ref={trigger}
        onClick={() => ref.current?.showModal()}
      >
        Quick start
      </button>
      <dialog
        aria-label="Workbench guide"
        ref={ref}
        className="confirm06 guide06"
        onKeyDown={modalKeys}
        onClose={() => trigger.current?.focus()}
      >
        <small>
          ESRESEARCH {app.version} · CORE 0.1.1 · METHODS {ledger.revision}
        </small>
        <h2>Choose a question</h2>
        {[
          [
            'M-Series · one calculation',
            'Start with M05.field. Enter potential and gap, Run, then compare the nominal field with a resolved S2 example. Save run and publication Export create local files.',
          ],
          [
            'G-Series · linked questions',
            'Apply a synthetic G1 process. Save a mat for G2 → Browse G1, or use the applied assumptions in S1 or S2. A conceptual G2 stack supplies independent layers only.',
          ],
          [
            'Simulation · temporary studies',
            'In S1 choose Refined surface to inspect the same fibers. Analyze diffusion or hydraulic flow to freeze the original mask. In S3 transfer only a confirmed dry assumption. Try S4 Janus → Contrast for a screened comparison.',
          ],
          [
            'Calibration · independent checks',
            'Explore a sweep, inspect local sensitivity, then use synthetic training in Fit. Freeze the plan before estimation. Reserve independent holdout rows for Assessment.',
          ],
          [
            'Literature & exports',
            'Method & Literature opens in place. Use Library for search. Download the study ZIP before editing or leaving. JSON preserves the record, CSV is tabular and SVG is a figure. PDF is available for M-Series publications.',
          ],
        ].map(([name, text]) => (
          <section key={name}>
            <b>{name}</b>
            <p>{text}</p>
          </section>
        ))}
        <button className="primary" onClick={() => ref.current?.close()}>
          Return to workspace
        </button>
      </dialog>
    </>
  );
}
export function Transfer({
  label,
  description,
  disabled,
  apply,
}: {
  label: string;
  description: string;
  disabled: boolean;
  apply: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button
        disabled={disabled}
        title={description}
        ref={trigger}
        onClick={() => ref.current?.showModal()}
      >
        {label}
      </button>
      <dialog
        ref={ref}
        className="confirm06"
        aria-label="Transfer preview"
        onKeyDown={modalKeys}
        onClose={() => trigger.current?.focus()}
      >
        <small>TRANSFER PREVIEW　/　SYNTHETIC</small>
        <h2>{label}</h2>
        <p>{description}</p>
        <p className="scope06">
          The destination uses a copy of the applied assumptions. Export any result you need before
          replacing it.
        </p>
        <footer>
          <button onClick={() => ref.current?.close()}>Cancel</button>
          <button
            disabled={disabled}
            className="primary"
            onClick={() => {
              ref.current?.close();
              apply();
            }}
          >
            Use selection
          </button>
        </footer>
      </dialog>
    </>
  );
}
