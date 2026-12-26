from types import SimpleNamespace

import httpx2
import pytest

from app.config import Settings
from app.genie.gate import extract_max_total, is_explicit_yes
from app.genie.prompt import build_system_prompt
from app.genie.voice import transcribe_audio


@pytest.mark.parametrize(
    "text",
    [
        "yes",
        "haan",
        "हाँ",
        "సరే",
        "అవును",
        "sare",
        "ஆம்",
        "சரி",
        "ಹೌದು",
        "അതെ",
        "হ্যাঁ",
        "होय",
        "હા",
        "ہاں",
        "sí",
        "oui",
        "ja",
        "はい",
        "نعم",
    ],
)
def test_multilingual_explicit_yes_accepts(text):
    assert is_explicit_yes(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "haan par 2 kar do",
        "సరే కానీ రెండు చేయండి",
        "sí pero cambia la dirección",
        "oui mais ajoute un coca",
    ],
)
def test_multilingual_explicit_yes_rejects_conditional(text):
    assert is_explicit_yes(text) is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("300 ke andar biryani", 300),
        ("300 के अंदर खाना", 300),
        ("350 లోపు veg lunch", 350),
        ("400 உள் dosa", 400),
        ("menos de 250", 250),
        ("unter 500", 500),
    ],
)
def test_multilingual_max_total(text, expected):
    assert extract_max_total(text) == expected


def test_prompt_supports_any_language_and_hint():
    user = SimpleNamespace(
        city="Hyderabad",
        address_text="Banjara Hills",
        diet="veg",
        allergens=[],
        default_budget=500,
    )
    prompt = build_system_prompt(user, preferred_language="Telugu")
    assert "ANY language" in prompt
    assert "Telugu" in prompt


@pytest.mark.anyio
async def test_transcribe_audio_uses_gemini_and_falls_back_to_groq():
    called = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        called.append(request.url.host)
        if "googleapis" in request.url.host:
            return httpx2.Response(503)
        return httpx2.Response(200, json={"text": "300 లోపు వెజ్ బిర్యానీ"})

    settings = Settings(
        _env_file=None,
        gemini_api_key="g-key",
        groq_api_key="q-key",
    )
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        transcript = await transcribe_audio(
            settings, b"\x00" * 1000, "audio/webm", "Telugu", http_client=client
        )

    assert transcript == "300 లోపు వెజ్ బిర్యానీ"
    assert called == ["generativelanguage.googleapis.com", "api.groq.com"]


@pytest.mark.anyio
async def test_transcribe_audio_turns_no_speech_marker_into_empty_string():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": "NO_SPEECH"}]}}]}
        )

    settings = Settings(_env_file=None, gemini_api_key="g-key")
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler)) as client:
        transcript = await transcribe_audio(
            settings, b"\x00" * 1000, "audio/webm", http_client=client
        )

    assert transcript == ""
