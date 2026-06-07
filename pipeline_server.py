#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
pipeline_server.py — Pipeline complet Asterisk → STT → LLM → TTS

Architecture :
  Asterisk AudioSocket (slin16 @ 16kHz)
        ↓
  Silero VAD (filtrage silence)
        ↓
  RNNoise (débruitage)
        ↓
  Vosk local (VM) @ 16kHz
        ↓  [transcription finale]
  ConversationManager  (Qwen2.5 via Ollama + RAG)
        ↓  [réponse texte]
  Piper TTS  →  PCM 16kHz s16le
        ↓
  AudioSocket → Asterisk (lecture vers appelant)
"""

import logging
import os
import queue
import subprocess
import tempfile
import json
import socket
import struct
import threading
import time
import uuid
from collections import deque

import numpy as np
import torch
import rnnoise

from vosk import Model as VoskModel, KaldiRecognizer, SetLogLevel

from llm.conversation_manager import ConversationManager


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

log_vad      = logging.getLogger("VAD")
log_tts      = logging.getLogger("TTS")
log_stt      = logging.getLogger("STT")
log_llm      = logging.getLogger("LLM")
log_ws       = logging.getLogger("WS")
log_call     = logging.getLogger("APPEL")
log_audio    = logging.getLogger("AUDIO")
log_pipeline = logging.getLogger("PIPELINE")


# ============================================================
# CONFIGURATION
# ============================================================

LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 6000

VOSK_MODEL_PATH = "/home/saadaoui/PFE/models/vosk-model-fr-0.22"

SAMPLE_RATE = 16000
VAD_FRAME_BYTES = 1024        # 32ms/frame @ 16kHz (16000 * 2 * 0.032)
VAD_THRESHOLD = 0.25        # plus strict — ignore le bruit ambiant
MIN_SPEECH_FRAMES = 20         # ~384ms minimum — évite les déclenchements parasites
SILENCE_FRAMES_LIMIT = 35      # ~1.1s — laisse finir la phrase
PRE_ROLL_FRAMES = 10           # ok
POST_ROLL_SILENCE_FRAMES = 20  # ~640ms — évite de couper la fin
SHOW_PARTIAL = True
SOCKET_TIMEOUT = 10

TTS_ENABLED = True
PIPER_BIN = "/home/saadaoui/voskenv/bin/piper"
PIPER_MODEL = "/home/saadaoui/piper-models/fr/fr_FR-siwis-medium.onnx"
WELCOME_TEXT_FILE = "/home/saadaoui/PFE/tts/welcome.txt"
TTS_SAMPLE_RATE = 8000
TTS_CHUNK_BYTES = 320

CALLERID_FILE = "/tmp/asterisk_callerid.txt"


# ============================================================
# CHARGEMENT SILERO VAD
# ============================================================

log_vad.info("Chargement Silero VAD...")
vad_model, _ = torch.hub.load(
    "snakers4/silero-vad",
    "silero_vad",
    force_reload=False,
    onnx=False,
)
vad_model.eval()
log_vad.info("Prêt.")


# ============================================================
# CHARGEMENT VOSK LOCAL
# ============================================================

SetLogLevel(-1)
log_stt.info("Chargement Vosk local depuis %s ...", VOSK_MODEL_PATH)
vosk_model = VoskModel(VOSK_MODEL_PATH)
log_stt.info("Vosk prêt.")


# ============================================================
# DÉBRUITAGE RNNOISE
# ============================================================

_rnnoise_denoiser = rnnoise.RNNoise()

# RNNoise travaille à 48kHz, frame de 480 samples (10ms)
_RNNOISE_FRAME = 480
_RNNOISE_RATIO = 3   # 48000 / 16000


def _resample_linear(samples: np.ndarray, ratio: int) -> np.ndarray:
    """Upsample par interpolation linéaire — sans dépendance externe."""
    x_old = np.arange(len(samples))
    x_new = np.linspace(0, len(samples) - 1, len(samples) * ratio)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def _downsample_linear(samples: np.ndarray, ratio: int) -> np.ndarray:
    """Downsample par moyennage de blocs — sans dépendance externe."""
    n = (len(samples) // ratio) * ratio
    return samples[:n].reshape(-1, ratio).mean(axis=1).astype(np.float32)


def denoise_frame(frame_bytes: bytes) -> bytes:
    """Débruite une seule frame VAD (1024 bytes / 512 samples @ 16kHz).
    Appelé AVANT le VAD — sans ffmpeg, sans subprocess, latence ~0.5ms.
    En cas d'échec retourne la frame brute.
    """
    if len(frame_bytes) != VAD_FRAME_BYTES:
        return frame_bytes
    try:
        samples_16k = np.frombuffer(frame_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        samples_48k = _resample_linear(samples_16k, _RNNOISE_RATIO)

        denoised = np.zeros_like(samples_48k)
        for i in range(0, len(samples_48k) - _RNNOISE_FRAME + 1, _RNNOISE_FRAME):
            denoised[i:i + _RNNOISE_FRAME] = _rnnoise_denoiser.process_frame(
                samples_48k[i:i + _RNNOISE_FRAME]
            )

        samples_out = _downsample_linear(denoised, _RNNOISE_RATIO)
        return (np.clip(samples_out, -1.0, 1.0) * 32768.0).astype(np.int16).tobytes()
    except Exception as e:
        log_audio.warning("denoise_frame échoué : %s", e)
        return frame_bytes


def denoise_pcm(pcm_bytes: bytes) -> bytes:
    """Débruite un buffer complet avant envoi à Vosk (avec ffmpeg pour qualité maximale).
    En cas d'échec retourne l'audio brut.
    """
    if not pcm_bytes:
        return pcm_bytes
    try:
        up = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error",
             "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", "pipe:0",
             "-f", "s16le", "-ar", "48000", "-ac", "1", "pipe:1"],
            input=pcm_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        samples = np.frombuffer(up.stdout, dtype=np.int16).astype(np.float32) / 32768.0

        denoised = np.zeros_like(samples)
        for i in range(0, len(samples) - _RNNOISE_FRAME + 1, _RNNOISE_FRAME):
            denoised[i:i + _RNNOISE_FRAME] = _rnnoise_denoiser.process_frame(
                samples[i:i + _RNNOISE_FRAME]
            )

        pcm_48k = (np.clip(denoised, -1.0, 1.0) * 32768.0).astype(np.int16).tobytes()
        down = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error",
             "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", "pipe:0",
             "-f", "s16le", "-ar", "16000", "-ac", "1", "pipe:1"],
            input=pcm_48k, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        return down.stdout if down.stdout else pcm_bytes
    except Exception as e:
        log_audio.warning("RNNoise échoué, audio brut utilisé : %s", e)
        return pcm_bytes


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


# ============================================================
# VAD
# ============================================================

def is_speech(frame_bytes: bytes) -> tuple[bool, float]:
    if len(frame_bytes) != VAD_FRAME_BYTES:
        return False, 0.0
    samples = np.frombuffer(frame_bytes, dtype=np.int16).astype(np.float32)
    samples /= 32768.0
    tensor = torch.from_numpy(samples)
    with torch.no_grad():
        try:
            prob = vad_model(tensor, SAMPLE_RATE).item()
        except Exception:
            return False, 0.0
    return prob >= VAD_THRESHOLD, prob


# ============================================================
# TTS PIPER
# ============================================================

def text_to_pcm(text: str) -> bytes:
    if not TTS_ENABLED or not text.strip():
        return b""

    for path, label in [(PIPER_BIN, "Piper"), (PIPER_MODEL, "Modèle Piper")]:
        if not os.path.exists(path):
            log_tts.error("%s introuvable : %s", label, path)
            return b""

    wav_path = raw_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as wf:
            wav_path = wf.name
        with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as rf:
            raw_path = rf.name

        subprocess.run(
            [PIPER_BIN, "--model", PIPER_MODEL, "--output_file", wav_path],
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )

        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-y", "-i", wav_path,
                "-ac", "1", "-ar", str(TTS_SAMPLE_RATE),
                "-f", "s16le", raw_path,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )

        with open(raw_path, "rb") as f:
            pcm = f.read()

        log_tts.info("Audio généré : %d bytes (%.2fs)", len(pcm), len(pcm) / (TTS_SAMPLE_RATE * 2))
        return pcm

    except subprocess.CalledProcessError as e:
        log_tts.error("Erreur commande externe : %s", e.stderr.decode("utf-8", errors="ignore"))
        return b""
    except Exception as e:
        log_tts.error("Erreur : %s", e)
        return b""
    finally:
        for p in [wav_path, raw_path]:
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def generate_welcome_pcm() -> bytes:
    if not os.path.exists(WELCOME_TEXT_FILE):
        log_tts.error("Fichier introuvable : %s", WELCOME_TEXT_FILE)
        return b""
    with open(WELCOME_TEXT_FILE, "r", encoding="utf-8") as f:
        text = f.read().strip()
    if not text:
        log_tts.warning("Message de bienvenue vide")
        return b""
    log_tts.info("Génération du message de bienvenue avec Piper...")
    return text_to_pcm(text)


def play_pcm(conn: socket.socket, pcm_audio: bytes):
    if not pcm_audio:
        return
    total_sent = 0
    for i in range(0, len(pcm_audio), TTS_CHUNK_BYTES):
        chunk = pcm_audio[i:i + TTS_CHUNK_BYTES]
        try:
            send_audiosocket_frame(conn, 0x10, chunk)
            total_sent += len(chunk)
            time.sleep(len(chunk) / (TTS_SAMPLE_RATE * 2))
        except Exception as e:
            log_tts.error("Erreur envoi audio : %s", e)
            break
    log_tts.info("Envoyé : %d bytes ≈ %.2fs", total_sent, total_sent / (TTS_SAMPLE_RATE * 2))


# ============================================================
# STT VOSK LOCAL
# ============================================================

def transcribe_and_process(
    audio_buffer: bytes,
    tts_queue: queue.Queue,
    session,
    manager: ConversationManager,
):
    if not audio_buffer:
        return

    # ── Débruitage RNNoise avant transcription ───────────────
    audio_buffer = denoise_pcm(audio_buffer)
    # ────────────────────────────────────────────────────────

    rec = KaldiRecognizer(vosk_model, SAMPLE_RATE)
    rec.AcceptWaveform(audio_buffer)
    result = json.loads(rec.FinalResult())
    text = result.get("text", "").strip()

    if not text:
        return

    log_stt.info("FINAL : %s", text)
    log_llm.info("Tour patient : %r", text)

    try:
        llm_response = manager.process_turn(session, text)
    except Exception as e:
        log_llm.error("Erreur : %s", e)
        llm_response = "Je suis désolé, une erreur est survenue."

    log_llm.info("Réponse : %r", llm_response)

    pcm = text_to_pcm(llm_response)
    if pcm:
        tts_queue.put(pcm)


# ============================================================
# TRAITEMENT D'UN APPEL
# ============================================================

def handle_call(conn: socket.socket, addr):
    print("\n" + "=" * 80)
    print(f"[APPEL] Connexion depuis {addr}")
    print("=" * 80)

    conn.settimeout(SOCKET_TIMEOUT)

    # ── Récupération CallerID depuis fichier écrit par Asterisk ──────
    caller_phone = ""
    try:
        with open(CALLERID_FILE, "r") as f:
            caller_phone = f.read().strip()
        print(f"[APPEL] CallerID : {caller_phone}")
    except Exception:
        print("[APPEL] CallerID non disponible — patient inconnu")
    # ─────────────────────────────────────────────────────────────────

    manager = ConversationManager()
    session_id = str(uuid.uuid4())
    session = manager.start_call(call_id=session_id, caller_phone=caller_phone)
    print(f"[LLM] Session démarrée : {session_id[:8]} | CallerID : {caller_phone or 'inconnu'}")

    tts_queue: queue.Queue = queue.Queue()

    raw_buffer = b""
    pre_roll = deque(maxlen=PRE_ROLL_FRAMES)
    speech_buffer = b""

    in_speech = False
    speech_candidate_frames = 0
    silence_frames = 0

    total_raw_bytes = 0
    total_sent_bytes = 0
    utterance_index = 0

    tts_playing = threading.Event()

    def _tts_player():
        while True:
            try:
                pcm = tts_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if pcm is None:
                break
            tts_playing.set()
            print("[TTS] Lecture vers Asterisk...")
            play_pcm(conn, pcm)
            tts_playing.clear()
            tts_queue.task_done()

    tts_thread = threading.Thread(target=_tts_player, daemon=True)
    tts_thread.start()

    try:
        welcome_pcm = generate_welcome_pcm()
        if welcome_pcm:
            tts_playing.set()
            play_pcm(conn, welcome_pcm)
            tts_playing.clear()
        else:
            first_msg = session.conversation[0]["content"] if session.conversation else ""
            if first_msg:
                pcm = text_to_pcm(first_msg)
                if pcm:
                    tts_playing.set()
                    play_pcm(conn, pcm)
                    tts_playing.clear()

        print("[STT] Vosk local actif.")

        while True:
            msg_type, payload = read_audiosocket_frame(conn)

            if msg_type is None:
                print("\n[APPEL] Connexion fermée")
                break

            if msg_type == 0x00:
                print("\n[APPEL] Fin reçue (hangup)")
                break

            if msg_type != 0x10:
                continue

            if not payload:
                continue

            if tts_playing.is_set():
                continue

            total_raw_bytes += len(payload)
            raw_buffer += payload

            while len(raw_buffer) >= VAD_FRAME_BYTES:
                frame = raw_buffer[:VAD_FRAME_BYTES]
                raw_buffer = raw_buffer[VAD_FRAME_BYTES:]

                speech, prob = is_speech(frame)

                if not in_speech:
                    pre_roll.append(frame)

                    if speech:
                        speech_candidate_frames += 1

                        if speech_candidate_frames >= MIN_SPEECH_FRAMES:
                            in_speech = True
                            silence_frames = 0
                            utterance_index += 1

                            print(f"\n[VAD] Début énoncé #{utterance_index} | prob={prob:.2f}")

                            pre_audio = b"".join(pre_roll)
                            speech_buffer = pre_audio
                            total_sent_bytes += len(pre_audio)
                            pre_roll.clear()
                    else:
                        speech_candidate_frames = 0

                else:
                    speech_buffer += frame
                    total_sent_bytes += len(frame)

                    if speech:
                        silence_frames = 0
                    else:
                        silence_frames += 1

                        if silence_frames >= SILENCE_FRAMES_LIMIT:
                            print(f"\n[VAD] Fin énoncé #{utterance_index} | silence={silence_frames}")

                            silence_tail = b"\x00" * VAD_FRAME_BYTES * POST_ROLL_SILENCE_FRAMES
                            speech_buffer += silence_tail
                            total_sent_bytes += len(silence_tail)

                            buf_to_transcribe = speech_buffer
                            speech_buffer = b""

                            threading.Thread(
                                target=transcribe_and_process,
                                args=(buf_to_transcribe, tts_queue, session, manager),
                                daemon=True,
                            ).start()

                            in_speech = False
                            speech_candidate_frames = 0
                            silence_frames = 0
                            pre_roll.clear()

        if in_speech and speech_buffer:
            print("\n[VAD] Flush final avant fermeture")
            transcribe_and_process(speech_buffer, tts_queue, session, manager)
            speech_buffer = b""

        time.sleep(1)

    except Exception as e:
        print(f"\n[ERREUR] {e}")

    finally:
        tts_queue.put(None)
        tts_thread.join(timeout=5)

        manager.end_call(session)

        try:
            conn.close()
        except Exception:
            pass

        raw_duration = total_raw_bytes / (SAMPLE_RATE * 2)
        sent_duration = total_sent_bytes / (SAMPLE_RATE * 2)

        print()
        print("[APPEL] Terminé")
        print(f"[AUDIO] Reçu depuis Asterisk : {total_raw_bytes} bytes  {raw_duration:.2f}s")
        print(f"[AUDIO] Envoyé vers STT      : {total_sent_bytes} bytes  {sent_duration:.2f}s")
        print(f"[LLM]   Session              : {session_id[:8]}")
        print("=" * 80 + "\n")


# ============================================================
# SERVEUR PRINCIPAL
# ============================================================

def main():
    print("[PIPELINE] AudioSocket + VAD + STT Vosk local + LLM + TTS Piper")
    print(f"[PIPELINE] Écoute AudioSocket : {LISTEN_HOST}:{LISTEN_PORT}")
    print(f"[STT]      Modèle Vosk local  : {VOSK_MODEL_PATH}")
    print(f"[AUDIO]    SAMPLE_RATE        : {SAMPLE_RATE}")
    print(f"[VAD]      FRAME_BYTES        : {VAD_FRAME_BYTES}")
    print(f"[VAD]      THRESHOLD          : {VAD_THRESHOLD}")
    print(f"[TTS]      Piper              : {PIPER_BIN}")
    print(f"[TTS]      Modèle             : {PIPER_MODEL}")
    print()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(10)

    while True:
        conn, addr = srv.accept()
        threading.Thread(
            target=handle_call,
            args=(conn, addr),
            daemon=True,
        ).start()


if __name__ == "__main__":
    main()