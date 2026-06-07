"""
config.py — Configuration centralisée
Les secrets viennent des variables d'environnement.
"""
import os


class AsteriskConfig:
    HOST     = os.environ.get("ASTERISK_HOST",  "127.0.0.1")
    PORT     = int(os.environ.get("ASTERISK_PORT", "8088"))
    USER     = os.environ.get("ARI_USER",       "stt-app")
    PASSWORD = os.environ.get("ARI_PASSWORD",   "AriSecret2024!")
    APP_NAME = "stt-app"
    BASE_URL = f"http://{HOST}:{PORT}"
    WS_URL   = (
        f"ws://{HOST}:{PORT}/ari/events"
        f"?app={APP_NAME}&api_key={USER}:{PASSWORD}"
    )


class VoskConfig:
    WS_URL      = os.environ.get("VOSK_WS_URL", "wss://XXXX.ngrok-free.app")
    SAMPLE_RATE = 16000
    CHUNK_SIZE  = int(16000 * 2 * 0.2)   # 6400 bytes = 0.2s (valeur officielle vosk-server)


class AudioConfig:
    SAMPLE_RATE        = 16000
    VAD_FRAME_MS       = 30
    VAD_FRAME_BYTES    = int(16000 * 30 / 1000) * 2   # 960 bytes
    VAD_MODE           = 2      # 0=permissif → 3=agressif
    NOISE_CALIB_FRAMES = 10     # ~300ms de calibration initiale
    DENOISE_STRENGTH   = 0.80


class RTPConfig:
    HOST       = "127.0.0.1"
    PORT_START = 40000
    PORT_END   = 41000          # 100 ports = 100 appels simultanés max


class AppConfig:
    LOG_LEVEL        = os.environ.get("LOG_LEVEL", "INFO")
    MAX_CALL_SECONDS = int(os.environ.get("MAX_CALL_SECONDS", "120"))
