"""Build a read-only configuration from defaults and application arguments."""

import math
from pathlib import Path
from typing import NamedTuple

from impl_01_os_tools.src.libs.definitions.config_template import config_template


class Config(NamedTuple):
    document_root: str
    history_directory: str
    log_directory: str
    model: str
    ollama_host: str
    llm_timeout: float
    llm_think: bool | None
    system_prompt_template: str
    history_retention_days: int
    history_max_files: int
    harness_max_calls: int
    harness_max_tokens: int
    harness_token_buffer: int


def create_config(
    document_root: str | Path,
    history_directory: str | Path,
    *,
    log_directory: str | Path | None = None,
    ollama_host: str | None = None,
    model: str | None = None,
    llm_timeout: float | None = None,
    llm_think: bool | None = None,
    system_prompt_template: str | None = None,
    history_retention_days: int | None = None,
    history_max_files: int | None = None,
    harness_max_calls: int | None = None,
    harness_max_tokens: int | None = None,
    harness_token_buffer: int | None = None,
) -> Config:
    """Resolve and validate app-supplied values without reading the environment."""
    if not isinstance(document_root, (str, Path)) or not isinstance(history_directory, (str, Path)):
        raise ValueError("document_root and history_directory must be paths")
    root = str(document_root)
    history = str(history_directory)
    selected_log_directory = config_template["log_directory"] if log_directory is None else log_directory
    if not isinstance(selected_log_directory, (str, Path)) or not str(selected_log_directory).strip():
        raise ValueError("log_directory must be a non-empty path")
    selected_model = config_template["model"] if model is None else model
    selected_host = config_template["ollama_host"] if ollama_host is None else ollama_host
    selected_timeout = config_template["llm_timeout"] if llm_timeout is None else llm_timeout
    selected_think = config_template["llm_think"] if llm_think is None else llm_think
    selected_prompt = (
        config_template["system_prompt_template"]
        if system_prompt_template is None else system_prompt_template
    )
    selected_retention = (
        config_template["history_retention_days"]
        if history_retention_days is None else history_retention_days
    )
    selected_max_files = (
        config_template["history_max_files"] if history_max_files is None else history_max_files
    )
    selected_max_calls = (
        config_template["harness_max_calls"] if harness_max_calls is None else harness_max_calls
    )
    selected_max_tokens = (
        config_template["harness_max_tokens"] if harness_max_tokens is None else harness_max_tokens
    )
    selected_token_buffer = (
        config_template["harness_token_buffer"] if harness_token_buffer is None else harness_token_buffer
    )

    if not root.strip() or not history.strip():
        raise ValueError("document_root and history_directory must not be empty")
    if not isinstance(selected_model, str) or not selected_model.strip():
        raise ValueError("model must be a non-empty string")
    if not isinstance(selected_host, str) or not selected_host.strip():
        raise ValueError("ollama_host must be a non-empty string")
    if (
        not isinstance(selected_timeout, (int, float))
        or isinstance(selected_timeout, bool)
        or not math.isfinite(selected_timeout)
        or selected_timeout <= 0
    ):
        raise ValueError("llm_timeout must be a positive finite number")
    if not isinstance(selected_prompt, str):
        raise ValueError("system_prompt_template must be a string")
    if selected_think is not None and not isinstance(selected_think, bool):
        raise ValueError("llm_think must be a boolean or None")
    if not isinstance(selected_retention, int) or isinstance(selected_retention, bool) or selected_retention < 0:
        raise ValueError("history_retention_days must be a non-negative integer")
    if not isinstance(selected_max_files, int) or isinstance(selected_max_files, bool) or selected_max_files < 0:
        raise ValueError("history_max_files must be a non-negative integer")
    if not isinstance(selected_max_calls, int) or isinstance(selected_max_calls, bool) or selected_max_calls <= 0:
        raise ValueError("harness_max_calls must be a positive integer")
    if not isinstance(selected_max_tokens, int) or isinstance(selected_max_tokens, bool) or selected_max_tokens <= 0:
        raise ValueError("harness_max_tokens must be a positive integer")
    if not isinstance(selected_token_buffer, int) or isinstance(selected_token_buffer, bool) or selected_token_buffer < 0:
        raise ValueError("harness_token_buffer must be a non-negative integer")

    return Config(
        document_root=root,
        history_directory=history,
        log_directory=str(selected_log_directory),
        model=selected_model,
        ollama_host=selected_host,
        llm_timeout=float(selected_timeout),
        llm_think=selected_think,
        system_prompt_template=selected_prompt.format(document_root=root),
        history_retention_days=selected_retention,
        history_max_files=selected_max_files,
        harness_max_calls=selected_max_calls,
        harness_max_tokens=selected_max_tokens,
        harness_token_buffer=selected_token_buffer,
    )
