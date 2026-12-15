"""Run an Ollama tool-calling loop without persisting its history."""

import json
import logging
import time
from pathlib import Path
from typing import Any

from impl_01_os_tools.src.libs.llm.llm import InvalidTokenUsageError, chat, validate_host
from impl_01_os_tools.src.libs.tools.command_executor import execute_command


_LOGGER = logging.getLogger(__name__)
_TOOLS = [{
    "type": "function",
    "function": {
        "name": "execute_command",
        "description": "Execute a command in the document root and return stdout, stderr and the exit code.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Command to execute"},
                "args": {"type": "array", "items": {"type": "string"}, "description": "Command arguments"},
            },
            "required": ["command", "args"],
        },
    },
}]


class HarnessError(RuntimeError):
    """A harness failure with the partial result available to the caller."""

    def __init__(self, message: str, result: dict[str, Any]) -> None:
        super().__init__(message)
        self.result = result


class TokenLimitExceeded(HarnessError):
    """The cumulative token budget plus buffer exceeded the configured limit."""


class LoopLimitExceeded(HarnessError):
    """The model did not finish within the configured number of calls."""


def run_harness(
    prompt: str,
    system_prompt: str,
    document_root: str | Path,
    *,
    host: str,
    model: str,
    max_calls: int,
    max_tokens: int,
    token_buffer: int,
    timeout: float,
    think: bool | None = None,
) -> dict[str, Any]:
    """Run a bounded tool loop, returning events for the application to persist."""
    validate_host(host)
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must not be empty")
    if not isinstance(system_prompt, str):
        raise ValueError("system_prompt must be a string")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    if not Path(document_root).is_dir():
        raise ValueError(f"document_root is not a directory: {document_root}")
    if not isinstance(max_calls, int) or isinstance(max_calls, bool) or max_calls <= 0:
        raise ValueError("max_calls must be a positive integer")
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens <= 0:
        raise ValueError("max_tokens must be a positive integer")
    if not isinstance(token_buffer, int) or isinstance(token_buffer, bool) or token_buffer < 0:
        raise ValueError("token_buffer must be a non-negative integer")
    if think is not None and not isinstance(think, bool):
        raise ValueError("think must be a boolean or None")

    start_time = time.time_ns() // 1_000_000
    start_monotonic = time.monotonic_ns()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{system_prompt}\n\nDocument root: {document_root}"},
        {"role": "user", "content": prompt},
    ]
    outputs: list[dict[str, Any]] = [{
        "type": "input",
        "response": {"messages": messages.copy(), "tools": _TOOLS},
    }]
    if think is not None:
        outputs[0]["response"]["think"] = think
    calls = 0
    total_tokens = 0

    def result() -> dict[str, Any]:
        return {
            "metadata": {
                "start_time": start_time,
                "end_time": time.time_ns() // 1_000_000,
                "elapsed_time": (time.monotonic_ns() - start_monotonic) // 1_000_000,
                "model": model,
                "llm_calls": calls,
                "total_tokens": total_tokens,
                "max_calls": max_calls,
                "max_tokens": max_tokens,
                "token_buffer": token_buffer,
            },
            "outputs": outputs,
            "messages": messages,
        }

    while calls < max_calls:
        if total_tokens + token_buffer > max_tokens:
            raise TokenLimitExceeded("Cumulative token budget exceeded", result())
        calls += 1
        try:
            response = chat(model, messages, _TOOLS, host=host, timeout=timeout, think=think)
        except InvalidTokenUsageError as error:
            outputs.append({"type": "error", "error": str(error), "response": error.response})
            raise HarnessError(str(error), result()) from error
        except (OSError, ValueError, RuntimeError) as error:
            outputs.append({"type": "error", "error": str(error)})
            raise HarnessError(f"LLM request failed: {error}", result()) from error

        total_tokens += response["total_tokens"]
        message = response.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            outputs.append({"type": "error", "error": "Invalid Ollama message", "response": response})
            raise HarnessError("Invalid Ollama message", result())
        tool_calls = message.get("tool_calls")
        if tool_calls is not None and not isinstance(tool_calls, list):
            outputs.append({"type": "error", "error": "Invalid Ollama tool_calls", "response": response})
            raise HarnessError("Invalid Ollama tool_calls", result())
        if not isinstance(response.get("done"), bool):
            outputs.append({"type": "error", "error": "Invalid Ollama completion status", "response": response})
            raise HarnessError("Invalid Ollama completion status", result())

        if tool_calls:
            output_type = "tool_call"
        elif response["done"] and response.get("done_reason") in (None, "stop"):
            output_type = "final"
        else:
            output_type = "assistant"
        messages.append(message)
        outputs.append({"type": output_type, "response": response})

        if total_tokens + token_buffer > max_tokens:
            raise TokenLimitExceeded("Cumulative token budget exceeded", result())
        if not response["done"] or response.get("done_reason") not in (None, "stop"):
            raise HarnessError("LLM response ended before completion", result())
        if not tool_calls:
            if not message["content"].strip():
                raise HarnessError("LLM returned an empty final response", result())
            return result()
        if calls >= max_calls:
            raise LoopLimitExceeded("Maximum LLM calls exceeded", result())

        for call in tool_calls:
            function = call.get("function") if isinstance(call, dict) else None
            if not isinstance(function, dict) or not isinstance(function.get("name"), str) or not function["name"]:
                raise HarnessError("Invalid tool call: missing function name", result())
            name = function["name"]
            arguments = function.get("arguments")
            tool_result: dict[str, Any]
            if name != "execute_command":
                tool_result = {"error": f"Unknown tool: {name}"}
                _LOGGER.error("%s", tool_result["error"])
            elif not isinstance(arguments, dict):
                tool_result = {"error": "Tool arguments must be an object"}
                _LOGGER.error("%s", tool_result["error"])
            else:
                try:
                    command_result = execute_command(arguments.get("command"), arguments.get("args"), document_root)
                    tool_result = {
                        "stdout": command_result.stdout,
                        "stderr": command_result.stderr,
                        "returncode": command_result.returncode,
                    }
                    if command_result.returncode:
                        tool_result["error"] = f"Command exited with status {command_result.returncode}"
                        _LOGGER.warning("%s", tool_result["error"])
                except (OSError, ValueError) as error:
                    tool_result = {"error": f"{type(error).__name__}: {error}"}
                    _LOGGER.error("%s", tool_result["error"])
            tool_message = {
                "role": "tool",
                "tool_name": name,
                "content": json.dumps(tool_result, ensure_ascii=False),
            }
            messages.append(tool_message)
            outputs.append({"type": "tool_result", "response": tool_message})

    raise LoopLimitExceeded("Maximum LLM calls exceeded", result())
