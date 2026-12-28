"""One event loop owns membership, deadlines and the irreversible close decision."""
import asyncio
import hmac
import time
from fastapi import WebSocket, WebSocketDisconnect
import uvicorn


class Lifetime:
    START = 120
    CLOSE = 7
    LOST = 9
    WAKE = 24

    def __init__(self):
        self.clients = set()
        self.closing = False
        self.last_tick = time.time()
        self.deadline = time.monotonic() + self.START

    def attach(self, client):
        if self.closing:
            return False
        self.clients.add(client)
        self.deadline = None
        return True

    def detach(self, client, normal):
        if client not in self.clients:
            return
        self.clients.remove(client)
        if not self.clients:
            self.deadline = time.monotonic() + (self.CLOSE if normal else self.LOST)

    def due(self):
        current = time.time()
        # On wake, allow the network stack to reconnect before considering expiry.
        if abs(current - self.last_tick) > 3 and self.deadline is not None:
            self.deadline = max(self.deadline, time.monotonic() + self.WAKE)
        self.last_tick = current
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self.closing = True
        return self.closing

    def register(self, app, host, key):
        @app.websocket("/api/presence")
        async def presence(ws: WebSocket):
            headers = ws.headers
            if (headers.getlist("host") != [host]
                    or headers.getlist("origin") != ["http://" + host]
                    or headers.getlist("sec-fetch-site") not in ([], ["same-origin"])
                    or ws.scope["query_string"] or self.closing):
                await ws.close()
                return
            await ws.accept()
            normal = False
            try:
                # The secret never appears in a URL, protocol name or access log.
                auth = await asyncio.wait_for(ws.receive(), 4)
                if auth["type"] == "websocket.disconnect":
                    return
                if not hmac.compare_digest((auth.get("text") or "").encode(), key.encode()) or not self.attach(ws):
                    await ws.close(1008)
                    return
                await ws.send_text("ready")
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    normal = msg["code"] in (1000, 1001, 4000)
                elif msg.get("text") == "leaving":
                    normal = True
                    await ws.close()
                else:
                    await ws.close(1008)
            except TimeoutError:
                await ws.close(1008)
            except (WebSocketDisconnect, OSError):
                pass
            finally:
                self.detach(ws, normal)


class DesktopServer(uvicorn.Server):
    def __init__(self, config, lifetime, cleanup):
        super().__init__(config)
        self.lifetime = lifetime
        self.cleanup = cleanup
        self.cleaned = False

    async def on_tick(self, counter):
        return self.lifetime.due() or await super().on_tick(counter)

    async def shutdown(self, sockets=None):
        self.lifetime.closing = True
        if not self.cleaned:
            self.cleaned = True
            # Invalidate volatile jobs and reap both worker processes before
            # waiting on outstanding HTTP calls (which may be awaiting those jobs).
            await asyncio.gather(*(asyncio.to_thread(fn) for fn in self.cleanup))
        await super().shutdown(sockets=sockets)
