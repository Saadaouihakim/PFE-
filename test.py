import sys
import json
import wave
import subprocess
import numpy as np

VOSK_MODEL_PATH = "/home/saadaoui/PFE/models/vosk-model-fr-0.22"
TARGET_RATE = 8000

def load_wav_as_pcm8k(wav_path):
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error",
         "-i", wav_path, "-ac", "1", "-ar", str(TARGET_RATE),
         "-f", "s16le", "pipe:1"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if not result.stdout:
        print("[ERREUR] ffmpeg:", result.stderr.decode("utf-8", errors="ignore"))
        sys.exit(1)
    return result.stdout

def apply_rnnoise(pcm_8k):
    import rnnoise
    denoiser = rnnoise.RNNoise()
    FRAME = 480

    up = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error",
         "-f", "s16le", "-ar", "8000", "-ac", "1", "-i", "pipe:0",
         "-f", "s16le", "-ar", "48000", "-ac", "1", "pipe:1"],
        input=pcm_8k, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    samples = np.frombuffer(up.stdout, dtype=np.int16).astype(np.float32) / 32768.0

    denoised = np.zeros_like(samples)
    n_frames = 0
    for i in range(0, len(samples) - FRAME + 1, FRAME):
        denoised[i:i + FRAME] = denoiser.process_frame(samples[i:i + FRAME])
        n_frames += 1
    print("[RNNOISE] trames traitees:", n_frames)

    pcm_48k = (np.clip(denoised, -1.0, 1.0) * 32768.0).astype(np.int16).tobytes()
    down = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error",
         "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", "pipe:0",
         "-f", "s16le", "-ar", "8000",  "-ac", "1", "pipe:1"],
        input=pcm_48k, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    return down.stdout

def transcribe(pcm_8k, label):
    from vosk import Model, KaldiRecognizer, SetLogLevel
    SetLogLevel(-1)
    model = Model(VOSK_MODEL_PATH)
    rec = KaldiRecognizer(model, TARGET_RATE)
    rec.AcceptWaveform(pcm_8k)
    result = json.loads(rec.FinalResult())
    text = result.get("text", "").strip()
    print("[" + label + "] --> " + repr(text))
    return text

def save_wav(pcm_8k, path):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_RATE)
        wf.writeframes(pcm_8k)
    print("[SAVED] " + path)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test.py fichier.wav")
        sys.exit(1)

    wav_path = sys.argv[1]
    print("\n" + "="*50)
    print("Fichier : " + wav_path)
    print("="*50 + "\n")

    print("[1/4] Chargement WAV...")
    pcm_brut = load_wav_as_pcm8k(wav_path)
    print("      " + str(len(pcm_brut)) + " bytes  " + str(round(len(pcm_brut)/(TARGET_RATE*2), 2)) + "s\n")

    print("[2/4] Transcription SANS RNNoise :")
    texte_brut = transcribe(pcm_brut, "SANS RNNOISE")
    print()

    print("[3/4] Application RNNoise...")
    pcm_denoised = apply_rnnoise(pcm_brut)
    print()

    print("[4/4] Transcription AVEC RNNoise :")
    texte_denoised = transcribe(pcm_denoised, "AVEC RNNOISE")
    print()

    save_wav(pcm_brut,     "/tmp/test_brut.wav")
    save_wav(pcm_denoised, "/tmp/test_denoised.wav")

    print("\n" + "="*50)
    print("RESULTAT")
    print("="*50)
    print("SANS RNNoise : " + repr(texte_brut))
    print("AVEC RNNoise : " + repr(texte_denoised))
    print("="*50)
    print("\nEcoute : aplay /tmp/test_brut.wav")
    print("         aplay /tmp/test_denoised.wav\n")
