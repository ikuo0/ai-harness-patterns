"""Submit one LLM query and save its request and response."""

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

from impl_01_os_tools.src.libs.llm.llm import DEFAULT_MODEL, DEFAULT_TIMEOUT, chat, validate_host


def query(
    prompt: str,
    system_prompt: str,
    document_root: str | Path,
    output_prompt: str | Path,
    output_result: str | Path,
    model: str = DEFAULT_MODEL,
    *,
    host: str,
    user: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Send one query, retaining the complete request and Ollama response."""
    validate_host(host)
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must not be empty")
    if not isinstance(system_prompt, str):
        raise ValueError("system_prompt must be a string")
    if not Path(document_root).is_dir():
        raise ValueError(f"document_root is not a directory: {document_root}")
    prompt_path = Path(output_prompt)
    result_path = Path(output_result)
    if prompt_path.resolve() == result_path.resolve():
        raise ValueError("output_prompt and output_result must be different files")
    for path in (prompt_path, result_path):
        if os.path.lexists(path):
            raise FileExistsError(f"Output already exists: {path}")

    start_time = time.time_ns() // 1_000_000
    start_monotonic = time.monotonic_ns()
    user_id = user if user is not None else str(uuid.uuid4())
    messages = [
        {"role": "system", "content": f"{system_prompt}\n\nDocument root: {document_root}"},
        {"role": "user", "content": prompt},
    ]
    request_record = {
        "metadata": {"timestamp": start_time, "user": user_id},
        "prompt": prompt,
        "model": model,
        "messages": messages,
    }
    if tools is not None:
        request_record["tools"] = tools

    result_created = False
    completed = False
    try:
        with result_path.open("x", encoding="utf-8") as result_file:
            result_created = True
            with prompt_path.open("x", encoding="utf-8") as prompt_file:
                json.dump(request_record, prompt_file, ensure_ascii=False, indent=2)
                prompt_file.write("\n")

            response = chat(model, messages, tools, host=host, timeout=timeout)
            message = response.get("message")
            if not isinstance(message, dict) or not isinstance(message.get("content"), str):
                raise ValueError("Invalid Ollama chat response")
            tool_calls = message.get("tool_calls")
            if tool_calls is not None and not isinstance(tool_calls, list):
                raise ValueError("Invalid Ollama tool_calls")
            if not isinstance(response.get("done"), bool):
                raise ValueError("Invalid Ollama completion status")
            if tool_calls:
                output_type = "tool_call"
            elif response["done"] and response.get("done_reason") in (None, "stop"):
                output_type = "final"
            else:
                output_type = "assistant"
            end_time = time.time_ns() // 1_000_000
            elapsed_time = (time.monotonic_ns() - start_monotonic) // 1_000_000
            result = {
                "metadata": {
                    "start_time": start_time,
                    "end_time": end_time,
                    "elapsed_time": elapsed_time,
                    "user": user_id,
                },
                "outputs": [{
                    "type": output_type,
                    "metadata": {
                        "start_time": start_time,
                        "end_time": end_time,
                        "elapsed_time": elapsed_time,
                    },
                    "response": response,
                }],
            }
            json.dump(result, result_file, ensure_ascii=False, indent=2)
            result_file.write("\n")
        completed = True
    finally:
        if result_created and not completed:
            result_path.unlink()
    return result
