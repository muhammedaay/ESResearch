// Only a successful ticket exchange may seed a tab. A same-origin duplicate
// inherits sessionStorage, a new unrelated browser context does not.
const slot = 'esresearch.session.v1';
let socket: WebSocket | undefined;
let paused = false;
let ended = false;
let retry: number | undefined;
let attempts = 0;
let secret = '';

function clear() {
  try { sessionStorage.removeItem(slot); } catch { /* storage policy */ }
}

function connect() {
  if (ended || paused || !secret || socket) return;
  window.clearTimeout(retry);
  const ws = new WebSocket('ws://' + location.host + '/api/presence');
  socket = ws;
  ws.onopen = () => ws.send(secret);
  ws.onmessage = ({data}) => {
    if (data === 'ready') {
      attempts = 0;
      document.documentElement.dataset.session = 'connected';
    }
  };
  ws.onclose = ({code}) => {
    if (socket !== ws) return;
    socket = undefined;
    delete document.documentElement.dataset.session;
    if (code === 1008 || code === 1012 || attempts >= 18) {
      closePresence();
    } else if (!ended && !paused) {
      retry = window.setTimeout(connect, Math.min(2500, 200 * 2 ** attempts++));
    }
  };
}

function leave() {
  paused = true;
  window.clearTimeout(retry);
  const ws = socket;
  socket = undefined;
  if (ws?.readyState === WebSocket.OPEN) ws.send('leaving');
  ws?.close(4000);
  delete document.documentElement.dataset.session;
}

export function closePresence() {
  ended = true;
  clear();
  leave();
  secret = '';
}

export async function authorize(): Promise<string | null> {
  const ticket = location.hash.slice(1);
  history.replaceState(null, '', location.pathname);
  if (ticket) {
    clear();
    const response = await fetch('/api/session', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + ticket, 'Content-Type': 'application/json' },
      body: '{}',
    });
    if (!response.ok) return null;
    secret = (await response.json()).session;
    try { sessionStorage.setItem(slot, secret); } catch { /* current tab still works */ }
  } else {
    secret = sessionStorage.getItem(slot) || '';
  }
  if (!secret) return null;
  window.addEventListener('pagehide', leave);
  window.addEventListener('pageshow', () => { paused = false; connect(); });
  window.addEventListener('online', connect);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) connect();
  });
  connect();
  return secret;
}
