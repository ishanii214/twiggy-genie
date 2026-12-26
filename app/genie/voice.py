"""Speech-to-text transcription in any language via Gemini (with Groq Whisper fallback)."""

import base64

import httpx2

from app.config import Settings

MAX_AUDIO_BYTES = 5 * 1024 * 1024  # 5 MB safety cap
ALLOWED_MIME_PREFIXES = ("audio/", "video/webm")
EMPTY_MARKERS = {"", "NO_SPEECH", "[NO_SPEECH]", "[SILENCE]", "(silence)", "silence"}


class TranscriptionError(Exception):
    """Raised when audio transcription fails or no provider is configured."""


def _normalize_mime(raw: str | None) -> str:
    base = (raw or "audio/webm").split(";")[0].strip().lower()
    if base == "video/webm":
        return "audio/webm"
    return base if base.startswith("audio/") else "audio/webm"


def _extension_for_mime(mime: str) -> str:
    return {
        "audio/webm": "webm",
        "audio/mp4": "m4a",
        "audio/mpeg": "mp3",
        "audio/ogg": "ogg",
        "audio/wav": "wav",
    }.get(mime, "webm")


async def transcribe_audio(
    settings: Settings,
    audio_bytes: bytes,
    mime_type: str | None,
    language_hint: str | None = None,
    *,
    http_client: httpx2.AsyncClient | None = None,
) -> str:
    """Transcribe spoken audio in any language (including code-mixed speech)."""
    if not audio_bytes:
        raise TranscriptionError("Audio clip was empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise TranscriptionError("Audio clip is too large (max 5 MB).")

    mime = _normalize_mime(mime_type)
    errors: list[str] = []

    gemini_key = settings.api_key_for("gemini")
    if gemini_key:
        try:
            return await _transcribe_gemini(
                gemini_key, audio_bytes, mime, language_hint, http_client=http_client
            )
        except TranscriptionError as exc:
            errors.append(f"gemini: {exc}")

    groq_key = settings.api_key_for("groq")
    if groq_key:
        try:
            return await _transcribe_groq(
                groq_key, audio_bytes, mime, language_hint, http_client=http_client
            )
        except TranscriptionError as exc:
            errors.append(f"groq: {exc}")

    if not errors:
        raise TranscriptionError(
            "No transcription provider configured. Set GEMINI_API_KEY or GROQ_API_KEY."
        )
    raise TranscriptionError("; ".join(errors))


async def _transcribe_gemini(
    api_key: str,
    audio_bytes: bytes,
    mime: str,
    language_hint: str | None,
    *,
    http_client: httpx2.AsyncClient | None = None,
) -> str:
    hint = ""
    if language_hint and language_hint != "auto":
        hint = f" Expected language hint: {language_hint} (still transcribe accurately if another language is spoken)."
    prompt = (
        "Transcribe the spoken words verbatim in the exact language and script spoken "
        "(supports any world language and code-mixed speech such as Hinglish, Tanglish, or Tenglish)."
        f"{hint} Return ONLY the transcript text with no quotes, markdown, or explanation. "
        "If there is no clear human speech or only silence/background noise, return exactly NO_SPEECH."
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime,
                            "data": base64.b64encode(audio_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0},
    }

    if http_client is not None:
        resp = await http_client.post(url, json=payload, timeout=30.0)
    else:
        async with httpx2.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload)

    if resp.status_code >= 400:
        raise TranscriptionError(f"HTTP {resp.status_code}")

    data = resp.json()
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text = " ".join(str(p.get("text") or "") for p in parts).strip()
    if text in EMPTY_MARKERS or text.upper() == "NO_SPEECH":
        return ""
    return text


async def _transcribe_groq(
    api_key: str,
    audio_bytes: bytes,
    mime: str,
    language_hint: str | None,
    *,
    http_client: httpx2.AsyncClient | None = None,
) -> str:
    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {api_key}"}
    ext = _extension_for_mime(mime)
    files = {"file": (f"voice.{ext}", audio_bytes, mime)}
    data: dict[str, str] = {"model": "whisper-large-v3-turbo"}
    if language_hint and language_hint != "auto":
        # Whisper expects ISO-639-1 base code (e.g., "hi", "te", "es").
        data["language"] = language_hint.split("-")[0].lower()

    if http_client is not None:
        resp = await http_client.post(url, headers=headers, files=files, data=data, timeout=30.0)
    else:
        async with httpx2.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, files=files, data=data)

    if resp.status_code >= 400:
        raise TranscriptionError(f"HTTP {resp.status_code}")

    return str(resp.json().get("text") or "").strip()
