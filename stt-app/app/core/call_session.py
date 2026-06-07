"""
call_session.py — Cycle de vie d'un appel
==========================================
1. Décrocher
2. ExternalMedia → recevoir l'audio via RTP UDP
3. AudioProcessor → VAD + débruitage
4. VoskClient → transcription finale
5. Afficher la transcription
6. Raccrocher

C'est tout. Pas de LLM, pas de TTS, pas de logique métier.
"""
import asyncio
import logging
import aiohttp
from app.config              import AsteriskConfig, RTPConfig, AppConfig
from app.services.audio_processor import AudioProcessor
from app.services.vosk_client     import VoskClient
from app.services.rtp_server      import create_rtp_receiver, allocate_port, release_port

log = logging.getLogger(__name__)


class CallSession:

    def __init__(self, channel_id: str, http: aiohttp.ClientSession):
        self.channel_id      = channel_id
        self._http           = http
        self._rtp_port       = 0
        self._transport      = None
        self._ext_channel_id = ""
        self._audio          = AudioProcessor()
        self._pcm_queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._running        = False

    async def run(self):
        log.info(f"[{self.channel_id}] Appel démarré")
        try:
            await self._answer()
            await self._setup_external_media()
            transcription = await self._transcribe()

            # ── Résultat final ────────────────────────────────────────────────
            print(f"\n{'═'*55}")
            print(f"  TRANSCRIPTION : {transcription or '(vide)'}")
            print(f"{'═'*55}\n")
            log.info(f"[{self.channel_id}] Transcription finale : '{transcription}'")

        except Exception as e:
            log.exception(f"[{self.channel_id}] Erreur : {e}")
        finally:
            await self._cleanup()

    # ── Étapes ────────────────────────────────────────────────────────────────

    async def _answer(self):
        await self._post(f"/channels/{self.channel_id}/answer")

    async def _setup_external_media(self):
        """
        Crée un canal ExternalMedia et le bridge avec le canal SIP.
        Asterisk envoie alors l'audio slin16 en RTP UDP sur notre port.
        """
        self._rtp_port = allocate_port()

        # Démarrer le récepteur UDP
        _, self._transport = await create_rtp_receiver(
            self._rtp_port,
            on_pcm=self._on_rtp   # callback synchrone
        )

        # Demander à Asterisk de créer le canal ExternalMedia
        resp = await self._post("/channels/externalMedia", params={
            "app":             AsteriskConfig.APP_NAME,
            "external_host":   f"{RTPConfig.HOST}:{self._rtp_port}",
            "format":          "slin16",
            "transport":       "udp",
            "encapsulation":   "rtp",
            "connection_type": "client",
            "direction":       "both",
        })
        self._ext_channel_id = resp.get("id", "")

        # Créer un bridge mixing et y ajouter les deux canaux
        bridge = await self._post("/bridges", params={"type": "mixing"})
        await self._post(
            f"/bridges/{bridge['id']}/addChannel",
            params={"channel": f"{self.channel_id},{self._ext_channel_id}"}
        )
        log.debug(f"[{self.channel_id}] Bridge prêt, RTP port={self._rtp_port}")

    def _on_rtp(self, pcm: bytes):
        """Callback synchrone — reçoit chaque payload RTP d'Asterisk."""
        try:
            self._pcm_queue.put_nowait(pcm)
        except asyncio.QueueFull:
            pass

    async def _transcribe(self) -> str:
        """Lit la queue PCM, filtre, accumule, envoie à Vosk."""
        self._running = True
        deadline      = asyncio.get_event_loop().time() + AppConfig.MAX_CALL_SECONDS

        async with VoskClient() as vosk:
            while self._running:
                if asyncio.get_event_loop().time() > deadline:
                    log.info(f"[{self.channel_id}] Durée max atteinte")
                    break
                try:
                    pcm = await asyncio.wait_for(self._pcm_queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

                for chunk in self._audio.feed(pcm):
                    vosk.push(chunk)

            # Flush du reste du buffer audio
            leftover = self._audio.flush()
            if leftover:
                vosk.push(leftover)

            return await vosk.transcribe()

    async def _cleanup(self):
        self._running = False
        if self._transport:
            self._transport.close()
        if self._rtp_port:
            release_port(self._rtp_port)
        if self._ext_channel_id:
            await self._delete(f"/channels/{self._ext_channel_id}")
        await self._delete(f"/channels/{self.channel_id}")
        log.info(f"[{self.channel_id}] Ressources libérées")

    # ── Helpers ARI REST ──────────────────────────────────────────────────────

    async def _post(self, path: str, params: dict = None) -> dict:
        url  = f"{AsteriskConfig.BASE_URL}/ari{path}"
        auth = aiohttp.BasicAuth(AsteriskConfig.USER, AsteriskConfig.PASSWORD)
        async with self._http.post(url, params=params or {}, auth=auth) as r:
            if r.status in (200, 204):
                try:
                    return await r.json()
                except Exception:
                    return {}
            log.warning(f"ARI POST {path} → {r.status} : {await r.text()}")
            return {}

    async def _delete(self, path: str):
        url  = f"{AsteriskConfig.BASE_URL}/ari{path}"
        auth = aiohttp.BasicAuth(AsteriskConfig.USER, AsteriskConfig.PASSWORD)
        try:
            async with self._http.delete(url, auth=auth) as r:
                if r.status not in (200, 204, 404):
                    log.warning(f"ARI DELETE {path} → {r.status}")
        except Exception:
            pass
