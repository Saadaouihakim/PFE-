#!/usr/bin/env python3
"""
main.py — STT App
Zoiper → Asterisk → Vosk → transcription affichée dans les logs.

Variables d'environnement (voir .env.example) :
    ASTERISK_HOST, ASTERISK_PORT, ARI_USER, ARI_PASSWORD
    VOSK_WS_URL
    LOG_LEVEL, MAX_CALL_SECONDS
"""
import asyncio
import logging
import sys

from app.config       import AsteriskConfig, VoskConfig, AppConfig
from app.core.ari_app import ARIApp


def setup_logging():
    level = getattr(logging, AppConfig.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )
    logging.getLogger("websockets").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)


def check_config():
    if "XXXX" in VoskConfig.WS_URL:
        print("ERREUR : VOSK_WS_URL non configuré. Définir dans .env")
        sys.exit(1)


async def main():
    setup_logging()
    log = logging.getLogger(__name__)
    check_config()

    log.info("═" * 50)
    log.info("  STT App — Asterisk ARI + Vosk")
    log.info(f"  Asterisk : {AsteriskConfig.BASE_URL}")
    log.info(f"  Vosk     : {VoskConfig.WS_URL}")
    log.info("═" * 50)

    await ARIApp().run()


if __name__ == "__main__":
    asyncio.run(main())
