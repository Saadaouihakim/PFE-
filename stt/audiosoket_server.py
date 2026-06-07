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


WS_URL = "wss://organic-discrimination-resources-travelers.trycloudflare.com/stream"


SAMPLE_RATE = 8000


VAD_FRAME_BYTES = 1024


VAD_THRESHOLD = 0.40


MIN_SPEECH_FRAMES = 3


SILENCE_FRAMES_LIMIT = 18


PRE_ROLL_FRAMES = 5


POST_ROLL_SILENCE_FRAMES = 4


SHOW_PARTIAL = True


SOCKET_TIMEOUT = 10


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
        print(f"[AUDIO] Reçu depuis Asterisk : {total_raw_bytes} bytes ˜ {raw_duration:.2f}s")
        print(f"[AUDIO] Envoyé vers Vosk   : {total_sent_bytes} bytes ˜ {sent_duration:.2f}s")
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