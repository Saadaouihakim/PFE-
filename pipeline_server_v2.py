#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Serveur AudioSocket -> Détection parole cumulative -> WebSocket Colab/Vosk + TTS Piper

Architecture :
Asterisk AudioSocket -> VM Ubuntu -> Détection locale parole/bruit -> Colab/Vosk

Améliorations :
- Message de bienvenue Piper TTS
- Nettoyage du buffer après TTS
- Anti-écho après TTS
- Détection cumulative plus robuste que VAD seul :
  1) Silero VAD
  2) énergie RMS
  3) bruit de fond adaptatif
  4) ZCR pour filtrer certains bruits
  5) score de parole cumulatif
- Début de phrase moins coupé
- Fin de phrase plus stable
- Rejet des petits bruits isolés
- Aucun fichier WAV d'appel sauvegardé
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
# CONFIGURATION GÉNÉRALE
# ============================================================

LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 6000

# Remplace cette URL quand ton tunnel Colab change
WS_URL = "wss://regularly-yale-upc-decide.trycloudflare.com/stream"

# Asterisk AudioSocket avec allow=slin => PCM 16-bit mono 8000 Hz
SAMPLE_RATE = 8000

# 512 bytes = 256 samples = 32 ms en PCM 8kHz int16 mono
FRAME_BYTES = 512
FRAME_SECONDS = FRAME_BYTES / (SAMPLE_RATE * 2)

SHOW_PARTIAL = True
SOCKET_TIMEOUT = 10


# ============================================================
# CONFIGURATION DÉTECTION PAROLE CUMULATIVE
# ============================================================

# Silero : seuil pour démarrer une phrase
SILERO_START_THRESHOLD = 0.40

# Silero : seuil plus souple quand une phrase est déjà commencée
SILERO_CONTINUE_THRESHOLD = 0.40

# Énergie minimale absolue.
# Si trop bas : le bruit passe.
# Si trop haut : voix faible ignorée.
ENERGY_MIN_ABS = 0.01

# Ratio par rapport au bruit de fond adaptatif.
# Plus grand = plus strict.
ENERGY_NOISE_RATIO = 3.5

# ZCR = zero crossing rate.
# Aide à rejeter certains bruits non vocaux.
ZCR_MIN = 0.005
ZCR_MAX = 0.35

# Nombre de frames positives pour confirmer début de parole.
# 5 frames * 32 ms ≈ 160 ms.
MIN_START_FRAMES = 7

# Nombre de frames silence pour finir une phrase.
# 25 frames * 32 ms ≈ 800 ms.
SILENCE_FRAMES_LIMIT = 35

# Pre-roll pour ne pas couper le début du mot.
# 12 frames * 32 ms ≈ 384 ms.
PRE_ROLL_FRAMES = 12

# Silence ajouté avant flush vers Vosk.
POST_ROLL_SILENCE_FRAMES = 5

# Énoncé minimum à accepter.
# 10 frames * 32 ms ≈ 320 ms.
MIN_UTTERANCE_FRAMES = 10

# Après le TTS, ignorer quelques secondes pour éviter l'écho.
IGNORE_AFTER_TTS_SECONDS = 1.2

# Nettoyage du buffer accumulé pendant le TTS.
DRAIN_AFTER_TTS = True


# ============================================================
# CONFIGURATION TTS PIPER
# ============================================================

TTS_ENABLED = True

PIPER_BIN = "/home/saadaoui/voskenv/bin/piper"
PIPER_MODEL = "/home/saadaoui/piper-models/fr/fr_FR-siwis-medium.onnx"
WELCOME_TEXT_FILE = "/home/saadaoui/PFE/tts/welcome.txt"

TTS_SAMPLE_RATE = 8000

# 320 bytes = 20 ms audio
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

print("[VAD] Prêt")


# ============================================================
# OUTILS AUDIOSOCKET
# ============================================================

def read_exact(conn: socket.socket, size: int) -> bytes | None:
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
    Format AudioSocket :
    - 1 byte  : type
    - 2 bytes : longueur payload big-endian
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


