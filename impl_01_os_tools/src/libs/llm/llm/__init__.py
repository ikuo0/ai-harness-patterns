"""Minimal non-streaming Ollama HTTP client."""

import json
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from impl_01_os_tools.src.libs.definitions.config_template import config_template

DEFAULT_MODEL = config_template["model"]
DEFAULT_TIMEOUT = config_template["llm_timeout"]


class InvalidTokenUsageError(ValueError):
    """A chat response did not contain valid token usage."""

    def __init__(self, response: dict[str, Any]) -> None:
        super().__init__("Ollama response must contain non-negative prompt_eval_count and eval_count")
        self.response = response


def validate_host(host: str) -> None:
    if not isinstance(host, str) or not host.strip():
        raise ValueError("Ollama host must be a non-empty string")


def _request(
    endpoint: str,
    payload: dict[str, Any] | None = None,
    *,
    host: str,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    validate_host(host)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = Request(
        f"{host.rstrip('/')}{endpoint}",
        data=body,
        headers={"Content-Type": "application/json"} if body is not None else {},
        method="POST" if body is not None else "GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama HTTP {error.code}: {detail}") from error
    if not isinstance(result, dict):
        raise ValueError("Ollama returned a JSON value that is not an object")
    return result


def get_version(host: str, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Get Ollama's version information."""
    return _request("/api/version", host=host, timeout=timeout)


def list_models(host: str, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Get Ollama's locally available models."""
    return _request("/api/tags", host=host, timeout=timeout)


def chat(
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    *,
    host: str,
    timeout: float = DEFAULT_TIMEOUT,
    think: bool | None = None,
) -> dict[str, Any]:
    """Send one chat request and return the complete Ollama response."""
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    if not isinstance(messages, list) or not messages or not all(isinstance(item, dict) for item in messages):
        raise ValueError("messages must be a non-empty list of objects")
    if tools is not None and (not isinstance(tools, list) or not all(isinstance(item, dict) for item in tools)):
        raise ValueError("tools must be a list of objects")
    if think is not None and not isinstance(think, bool):
        raise ValueError("think must be a boolean or None")
    payload: dict[str, Any] = {"model": model, "messages": messages, "stream": False}
    if tools is not None:
        payload["tools"] = tools
    if think is not None:
        payload["think"] = think
    response = _request("/api/chat", payload, host=host, timeout=timeout)
    prompt_tokens = response.get("prompt_eval_count")
    completion_tokens = response.get("eval_count")
    if (
        not isinstance(prompt_tokens, int)
        or isinstance(prompt_tokens, bool)
        or prompt_tokens < 0
        or not isinstance(completion_tokens, int)
        or isinstance(completion_tokens, bool)
        or completion_tokens < 0
    ):
        raise InvalidTokenUsageError(response)
    response["total_tokens"] = prompt_tokens + completion_tokens
    return response
