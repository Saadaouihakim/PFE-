#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
AudioSocket -> Silero VAD -> WebSocket Colab/Vosk

Architecture :
Asterisk AudioSocket -> VM -> VAD -> Colab Vosk

Objectifs :
- Garder Colab pour Vosk
- Garder VAD pour éviter silence/bruit
- Ne jamais envoyer deux fois le même audio
- Garder un pré-buffer pour éviter de couper le début des mots
- Ajouter un petit silence final avant flush
- Pas de sauvegarde WAV
"""
import os
import subprocess
import tempfile
import json
import socket
import struct
import threading
import time
from collections import deque

import numpy as np
import torch
from websockets.sync.client import connect


# ============================================================
# CONFIGURATION
# ============================================================

LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 6000


WS_URL = "wss://regularly-yale-upc-decide.trycloudflare.com/stream"


SAMPLE_RATE = 8000


VAD_FRAME_BYTES = 512


VAD_THRESHOLD = 0.4


MIN_SPEECH_FRAMES =6 


SILENCE_FRAMES_LIMIT = 20


PRE_ROLL_FRAMES = 5


POST_ROLL_SILENCE_FRAMES = 4


SHOW_PARTIAL = True


SOCKET_TIMEOUT = 10
# ============================================================
# CONFIGURATION TTS PIPER - MESSAGE DE BIENVENUE
# ============================================================

TTS_ENABLED = True

PIPER_BIN = "/home/saadaoui/voskenv/bin/piper"

PIPER_MODEL = "/home/saadaoui/piper-models/fr/fr_FR-siwis-medium.onnx"

WELCOME_TEXT_FILE = "/home/saadaoui/PFE/tts/welcome.txt"

# AudioSocket / Asterisk attend du PCM 16-bit mono à 8000 Hz
TTS_SAMPLE_RATE = 8000

# 320 bytes = 20 ms audio en 8000 Hz / 16-bit / mono
TTS_CHUNK_BYTES = 320

# ============================================================
# CHARGEMENT SILERO VAD
# ============================================================

print("[VAD] Chargement Silero VAD...")

vad_model, _ = torch.hub.load(
    "snakers4/silero-vad",
    "silero_vad",
    force_reload=False,
    onnx=False
)

vad_model.eval()

print("[VAD] Prêt ?")


# ============================================================
# OUTILS AUDIOSOCKET
# ============================================================

def read_exact(conn: socket.socket, size: int) -> bytes | None:
    """
    Lit exactement 'size' bytes depuis la socket.
    Retourne None si la connexion est fermée.
    """
    data = b""

    while len(data) < size:
        try:
            chunk = conn.recv(size - len(data))
        except socket.timeout:
            continue
        except Exception:
            return None

        if not chunk:
            return None

        data += chunk

    return data


def read_audiosocket_frame(conn: socket.socket):
    """
    Lit une trame AudioSocket.

    Format :
    - 1 byte  : type
    - 2 bytes : longueur payload en big-endian
    - payload

    Type 0x10 = audio PCM
    Type 0x00 = fin / hangup
    """
    header = read_exact(conn, 3)

    if header is None:
        return None, None

    msg_type = header[0]
    length = struct.unpack(">H", header[1:3])[0]

    if length == 0:
        return msg_type, b""

    payload = read_exact(conn, length)

    if payload is None:
        return None, None

    return msg_type, payload


# ============================================================
# VAD
# ============================================================

def is_speech(frame_bytes: bytes) -> tuple[bool, float]:
    """
    Retourne :
    - True si parole détectée
    - probabilité donnée par Silero
    """
    if len(frame_bytes) != VAD_FRAME_BYTES:
        return False, 0.0

    samples = np.frombuffer(frame_bytes, dtype=np.int16).astype(np.float32)
    samples = samples / 32768.0

    tensor = torch.from_numpy(samples)

    with torch.no_grad():
        try:
            prob = vad_model(tensor, SAMPLE_RATE).item()
        except Exception:
            return False, 0.0

    return prob >= VAD_THRESHOLD, prob


# ============================================================
# WEBSOCKET COLAB
# ============================================================

def receive_transcriptions(ws):
    """
    Reçoit les réponses depuis le serveur Colab/Vosk.
    """
    try:
        for msg in ws:
            try:
                data = json.loads(msg)
            except Exception:
                continue

            msg_type = data.get("type")
            text = data.get("text", "").strip()

            if not text:
                continue

            if msg_type == "partial":
                if SHOW_PARTIAL:
                    print(f"\r[PARTIAL] {text[:100]:<100}", end="", flush=True)

            elif msg_type == "final":
                print(f"\r[FINAL]   {text:<100}")
                print("-" * 80)

    except Exception as e:
        print(f"\n[WS] Réception arrêtée : {e}")


def send_audio_once(ws, audio: bytes):
    """
    Envoie l'audio une seule fois vers Colab.
    """
    if audio:
        ws.send(audio)


def send_flush(ws):
    """
    Demande à Vosk de finaliser l'énoncé actuel.
    """
    ws.send(json.dumps({"type": "flush"}))


def send_end(ws):
    """
    Termine proprement la session côté Colab.
    """
    ws.send(json.dumps({"type": "end"}))


# ============================================================
# TRAITEMENT D'UN APPEL
# ============================================================
# ============================================================
# TTS PIPER -> AUDIOSOCKET
# ============================================================

def send_audiosocket_frame(conn: socket.socket, msg_type: int, payload: bytes):
    """
    Envoie une trame AudioSocket vers Asterisk.

    Format :
    - 1 byte  : type
    - 2 bytes : longueur payload en big-endian
    - payload

    Type 0x10 = audio PCM
    """
    if not payload:
        return

    header = bytes([msg_type]) + struct.pack(">H", len(payload))
    conn.sendall(header + payload)


def generate_welcome_pcm() -> bytes:
    """
    Lit le texte de bienvenue depuis WELCOME_TEXT_FILE,
    génère un WAV avec Piper,
    puis convertit en PCM raw 8kHz mono s16le pour AudioSocket.
    """
    if not TTS_ENABLED:
        return b""

    if not os.path.exists(WELCOME_TEXT_FILE):
        print(f"[TTS] Fichier introuvable : {WELCOME_TEXT_FILE}")
        return b""

    if not os.path.exists(PIPER_BIN):
        print(f"[TTS] Piper introuvable : {PIPER_BIN}")
        return b""

    if not os.path.exists(PIPER_MODEL):
        print(f"[TTS] Modèle Piper introuvable : {PIPER_MODEL}")
        return b""

    with open(WELCOME_TEXT_FILE, "r", encoding="utf-8") as f:
        text = f.read().strip()

    if not text:
        print("[TTS] Message de bienvenue vide")
        return b""

    wav_path = None
    raw_path = None

    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as wav_file:
            wav_path = wav_file.name

        with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as raw_file:
            raw_path = raw_file.name

        print("[TTS] Génération du message de bienvenue avec Piper...")

        piper_cmd = [
            PIPER_BIN,
            "--model",
            PIPER_MODEL,
            "--output_file",
            wav_path
        ]

        subprocess.run(
            piper_cmd,
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )

        print("[TTS] Conversion WAV -> PCM 8kHz mono s16le...")

        ffmpeg_cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            wav_path,
            "-ac",
            "1",
            "-ar",
            str(TTS_SAMPLE_RATE),
            "-f",
            "s16le",
            raw_path
        ]

        subprocess.run(
            ffmpeg_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )

        with open(raw_path, "rb") as f:
            pcm_audio = f.read()

        print(f"[TTS] Audio prêt : {len(pcm_audio)} bytes")
        return pcm_audio

    except subprocess.CalledProcessError as e:
        print("[TTS] Erreur commande externe")
        print(e.stderr.decode("utf-8", errors="ignore"))
        return b""

    except Exception as e:
        print(f"[TTS] Erreur : {e}")
        return b""

    finally:
        for path in [wav_path, raw_path]:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except Exception:
                    pass


def play_welcome_message(conn: socket.socket):
    """
    Envoie le message de bienvenue vers Asterisk via AudioSocket.
    Cette fonction ne modifie pas le pipeline STT.
    """
    pcm_audio = generate_welcome_pcm()

    if not pcm_audio:
        print("[TTS] Aucun audio à envoyer")
        return

    print("[TTS] Envoi du message de bienvenue vers Asterisk...")

    total_sent = 0

    for i in range(0, len(pcm_audio), TTS_CHUNK_BYTES):
        chunk = pcm_audio[i:i + TTS_CHUNK_BYTES]

        try:
            send_audiosocket_frame(conn, 0x10, chunk)
            total_sent += len(chunk)

            # Respect du temps réel : 8000 samples/sec * 2 bytes
            time.sleep(len(chunk) / (TTS_SAMPLE_RATE * 2))

        except Exception as e:
            print(f"[TTS] Erreur envoi audio : {e}")
            break

    duration = total_sent / (TTS_SAMPLE_RATE * 2)
    print(f"[TTS] Message envoyé : {total_sent} bytes ≈ {duration:.2f}s")
def handle_call(conn: socket.socket, addr):
    print("\n" + "=" * 80)
    print(f"[APPEL] Connexion depuis {addr}")
    print("=" * 80)

    conn.settimeout(SOCKET_TIMEOUT)

    ws = None

    # Buffer brut pour reconstruire des frames fixes de 1024 bytes
    raw_buffer = b""

    # Pré-buffer : garde un peu d'audio avant la parole
    pre_roll = deque(maxlen=PRE_ROLL_FRAMES)

    in_speech = False
    speech_candidate_frames = 0
    silence_frames = 0

    total_raw_bytes = 0
    total_sent_bytes = 0
    utterance_index = 0

    try:
        play_welcome_message(conn)
        print(f"[WS] Connexion à Colab : {WS_URL}")

        ws = connect(
            WS_URL,
            open_timeout=15,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=5,
            max_size=None
        )

        print("[WS] Connecté ?")

        recv_thread = threading.Thread(
            target=receive_transcriptions,
            args=(ws,),
            daemon=True
        )
        recv_thread.start()

        while True:
            msg_type, payload = read_audiosocket_frame(conn)

            if msg_type is None:
                print("\n[APPEL] Connexion fermée")
                break

            if msg_type == 0x00:
                print("\n[APPEL] Fin reçue")
                break

            if msg_type != 0x10:
                continue

            if not payload:
                continue

            total_raw_bytes += len(payload)
            raw_buffer += payload

            while len(raw_buffer) >= VAD_FRAME_BYTES:
                frame = raw_buffer[:VAD_FRAME_BYTES]
                raw_buffer = raw_buffer[VAD_FRAME_BYTES:]

                speech, prob = is_speech(frame)

                # ====================================================
                # CAS 1 : on n'est pas encore dans une phrase
                # ====================================================
                if not in_speech:
                    pre_roll.append(frame)

                    if speech:
                        speech_candidate_frames += 1

                        if speech_candidate_frames >= MIN_SPEECH_FRAMES:
                            in_speech = True
                            silence_frames = 0
                            utterance_index += 1

                            print(f"\n[VAD] Début énoncé #{utterance_index} | prob={prob:.2f}")

                            # Envoyer le pré-buffer une seule fois
                            pre_audio = b"".join(pre_roll)
                            send_audio_once(ws, pre_audio)
                            total_sent_bytes += len(pre_audio)

                            pre_roll.clear()

                    else:
                        speech_candidate_frames = 0

                # ====================================================
                # CAS 2 : on est dans une phrase
                # ====================================================
                else:
                    # Envoyer chaque frame de parole/bruit interne une seule fois
                    send_audio_once(ws, frame)
                    total_sent_bytes += len(frame)

                    if speech:
                        silence_frames = 0
                    else:
                        silence_frames += 1

                        if silence_frames >= SILENCE_FRAMES_LIMIT:
                            print(f"\n[VAD] Fin énoncé #{utterance_index} | silence={silence_frames}")

                            # Petit silence final pour aider Vosk
                            silence_tail = b"\x00" * VAD_FRAME_BYTES * POST_ROLL_SILENCE_FRAMES
                            send_audio_once(ws, silence_tail)
                            total_sent_bytes += len(silence_tail)

                            # Demander le final à Vosk
                            send_flush(ws)

                            # Reset état
                            in_speech = False
                            speech_candidate_frames = 0
                            silence_frames = 0
                            pre_roll.clear()

        # Si l'appel se termine pendant une phrase
        if in_speech:
            print("\n[VAD] Flush final avant fermeture")
            send_flush(ws)

        try:
            send_end(ws)
        except Exception:
            pass

        time.sleep(1)

    except Exception as e:
        print(f"\n[ERREUR] {e}")

    finally:
        if ws:
            try:
                ws.close()
            except Exception:
                pass

        try:
            conn.close()
        except Exception:
            pass

        raw_duration = total_raw_bytes / (SAMPLE_RATE * 2)
        sent_duration = total_sent_bytes / (SAMPLE_RATE * 2)

        print()
        print("[APPEL] Terminé")
        print(f"[AUDIO] Reçu depuis Asterisk : {total_raw_bytes} bytes  {raw_duration:.2f}s")
        print(f"[AUDIO] Envoyé vers Vosk   : {total_sent_bytes} bytes  {sent_duration:.2f}s")
        print("=" * 80 + "\n")


# ============================================================
# SERVEUR PRINCIPAL
# ============================================================

def main():
    print("[BRIDGE] AudioSocket + VAD + Colab/Vosk")
    print(f"[BRIDGE] Écoute AudioSocket : {LISTEN_HOST}:{LISTEN_PORT}")
    print(f"[BRIDGE] Serveur STT Colab  : {WS_URL}")
    print(f"[AUDIO] SAMPLE_RATE         : {SAMPLE_RATE}")
    print(f"[VAD] FRAME_BYTES           : {VAD_FRAME_BYTES}")
    print(f"[VAD] THRESHOLD             : {VAD_THRESHOLD}")
    print("[INFO] Pour PJSIP allow=slin, SAMPLE_RATE=8000 est correct.")
    print()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(10)

    while True:
        conn, addr = srv.accept()

        thread = threading.Thread(
            target=handle_call,
            args=(conn, addr),
            daemon=True
        )

        thread.start()


if __name__ == "__main__":
    main()