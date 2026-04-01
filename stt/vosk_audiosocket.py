import logging
logging.basicConfig(level=logging.INFO)

from llm.llm_cache import warm_up
warm_up() 
# -*- coding: utf-8 -*-
"""
stt_bridge.py
Serveur TCP qui reçoit l'audio depuis Asterisk via AudioSocket,
transcrit la parole avec Vosk (STT), et envoie le texte au LLM via ConversationManager.

Architecture :
    Asterisk (AudioSocket) → [audio PCM 8kHz] → stt_bridge.py
                                                      ↓ Vosk STT
                                                 ConversationManager
                                                      ↓ Mistral LLM
    Asterisk ← [texte réponse] ←──────────────────────

Protocole AudioSocket (header 3 octets) :
    Octet 0      : type  (0x01=UUID, 0x10=audio, 0x00=hangup)
    Octets 1-2   : longueur payload (big-endian unsigned short)
"""
import sys
sys.path.insert(0, "/home/saadaoui/PFE")  # ← ajouter ces 2 lignes

import json
import logging
import os
import socket
import sys
import threading
import time
from vosk import Model, KaldiRecognizer

from llm.conversation_manager import ConversationManager

# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ══════════════════════════════════════════════════════════════════════════════
MODEL_PATH  = "/home/saadaoui/PFE/models/vosk-model-small-fr-0.22"
HOST        = "0.0.0.0"
PORT        = 6000
SAMPLE_RATE = 8000   # Hz — imposé par Asterisk téléphonie G.711

# ══════════════════════════════════════════════════════════════════════════════
# LOGGING
# ══════════════════════════════════════════════════════════════════════════════
HOME_DIR = os.path.expanduser("~")
LOG_FILE = os.path.join(HOME_DIR, "stt_bridge.log")

logging.basicConfig(
    filename=LOG_FILE,
    filemode="a",
    level=logging.INFO,
    format="%(asctime)s [%(threadName)s] %(levelname)s — %(message)s",
)
# Afficher aussi dans le terminal
console = logging.StreamHandler(sys.stdout)
console.setLevel(logging.INFO)
console.setFormatter(logging.Formatter("%(asctime)s [%(threadName)s] %(levelname)s — %(message)s"))
logging.getLogger().addHandler(console)

logger = logging.getLogger("STTBridge")

# Silence les logs internes de Vosk (très verbeux)
os.environ['VOSK_LOG_LEVEL'] = '-1'


# ══════════════════════════════════════════════════════════════════════════════
# CHARGEMENT MODÈLE VOSK (une seule fois au démarrage)
# ══════════════════════════════════════════════════════════════════════════════
logger.info("═══════════════════════════════════════")
logger.info("  Démarrage STT Bridge")
logger.info("═══════════════════════════════════════")
logger.info("Chargement du modèle Vosk : %s", MODEL_PATH)

if not os.path.exists(MODEL_PATH):
    logger.error("✗ Modèle Vosk introuvable : %s", MODEL_PATH)
    sys.exit(1)

vosk_model = Model(MODEL_PATH)
logger.info("✓ Modèle Vosk chargé avec succès")

# ConversationManager partagé — thread-safe car chaque appel a sa propre session
conv_manager = ConversationManager()


# ══════════════════════════════════════════════════════════════════════════════
# UTILITAIRES RÉSEAU
# ══════════════════════════════════════════════════════════════════════════════
def _recv_exact(conn: socket.socket, n: int):
    """
    Lit exactement n octets depuis la socket.
    Retourne None si la connexion est fermée avant la fin.
    """
    data = b""
    while len(data) < n:
        try:
            chunk = conn.recv(n - len(data))
        except Exception:
            return None
        if not chunk:
            return None
        data += chunk
    return data


def _send_text(conn: socket.socket, text: str) -> None:
    """
    Envoie le texte de réponse vers Asterisk.
    Format : texte UTF-8 + saut de ligne.
    """
    try:
        message = (text + "\n").encode("utf-8")
        conn.sendall(message)
        logger.info("→ Réponse envoyée à Asterisk : %s", text[:100])
    except Exception as e:
        logger.error("✗ Erreur envoi réponse : %s", e)


