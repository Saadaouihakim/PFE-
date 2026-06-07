"""
audio_processor.py — VAD + débruitage
Une instance par appel. Thread-safe via asyncio.
"""
import logging
import numpy as np
from app.config import AudioConfig

log = logging.getLogger(__name__)

try:
    import webrtcvad
    _HAS_VAD = True
except ImportError:
    _HAS_VAD = False
    log.warning("webrtcvad non installé — VAD désactivé")

try:
    import noisereduce as nr
    _HAS_NR = True
except ImportError:
    _HAS_NR = False
    log.warning("noisereduce non installé — débruitage désactivé")


class AudioProcessor:
    """
    Pipeline : buffer → calibration bruit → noisereduce → VAD → chunks Vosk
    """

    def __init__(self):
        self.vad            = webrtcvad.Vad(AudioConfig.VAD_MODE) if _HAS_VAD else None
        self.noise_profile  = None
        self._calib_frames  = []
        self._calibrated    = False
        self._raw_buf       = b""
        self._vosk_buf      = b""

    def feed(self, raw: bytes) -> list[bytes]:
        """
        Ingère du PCM brut.
        Retourne une liste de chunks prêts pour Vosk (0.2s chacun).
        Retourne [] pendant la calibration ou si aucune voix détectée.
        """
        self._raw_buf += raw
        ready = []

        while len(self._raw_buf) >= AudioConfig.VAD_FRAME_BYTES:
            frame          = self._raw_buf[:AudioConfig.VAD_FRAME_BYTES]
            self._raw_buf  = self._raw_buf[AudioConfig.VAD_FRAME_BYTES:]

            # Phase de calibration — mesure le bruit ambiant initial
            if not self._calibrated:
                self._calib_frames.append(frame)
                if len(self._calib_frames) >= AudioConfig.NOISE_CALIB_FRAMES:
                    self._calibrate()
                continue

            # Débruitage spectral
            if _HAS_NR and self.noise_profile is not None:
                frame = self._denoise(frame)

            # VAD — ne garder que les frames avec de la voix
            if not self._is_speech(frame):
                continue

            # Accumuler jusqu'à 0.2s pour Vosk
            self._vosk_buf += frame
            if len(self._vosk_buf) >= AudioConfig.CHUNK_SIZE:
                ready.append(self._vosk_buf[:AudioConfig.CHUNK_SIZE])
                self._vosk_buf = self._vosk_buf[AudioConfig.CHUNK_SIZE:]

        return ready

    def flush(self) -> bytes | None:
        """Retourne les bytes restants en fin d'appel."""
        if self._vosk_buf:
            out            = self._vosk_buf
            self._vosk_buf = b""
            return out
        return None

    def _calibrate(self):
        pcm                = np.frombuffer(b"".join(self._calib_frames), dtype=np.int16)
        self.noise_profile = pcm.astype(np.float32) / 32768.0
        self._calibrated   = True
        log.debug("Profil bruit calibré")

    def _denoise(self, frame: bytes) -> bytes:
        try:
            audio   = np.frombuffer(frame, dtype=np.int16).astype(np.float32) / 32768.0
            cleaned = nr.reduce_noise(
                y=audio, y_noise=self.noise_profile,
                sr=AudioConfig.SAMPLE_RATE,
                stationary=False,
                prop_decrease=AudioConfig.DENOISE_STRENGTH
            )
            return np.clip(cleaned * 32768.0, -32768, 32767).astype(np.int16).tobytes()
        except Exception:
            return frame

    def _is_speech(self, frame: bytes) -> bool:
        if self.vad is None:
            return True
        try:
            return self.vad.is_speech(frame, AudioConfig.SAMPLE_RATE)
        except Exception:
            return True
