"""Voice: ElevenLabs speech-to-text / text-to-speech (if ELEVENLABS_API_KEY is set) + command parsing.
Without a key the browser does STT/TTS itself and only sends us the transcript."""
import os
import re

import httpx

from . import catalog, config

EL_BASE = "https://api.elevenlabs.io/v1"
VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
TTS_MODEL = os.environ.get("ELEVENLABS_TTS_MODEL", "eleven_flash_v2_5")
STT_MODEL = os.environ.get("ELEVENLABS_STT_MODEL", "scribe_v1")

KEYWORDS = {
    "streamflix": ["streamflix", "stream flix", "streaming", "netflix", "films", "movies", "tv"],
    "fitgym": ["fitgym", "fit gym", "gym", "fitness"],
    "calmly": ["calmly", "calm", "meditation", "trial", "mindfulness"],
}
VERBS = r"\b(cancel|stop|end|kill|quit|get rid|unsubscribe|close|terminate)\b"


def parse_command(text: str) -> dict:
    t = (text or "").lower()
    if not re.search(VERBS, t):
        return {"action": "none", "reply": "Say something like: cancel my gym."}
    if re.search(r"\b(all|everything|every one|each)\b", t):
        return {"action": "cancel_all", "reply": "Cancelling everything the agent can reach."}
    for key, words in KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", t) for w in words):
            return {"action": "cancel", "service": key, "reply": f"On it. Cancelling {catalog.SERVICES[key]['name']}."}
    return {"action": "none", "reply": "I can cancel StreamFlix, FitGym or Calmly. Which one?"}


def _headers():
    return {"xi-api-key": config.ELEVENLABS_API_KEY}


async def transcribe(audio: bytes, filename: str, content_type: str) -> str:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{EL_BASE}/speech-to-text", headers=_headers(),
                         data={"model_id": STT_MODEL, "language_code": "en"},
                         files={"file": (filename, audio, content_type or "audio/webm")})
        r.raise_for_status()
        return r.json().get("text", "")


async def tts(text: str) -> bytes:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{EL_BASE}/text-to-speech/{VOICE_ID}", headers=_headers(),
                         params={"output_format": "mp3_44100_128"},
                         json={"text": text[:600], "model_id": TTS_MODEL})
        r.raise_for_status()
        return r.content
