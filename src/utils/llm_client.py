"""Groq transport for grounded text generation with deterministic fallback."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter

from groq import APIConnectionError, APIError, APIStatusError, APITimeoutError, Groq

from config.settings import GROQ_BASE_URL, ConfigurationError, Settings, groq_model, require_api_key
from src.utils.service_errors import ServiceError


@dataclass(frozen=True)
class TextResult:
    text: str
    used_fallback: bool
    reason: str | None = None


@contextmanager
def connect_groq(settings: Settings) -> Iterator[Groq]:
    """Use Groq's fixed HTTPS endpoint and a bounded transport retry budget."""
    key = require_api_key("GROQ_API_KEY")
    with Groq(
        api_key=key, base_url=GROQ_BASE_URL, timeout=settings.timeout_seconds,
        max_retries=settings.attempts - 1,
    ) as client:
        yield client


@contextmanager
def _safe_groq_error() -> Iterator[None]:
    try:
        yield
    except APITimeoutError:
        raise ServiceError("Groq request timed out", reachable=False) from None
    except APIConnectionError:
        raise ServiceError("Groq connection failed", reachable=False) from None
    except APIStatusError as error:
        raise ServiceError(f"Groq HTTP {error.status_code}", status=error.status_code) from None
    except APIError:
        raise ServiceError("Groq SDK could not process the response") from None


def list_models(client: Groq) -> list[str]:
    """Retrieve enabled model IDs without dumping account or response metadata."""
    with _safe_groq_error():
        models = client.models.list()
    return sorted({entry.id for entry in models.data if getattr(entry, "active", None) is not False})


def complete_text(
    client: Groq, *, system: str, prompt: str, model: str | None = None, max_tokens: int = 512,
) -> str:
    """Return a complete, nonempty text response from a single bounded request."""
    model = model or groq_model()
    result = _completion(client, model, [
                {"role": "system", "content": system}, {"role": "user", "content": prompt},
    ], max_tokens)
    if not result.choices:
        raise ServiceError("Groq returned no choices", reachable=True)
    choice = result.choices[0]
    text = choice.message.content
    if choice.finish_reason != "stop" or not isinstance(text, str) or not text.strip():
        raise ServiceError("Groq returned incomplete or empty text", reachable=True)
    return text.strip()


def _completion(client, model, messages, max_tokens):
    options = {"reasoning_effort": "low"} if model in ("openai/gpt-oss-20b", "openai/gpt-oss-120b") else {}
    with _safe_groq_error():
        return client.chat.completions.create(model=model, messages=messages,
                                              max_completion_tokens=max_tokens, temperature=0, **options)


def generate_with_fallback(
    settings: Settings, *, system: str, prompt: str, fallback: Callable[[], str],
) -> TextResult:
    """Use caller-provided deterministic text on configuration or provider failure."""
    try:
        with connect_groq(settings) as client:
            text = complete_text(client, system=system, prompt=prompt)
    except (ConfigurationError, ServiceError) as error:
        return TextResult(fallback(), True, str(error))
    return TextResult(text, False)


def grounded_style(settings: Settings, report: str):
    """Let Groq choose emphasis only. Rendering retains all authoritative values."""
    start = perf_counter()
    prompt = "Choose only weather or air as the opening topic for this report.\n" + report
    reply, tokens = "", None
    model, http_status = None, None
    try:
        model = groq_model()
        with connect_groq(settings) as client:
            result = _completion(client, model, [{"role": "user", "content": prompt}], 128)
            tokens = getattr(getattr(result, "usage", None), "total_tokens", None)
            if result.choices and result.choices[0].finish_reason == "stop":
                reply = (result.choices[0].message.content or "").strip().lower()
        status = "ok" if reply in ("weather", "air") else "invalid_response"
    except (ConfigurationError, ServiceError) as error:
        status = type(error).__name__
        http_status = getattr(error, "status", None)
    accepted = status == "ok"
    return (reply if accepted else "weather"), {
        "prompt": prompt, "response": reply if accepted else None, "model": model,
        "latency_ms": round((perf_counter()-start)*1000, 2), "tokens": tokens,
        "status": status, "http_status": http_status, "fallback": not accepted,
    }
