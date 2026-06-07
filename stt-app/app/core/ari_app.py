"""
ari_app.py — Daemon ARI
Écoute les événements Asterisk et crée une CallSession par appel entrant.
Gère N appels simultanés via asyncio — un seul process.
"""
import asyncio
import json
import logging
import signal
import aiohttp
import websockets
from websockets.exceptions import ConnectionClosed
from app.config           import AsteriskConfig
from app.core.call_session import CallSession

log = logging.getLogger(__name__)


class ARIApp:

    def __init__(self):
        self._sessions: dict[str, asyncio.Task] = {}
        self._http:     aiohttp.ClientSession | None = None
        self._shutdown  = asyncio.Event()

    async def run(self):
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, self._shutdown.set)

        async with aiohttp.ClientSession() as http:
            self._http = http
            while not self._shutdown.is_set():
                try:
                    await self._listen()
                except ConnectionClosed:
                    if not self._shutdown.is_set():
                        log.warning("ARI WebSocket perdu — reconnexion dans 5s")
                        await asyncio.sleep(5)
                except Exception as e:
                    if not self._shutdown.is_set():
                        log.error(f"Erreur ARI : {e} — reconnexion dans 5s")
                        await asyncio.sleep(5)

        if self._sessions:
            await asyncio.gather(*self._sessions.values(), return_exceptions=True)
        log.info("ARIApp arrêtée")

    async def _listen(self):
        log.info(f"Connexion ARI → {AsteriskConfig.WS_URL}")
        async with websockets.connect(AsteriskConfig.WS_URL,
                                      ping_interval=30, ping_timeout=60) as ws:
            log.info("ARI connecté — en attente d'appels")
            async for msg in ws:
                if self._shutdown.is_set():
                    break
                try:
                    event = json.loads(msg)
                    await self._dispatch(event)
                except Exception as e:
                    log.exception(f"Erreur événement ARI : {e}")

    async def _dispatch(self, event: dict):
        t = event.get("type", "")

        if t == "StasisStart":
            channel    = event.get("channel", {})
            channel_id = channel.get("id", "")
            # Ignorer les canaux ExternalMedia (créés par nous-mêmes)
            if "external_media" in channel.get("name", "").lower():
                return
            caller = channel.get("caller", {}).get("number", "?")
            log.info(f"Appel entrant : {caller} [{channel_id}]")
            task = asyncio.create_task(
                CallSession(channel_id, self._http).run(),
                name=f"call-{channel_id}"
            )
            self._sessions[channel_id] = task
            task.add_done_callback(lambda t: self._done(channel_id, t))

        elif t in ("StasisEnd", "ChannelHangupRequest"):
            channel_id = event.get("channel", {}).get("id", "")
            task = self._sessions.get(channel_id)
            if task and not task.done():
                task.cancel()

    def _done(self, channel_id: str, task: asyncio.Task):
        self._sessions.pop(channel_id, None)
        if task.cancelled():
            log.debug(f"[{channel_id}] Session annulée")
        elif task.exception():
            log.error(f"[{channel_id}] Erreur : {task.exception()}")
        log.info(f"Sessions actives : {len(self._sessions)}")
