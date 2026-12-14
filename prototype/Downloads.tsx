import { useState } from 'react';
import { request } from './domain';

export type Publication = { folder: string; publication: string };
type Target = { run: string; location: string } | Publication;

export function Downloads({ target }: { target: Target }) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState({ text: '', failed: false });
  const [showLocation, reveal] = useState(false);
  const run = 'run' in target;
  const path = run ? target.location : target.folder;
  async function copyLocation() {
    try {
      await navigator.clipboard.writeText(path);
      setNotice({ text: 'Folder location copied.', failed: false });
    } catch {
      setNotice({ text: 'Select the location below and copy it manually.', failed: true });
    }
  }
  const endpoint = run ? 'run-file' : 'figure-file';
  const actions = run
    ? [
        ['zip', 'Download run ZIP'],
        ['md', 'Download report'],
        ['folder', 'Open run folder'],
      ]
    : [
        ['pdf', 'Download PDF'],
        ['svg', 'Download SVG'],
        ['zip', 'Download export ZIP'],
        ['folder', 'Open export folder'],
      ];

  async function start(action: string) {
    setBusy(true);
    reveal(false);
    setNotice({
      text: action === 'folder' ? 'Opening folder…' : 'Preparing download…',
      failed: false,
    });
    try {
      const response = await request(
        endpoint,
        run ? { run: target.run, action } : { publication: target.publication, action },
      );
      if (action === 'folder') {
        if (!(await response.json()).opened) throw new Error('Folder unavailable.');
        setNotice({ text: 'Folder open request sent.', failed: false });
        return;
      }
      const name = await browserDownload(response);
      setNotice({
        text: 'Sent to browser · ' + name + '. Check Downloads or the save dialog.',
        failed: false,
      });
    } catch (error) {
      if (action === 'folder') reveal(true);
      setNotice({
        text: error instanceof Error ? error.message : 'Action failed. Try again.',
        failed: true,
      });
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div
        className="actions"
        role="group"
        aria-label={run ? 'Saved calculation files' : 'Publication files'}
      >
        {actions.map(([action, label]) => (
          <button key={action} disabled={busy} onClick={() => start(action)}>
            {label}
          </button>
        ))}
      </div>
      <p role={notice.failed ? 'alert' : 'status'}>{notice.text}</p>
      {showLocation && (
        <>
          <input
            aria-label="Folder location"
            readOnly
            value={path}
            onFocus={(e) => e.currentTarget.select()}
          />
          <button onClick={copyLocation}>Copy folder location</button>
        </>
      )}
    </>
  );
}

export async function browserDownload(response: Response, study = '', current = () => true) {
  const name = response.headers
    .get('Content-Disposition')
    ?.match(/^attachment; filename="([\w.-]+)"$/)?.[1];
  const bytes = await response.arrayBuffer();
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (b) =>
    b.toString(16).padStart(2, '0'),
  ).join('');
  if (!name || !bytes.byteLength || hash !== response.headers.get('X-Content-SHA256'))
    throw new Error('Download integrity check failed. Try again.');
  if (!current()) throw Error('Result changed. Reapply before downloading.');
  const filename = /^[a-zA-Z0-9-]{1,32}$/.test(study) ? study + '-' + name : name;
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));
  link.download = filename;
  document.body.append(link);
  try {
    link.click();
  } finally {
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  }
  return filename;
}