def send_audiosocket_frame(conn: socket.socket, msg_type: int, payload: bytes):
    if not payload:
        return

    header = bytes([msg_type]) + struct.pack(">H", len(payload))
    conn.sendall(header + payload)


def drain_queued_audiosocket(
    conn: socket.socket,
    max_duration: float = 4.0,
    quiet_time: float = 0.35
):
    """
    Vide le buffer AudioSocket après TTS pour éviter d'envoyer à Vosk :
    - écho du message de bienvenue
    - bruit accumulé pendant que Piper parlait
    """
    old_timeout = conn.gettimeout()
    dropped_bytes = 0

    start_time = time.time()
    last_data_time = time.time()

    try:
        conn.setblocking(False)

        while True:
            now = time.time()

            if now - start_time > max_duration:
                break

            if now - last_data_time > quiet_time:
                break

            try:
                header = conn.recv(3, socket.MSG_PEEK)
            except BlockingIOError:
                time.sleep(0.01)
                continue
            except Exception:
                break

            if not header:
                break

            if len(header) < 3:
                time.sleep(0.01)
                continue

            msg_type = header[0]
            length = struct.unpack(">H", header[1:3])[0]
            total_len = 3 + length

            try:
                full_frame = conn.recv(total_len, socket.MSG_PEEK)
            except BlockingIOError:
                time.sleep(0.01)
                continue
            except Exception:
                break

            if len(full_frame) < total_len:
                time.sleep(0.01)
                continue

            try:
                conn.recv(total_len)
                last_data_time = time.time()

                if msg_type == 0x10:
                    dropped_bytes += length

                if msg_type == 0x00:
                    break

            except BlockingIOError:
                time.sleep(0.01)
                continue
            except Exception:
                break

    finally:
        conn.settimeout(old_timeout)

    dropped_duration = dropped_bytes / (SAMPLE_RATE * 2)
    print(f"[AUDIO] Buffer nettoyé après TTS : {dropped_bytes} bytes ≈ {dropped_duration:.2f}s")


# ============================================================
# TTS PIPER
# ============================================================

