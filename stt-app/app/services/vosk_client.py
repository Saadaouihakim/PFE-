import asyncio
import json
import logging
import websockets
from app.config import VoskConfig

log = logging.getLogger(__name__)


class VoskClient:

    def __init__(self):
        self._ws     = None
        self._chunks = []

    async def __aenter__(self):
        for attempt in range(1, 4):
            try:
                self._ws = await websockets.connect(
                    VoskConfig.WS_URL,
                    ping_interval=20,
                    ping_timeout=40,
                    open_timeout=15,
                    additional_headers={
                        "User-Agent": "Mozilla/5.0",
                        "Origin": "https://localhost"
                    }
                )
                await self._ws.send(json.dumps(
                    {"config": {"sample_rate": VoskConfig.SAMPLE_RATE}}
                ))
                log.info("Vosk connecté")
                return self
            except Exception as e:
                log.warning(f"Vosk connexion tentative {attempt}/3 : {e}")
                await asyncio.sleep(2)
        raise ConnectionError(f"Impossible de se connecter à Vosk : {VoskConfig.WS_URL}")

    async def __aexit__(self, *_):
        try:
            await self._ws.close()
        except Exception:
            pass

    def push(self, chunk: bytes):
        self._chunks.append(chunk)

    async def transcribe(self) -> str:
        if not self._ws:
            return ""
        finals = []
        try:
            for chunk in self._chunks:
                await self._ws.send(chunk)
                try:
                    msg  = await asyncio.wait_for(self._ws.recv(), timeout=0.01)
                    data = json.loads(msg)
                    if data.get("text"):
                        finals.append(data["text"])
                except (asyncio.TimeoutError, Exception):
                    pass

            await self._ws.send('{"eof" : 1}')
            final = await asyncio.wait_for(self._ws.recv(), timeout=30.0)
            data  = json.loads(final)
            if data.get("text"):
                finals.append(data["text"])

        except asyncio.TimeoutError:
            log.warning("Timeout résultat Vosk")
        except Exception as e:
            log.error(f"Erreur Vosk : {e}")

        result = " ".join(finals).strip()
        log.info(f"Transcription : '{result}'")
        return result