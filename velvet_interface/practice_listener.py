# SPDX-License-Identifier: GPL-3.0-only
"""One bounded local recording. Only fixed rehearsal tokens reach the UI."""
import json
import sys
from pathlib import Path


def classify(text):
    return {"i am okay": "ok", "i need help": "help",
            "passenger assisting": "assist"}.get(" ".join(text.lower().split()), "unknown")


def listen(path):
    if not Path(path).is_dir():
        return "unavailable"
    import sounddevice
    import vosk

    vosk.SetLogLevel(-1)
    model = vosk.Model(model_path=path)
    recognizer = vosk.KaldiRecognizer(model, 16000)
    with sounddevice.RawInputStream(samplerate=16000, channels=1, dtype="int16") as mic:
        print("ready", flush=True)
        audio, overflow = mic.read(64000)
    if overflow:
        return "unknown"
    recognizer.AcceptWaveform(bytes(audio))
    return classify(json.loads(recognizer.FinalResult())["text"])


if __name__ == "__main__":
    try:
        result = listen(sys.argv[1])
    except Exception:
        result = "unavailable"
    print(result, flush=True)
