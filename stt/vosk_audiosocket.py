#!/usr/bin/env python3
"""
AudioSocket bridge — VAD Silero + WebSocket vers Colab.
Transcription affichee dans ce terminal (VM).
"""

import socket
import struct
import threading
import json

import numpy as np
import torch
from websockets.sync.client import connect

# ══════════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════════
LISTEN_HOST          = "0.0.0.0"
LISTEN_PORT          = 6000
WS_URL               = "wss://organic-discrimination-resources-travelers.trycloudflare.com/stream"

SAMPLE_RATE          = 8000
VAD_MIN_BYTES        = 512
VAD_THRESHOLD        = 0.55
SILENCE_FRAMES_LIMIT = 15
MIN_SPEECH_FRAMES    = 4
STREAM_EVERY_FRAMES  = 10
# ══════════════════════════════════════════════

print("[VAD] Chargement Silero VAD...")
vad_model, _ = torch.hub.load(
    "snakers4/silero-vad", "silero_vad",
    force_reload=False, onnx=False,
)
vad_model.eval()
print("[VAD] Pret ✓")


def is_speech(pcm_bytes: bytes) -> bool:
    if len(pcm_bytes) < VAD_MIN_BYTES:
        return False
    samples = np.frombuffer(pcm_bytes[:VAD_MIN_BYTES], dtype=np.int16).astype(np.float32) / 32768.0
    tensor  = torch.from_numpy(samples)
    with torch.no_grad():
        try:
            prob = vad_model(tensor, SAMPLE_RATE).item()
        except Exception:
            return False
    return prob > VAD_THRESHOLD


def read_frame(conn: socket.socket):
    """Lit une trame AudioSocket."""
    header = b""
    while len(header) < 3:
        chunk = conn.recv(3 - len(header))
        if not chunk:
            return None, None
        header += chunk

    msg_type = header[0]
    length   = struct.unpack(">H", header[1:3])[0]

    payload = b""
    while len(payload) < length:
        chunk = conn.recv(length - len(payload))
        if not chunk:
            break
        payload += chunk

    return msg_type, payload


def receive_transcriptions(ws):
    """Thread qui ecoute les transcriptions du serveur."""
    try:
        for msg in ws:
            try:
                data = json.loads(msg)
            except Exception:
                continue
            if data.get("type") == "partial":
                print(f"\r  [PARTIEL] {data.get('text', ''):<80}", end="", flush=True)
            elif data.get("type") == "final":
                print(f"\r  [FINAL]   {data.get('text', ''):<80}")
    except Exception:
        pass


def handle_call(conn: socket.socket, addr):
    print(f"\n{'='*52}")
    print(f"  [APPEL] Connexion depuis {addr}")
    print(f"{'='*52}")

    speech_buf    = b""
    silence_count = 0
    speech_frames = 0
    in_speech     = False
    frame_buffer  = b""

    ws = None
    try:
        ws = connect(WS_URL, open_timeout=10, ping_interval=20)
        print("[WS] Connecte au serveur STT ✓\n")

        # Thread reception transcriptions
        recv_thread = threading.Thread(target=receive_transcriptions, args=(ws,), daemon=True)
        recv_thread.start()

        while True:
            msg_type, payload = read_frame(conn)

            if msg_type is None or msg_type == 0x00:
                break
            if msg_type != 0x10:
                continue

            frame_buffer += payload
            if len(frame_buffer) < VAD_MIN_BYTES:
                continue

            chunk        = frame_buffer[:VAD_MIN_BYTES]
            frame_buffer = frame_buffer[VAD_MIN_BYTES:]

            if is_speech(chunk):
                speech_buf    += chunk
                speech_frames += 1
                silence_count  = 0

                if not in_speech:
                    in_speech = True
                    print("[VAD] Parole detectee...")

                if speech_frames % STREAM_EVERY_FRAMES == 0:
                    window = speech_buf[-VAD_MIN_BYTES * STREAM_EVERY_FRAMES:]
                    ws.send(window)
            else:
                if in_speech:
                    silence_count += 1
                    if silence_count >= SILENCE_FRAMES_LIMIT:
                        if speech_frames >= MIN_SPEECH_FRAMES:
                            print(f"\n[VAD] Fin d'enonce — {len(speech_buf)} bytes -> flush")
                            ws.send(speech_buf)
                            ws.send(json.dumps({"type": "flush"}))

                        speech_buf    = b""
                        speech_frames = 0
                        silence_count = 0
                        in_speech     = False
                        frame_buffer  = b""

        # Flush final si appel termine pendant prise de parole
        if in_speech and speech_frames >= MIN_SPEECH_FRAMES:
            ws.send(speech_buf)
            ws.send(json.dumps({"type": "flush"}))

        # Attendre les dernieres transcriptions
        import time
        time.sleep(2)
        ws.send(json.dumps({"type": "end"}))

        print(f"\n[APPEL] Termine — {addr}")
        print(f"{'='*52}\n")

    except Exception as e:
        print(f"\n[ERREUR] {e}")
    finally:
        if ws:
            try:
                ws.close()
            except Exception:
                pass
        conn.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(5)
    print(f"[BRIDGE] En ecoute AudioSocket sur port {LISTEN_PORT}")
    print(f"[BRIDGE] Serveur STT : {WS_URL}\n")

    while True:
        conn, addr = srv.accept()
        t = threading.Thread(target=handle_call, args=(conn, addr), daemon=True)
        t.start()


if __name__ == "__main__":
    main()