# ══════════════════════════════════════════════════════════════════════════════
# TRAITEMENT D'UN APPEL (1 thread par appel)
# ══════════════════════════════════════════════════════════════════════════════
def process_call(conn: socket.socket, addr: tuple) -> None:
    """
    Gère un appel téléphonique complet dans son propre thread.

    Flux complet :
    1. Lit l'UUID AudioSocket (16 octets) — obligatoire, envoyé par Asterisk
    2. Initialise la session LLM → envoie le message d'accueil
    3. Reçoit les chunks audio en boucle → Vosk STT
    4. À chaque phrase complète → LLM → réponse → Asterisk
    5. Sur HANGUP → clôture propre de la session
    """
    call_id = f"{addr[0]}_{int(time.time())}"
    logger.info("📞 Appel entrant — IP=%s  id=%s", addr[0], call_id)

    # ─────────────────────────────────────────────────────────────────────────
    # ÉTAPE 1 : Lecture UUID AudioSocket
    # AudioSocket envoie TOUJOURS en premier :
    #   - 3 octets de header  (type=0x01, longueur=0x0010 soit 16)
    #   - 16 octets d'UUID    (identifiant unique de l'appel)
    # Sans cette lecture, tous les headers suivants seront décalés → crash
    # ─────────────────────────────────────────────────────────────────────────
    uuid_header = _recv_exact(conn, 3)
    if uuid_header is None:
        logger.error("✗ Pas de header UUID reçu — connexion abandonnée (id=%s)", call_id)
        conn.close()
        return

    uuid_len = int.from_bytes(uuid_header[1:3], byteorder='big')
    uuid_payload = _recv_exact(conn, uuid_len)
    if uuid_payload is None:
        logger.error("✗ UUID incomplet reçu — connexion abandonnée (id=%s)", call_id)
        conn.close()
        return

    uuid_str = uuid_payload.hex()
    logger.info("✓ UUID AudioSocket reçu : %s", uuid_str)

    # ─────────────────────────────────────────────────────────────────────────
    # ÉTAPE 2 : Initialisation Vosk + Session LLM
    # ─────────────────────────────────────────────────────────────────────────
    rec = KaldiRecognizer(vosk_model, SAMPLE_RATE)
    rec.SetWords(True)
    rec.SetMaxAlternatives(0)

    session      = conv_manager.start_call(call_id)
    last_partial = ""

    # Envoyer le message d'accueil au patient (via Asterisk → TTS)
    accueil = session.conversation[0]['content']
    #_send_text(conn, accueil)

    # ─────────────────────────────────────────────────────────────────────────
    # ÉTAPE 3 : Boucle principale de traitement audio
    # ─────────────────────────────────────────────────────────────────────────
    try:
        while True:

            # Lecture du header (3 octets)
            header = _recv_exact(conn, 3)
            if header is None:
                logger.info("Connexion fermée par Asterisk (id=%s)", call_id)
                break

            msg_type = header[0]
            msg_len  = int.from_bytes(header[1:3], byteorder='big')

            # Lecture du payload
            if msg_len > 0:
                payload = _recv_exact(conn, msg_len)
                if payload is None:
                    logger.warning("Payload incomplet — fin de connexion (id=%s)", call_id)
                    break
            else:
                payload = b""

            # ── Type 0x10 (16) : chunk audio ──────────────────────────────
            if msg_type == 0x10:
                if rec.AcceptWaveform(payload):
                    # Transcription finale d'une phrase complète
                    result = json.loads(rec.Result())
                    text   = result.get("text", "").strip()

                    if text:
                        logger.info("[STT FINAL] '%s'", text)
                        last_partial = ""

                        # Appel LLM → réponse
                        response = conv_manager.process_turn(session, text)

                        # Envoi réponse vers Asterisk
                        #_send_text(conn, response)

                else:
                    # Transcription partielle — utile pour debug
                    partial = json.loads(rec.PartialResult()).get("partial", "").strip()
                    if partial and partial != last_partial:
                        last_partial = partial
                        logger.debug("[STT PARTIAL] '%s'", partial)

            # ── Type 0x00 (0) : fin d'appel (HANGUP) ──────────────────────
            elif msg_type == 0x00:
                # Traiter la dernière phrase si elle existe
                final = json.loads(rec.FinalResult())
                text  = final.get("text", "").strip()
                if text:
                    logger.info("[STT FINAL hangup] '%s'", text)
                    conv_manager.process_turn(session, text)

                logger.info("HANGUP reçu — fin d'appel (id=%s)", call_id)
                break

            # ── Autre type : ignorer ───────────────────────────────────────
            else:
                logger.debug("Type message inconnu : 0x%02x — ignoré", msg_type)

    except ConnectionResetError:
        logger.warning("Connexion réinitialisée par Asterisk (id=%s)", call_id)

    except Exception as e:
        logger.exception("Erreur durant l'appel %s : %s", call_id, e)

    # ─────────────────────────────────────────────────────────────────────────
    # ÉTAPE 4 : Clôture propre
    # ─────────────────────────────────────────────────────────────────────────
    finally:
        conv_manager.end_call(session)
        try:
            conn.close()
        except Exception:
            pass
        logger.info("✓ Appel terminé proprement (id=%s)", call_id)


# ══════════════════════════════════════════════════════════════════════════════
# SERVEUR TCP PRINCIPAL (multi-thread)
# ══════════════════════════════════════════════════════════════════════════════
def run_server() -> None:
    """
    Démarre le serveur TCP.
    Chaque appel est traité dans un thread séparé → appels simultanés supportés.
    """
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(10)

    logger.info("🚀 Serveur prêt — écoute sur %s:%d", HOST, PORT)
    logger.info("   Modèle LLM  : Mistral via Ollama")
    logger.info("   Modèle STT  : Vosk français")
    logger.info("   En attente d'appels Asterisk...")

    try:
        while True:
            conn, addr = server_sock.accept()
            thread = threading.Thread(
                target=process_call,
                args=(conn, addr),
                name=f"Call-{addr[0]}",
                daemon=True,
            )
            thread.start()
            logger.info(
                "Thread démarré pour %s — appels actifs : %d",
                addr[0],
                threading.active_count() - 1,
            )

    except KeyboardInterrupt:
        logger.info("Arrêt manuel (Ctrl+C)")

    finally:
        server_sock.close()
        logger.info("✓ Serveur arrêté proprement")


# ══════════════════════════════════════════════════════════════════════════════
# POINT D'ENTRÉE
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    run_server()
