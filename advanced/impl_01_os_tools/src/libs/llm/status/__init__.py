"""Check Ollama connectivity, model availability, and model response."""

from typing import Any

from impl_01_os_tools.src.libs.llm.llm import DEFAULT_MODEL, DEFAULT_TIMEOUT, chat, get_version, list_models


def check_status(
    model: str = DEFAULT_MODEL,
    *,
    host: str,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Check the server and, when installed, request a response from the model."""
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    version = get_version(host, timeout)
    models = list_models(host, timeout)
    entries = models.get("models")
    if (
        not isinstance(version.get("version"), str)
        or not isinstance(entries, list)
        or not all(isinstance(entry, dict) and isinstance(entry.get("name"), str) for entry in entries)
    ):
        raise ValueError("Invalid Ollama version or model list response")
    names = [entry["name"] for entry in entries]
    normalized_model = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
    available = any(
        (name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest") == normalized_model
        for name in names
    )
    status: dict[str, Any] = {
        "server_reachable": True,
        "version": version["version"],
        "models": names,
        "model": model,
        "model_available": available,
        "model_responded": None,
    }
    if available:
        response = chat(
            model,
            [{"role": "user", "content": "Reply with OK."}],
            host=host,
            timeout=timeout,
        )
        message = response.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ValueError("Invalid Ollama chat response")
        status["model_responded"] = bool(message["content"].strip())
        status["response"] = response
    return status