def read_text_file_safely(path: str) -> str:
    """
    Lecture robuste du fichier texte :
    - UTF-8 d'abord
    - fallback latin-1 si ancien encodage
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except UnicodeDecodeError:
        print("[TTS] Fichier non UTF-8, lecture fallback latin-1...")
        with open(path, "r", encoding="latin-1") as f:
            return f.read().strip()


def generate_welcome_pcm() -> bytes:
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

    text = read_text_file_safely(WELCOME_TEXT_FILE)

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

            # Respect du temps réel
            time.sleep(len(chunk) / (TTS_SAMPLE_RATE * 2))

        except Exception as e:
            print(f"[TTS] Erreur envoi audio : {e}")
            break

    duration = total_sent / (TTS_SAMPLE_RATE * 2)
    print(f"[TTS] Message envoyé : {total_sent} bytes ≈ {duration:.2f}s")


# ============================================================
# DÉTECTION PAROLE CUMULATIVE
# ============================================================

class CumulativeSpeechDetector:
    """
    Détection plus robuste que VAD seul.

    Décision parole basée sur :
    - Silero VAD
    - énergie RMS
    - bruit de fond adaptatif
    - ZCR
    - état courant : démarrage ou continuation
    """

    def __init__(self):
        self.noise_floor = 0.004
        self.frame_count = 0

    def reset(self):
        self.noise_floor = 0.004
        self.frame_count = 0

    def extract_features(self, frame_bytes: bytes):
        samples = np.frombuffer(frame_bytes, dtype=np.int16).astype(np.float32)
        samples = samples / 32768.0

        energy = float(np.sqrt(np.mean(samples ** 2)))

        signs = np.sign(samples)
        zcr = float(np.mean(np.abs(np.diff(signs))) / 2.0)

        return samples, energy, zcr

    def silero_prob(self, samples: np.ndarray) -> float:
        tensor = torch.from_numpy(samples)

        with torch.no_grad():
            try:
                return float(vad_model(tensor, SAMPLE_RATE).item())
            except Exception:
                return 0.0

    def update_noise_floor(self, energy: float):
        """
        Mise à jour lente du bruit de fond.
        On ne l'applique que sur les frames considérées non-parole.
        """
        alpha = 0.97
        self.noise_floor = alpha * self.noise_floor + (1 - alpha) * energy

        # Évite que le noise floor devienne absurde
        self.noise_floor = min(max(self.noise_floor, 0.001), 0.05)

    def decide(self, frame_bytes: bytes, in_speech: bool):
        if len(frame_bytes) != FRAME_BYTES:
            return False, 0.0, 0.0, 0.0, self.noise_floor

        self.frame_count += 1

        samples, energy, zcr = self.extract_features(frame_bytes)

        dynamic_energy_threshold = max(
            ENERGY_MIN_ABS,
            self.noise_floor * ENERGY_NOISE_RATIO
        )

        energy_ok = energy >= dynamic_energy_threshold
        zcr_ok = ZCR_MIN <= zcr <= ZCR_MAX

        prob = 0.0

        # Optimisation : si énergie très faible, pas besoin d'appeler Silero
        if not energy_ok:
            self.update_noise_floor(energy)
            return False, prob, energy, zcr, self.noise_floor

        prob = self.silero_prob(samples)

        if in_speech:
            # Quand la phrase est déjà commencée, on est plus souple.
            speech = (
                (prob >= SILERO_CONTINUE_THRESHOLD and energy_ok and zcr_ok)
                or
                (prob >= SILERO_START_THRESHOLD and energy_ok)
            )
        else:
            # Pour démarrer une phrase, on est plus strict.
            speech = (
                prob >= SILERO_START_THRESHOLD
                and energy_ok
                and zcr_ok
            )

        if not speech:
            self.update_noise_floor(energy)

        return speech, prob, energy, zcr, self.noise_floor


# ============================================================
# WEBSOCKET COLAB / VOSK
# ============================================================

def receive_transcriptions(ws):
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
    if audio:
        ws.send(audio)


def send_flush(ws):
    ws.send(json.dumps({"type": "flush"}))


def send_end(ws):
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

    raw_buffer = b""
    pre_roll = deque(maxlen=PRE_ROLL_FRAMES)

    detector = CumulativeSpeechDetector()

    in_speech = False
    start_candidate_frames = 0
    silence_frames = 0
    current_utterance_frames = 0

    total_raw_bytes = 0
    total_sent_bytes = 0
    utterance_index = 0

    vad_start_time = 0.0

    try:
        # 1) Message de bienvenue
        play_welcome_message(conn)

        # 2) Nettoyage audio accumulé pendant TTS
        if DRAIN_AFTER_TTS:
            drain_queued_audiosocket(
                conn,
                max_duration=4.0,
                quiet_time=0.35
            )

        # 3) Petite pause anti-écho
        print("[AUDIO] Pause anti-écho après TTS...")
        time.sleep(0.5)

        vad_start_time = time.time()

        # 4) Connexion Colab/Vosk
        print(f"[WS] Connexion à Colab : {WS_URL}")

        ws = connect(
            WS_URL,
            open_timeout=15,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=5,
            max_size=None
        )

        print("[WS] Connecté")

        recv_thread = threading.Thread(
            target=receive_transcriptions,
            args=(ws,),
            daemon=True
        )
        recv_thread.start()

        # 5) Boucle principale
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

            while len(raw_buffer) >= FRAME_BYTES:
                frame = raw_buffer[:FRAME_BYTES]
                raw_buffer = raw_buffer[FRAME_BYTES:]

                # Fenêtre anti-écho après TTS
                if time.time() - vad_start_time < IGNORE_AFTER_TTS_SECONDS:
                    continue

                speech, prob, energy, zcr, noise = detector.decide(
                    frame,
                    in_speech=in_speech
                )

                # ====================================================
                # CAS 1 : pas encore dans une phrase
                # ====================================================
                if not in_speech:
                    pre_roll.append(frame)

                    if speech:
                        start_candidate_frames += 1

                        if start_candidate_frames >= MIN_START_FRAMES:
                            in_speech = True
                            silence_frames = 0
                            current_utterance_frames = 0
                            utterance_index += 1

                            print(
                                f"\n[VAD+] Début énoncé #{utterance_index} "
                                f"| prob={prob:.2f} "
                                f"| energy={energy:.4f} "
                                f"| noise={noise:.4f} "
                                f"| zcr={zcr:.3f}"
                            )

                            pre_audio = b"".join(pre_roll)

                            send_audio_once(ws, pre_audio)
                            total_sent_bytes += len(pre_audio)

                            pre_roll.clear()

                    else:
                        start_candidate_frames = 0

                # ====================================================
                # CAS 2 : phrase en cours
                # ====================================================
                else:
                    send_audio_once(ws, frame)
                    total_sent_bytes += len(frame)
                    current_utterance_frames += 1

                    if speech:
                        silence_frames = 0
                    else:
                        silence_frames += 1

                        if silence_frames >= SILENCE_FRAMES_LIMIT:
                            print(
                                f"\n[VAD+] Fin énoncé #{utterance_index} "
                                f"| silence={silence_frames} "
                                f"| frames={current_utterance_frames}"
                            )

                            if current_utterance_frames >= MIN_UTTERANCE_FRAMES:
                                silence_tail = (
                                    b"\x00"
                                    * FRAME_BYTES
                                    * POST_ROLL_SILENCE_FRAMES
                                )

                                send_audio_once(ws, silence_tail)
                                total_sent_bytes += len(silence_tail)

                                send_flush(ws)
                            else:
                                print(
                                    f"[VAD+] Énoncé ignoré car trop court : "
                                    f"{current_utterance_frames} frames"
                                )

                            in_speech = False
                            start_candidate_frames = 0
                            silence_frames = 0
                            current_utterance_frames = 0
                            pre_roll.clear()

        # Si appel terminé pendant phrase
        if in_speech and ws:
            print("\n[VAD+] Appel terminé pendant une phrase")

            if current_utterance_frames >= MIN_UTTERANCE_FRAMES:
                print("[VAD+] Flush final avant fermeture")
                send_flush(ws)
            else:
                print("[VAD+] Dernier énoncé ignoré car trop court")

        if ws:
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
        print(f"[AUDIO] Reçu depuis Asterisk : {total_raw_bytes} bytes ≈ {raw_duration:.2f}s")
        print(f"[AUDIO] Envoyé vers Vosk   : {total_sent_bytes} bytes ≈ {sent_duration:.2f}s")
        print("=" * 80 + "\n")


# ============================================================
# SERVEUR PRINCIPAL
# ============================================================

def main():
    print("[BRIDGE] AudioSocket + Détection cumulative + Colab/Vosk + Piper TTS")
    print(f"[BRIDGE] Écoute AudioSocket : {LISTEN_HOST}:{LISTEN_PORT}")
    print(f"[BRIDGE] Serveur STT Colab  : {WS_URL}")
    print(f"[AUDIO] SAMPLE_RATE         : {SAMPLE_RATE}")
    print(f"[AUDIO] FRAME_BYTES         : {FRAME_BYTES}")
    print(f"[AUDIO] FRAME_SECONDS       : {FRAME_SECONDS:.3f}s")
    print(f"[VAD+] SILERO_START         : {SILERO_START_THRESHOLD}")
    print(f"[VAD+] SILERO_CONTINUE      : {SILERO_CONTINUE_THRESHOLD}")
    print(f"[VAD+] ENERGY_MIN_ABS       : {ENERGY_MIN_ABS}")
    print(f"[VAD+] ENERGY_NOISE_RATIO   : {ENERGY_NOISE_RATIO}")
    print(f"[VAD+] MIN_START_FRAMES     : {MIN_START_FRAMES}")
    print(f"[VAD+] SILENCE_FRAMES_LIMIT : {SILENCE_FRAMES_LIMIT}")
    print(f"[VAD+] PRE_ROLL_FRAMES      : {PRE_ROLL_FRAMES}")
    print(f"[TTS] Piper                 : {PIPER_BIN}")
    print(f"[TTS] Modèle                : {PIPER_MODEL}")
    print("[INFO] Pour PJSIP allow=slin, SAMPLE_RATE=8000 est correct.")
    print()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(10)

    print("[BRIDGE] En attente des appels...\n")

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