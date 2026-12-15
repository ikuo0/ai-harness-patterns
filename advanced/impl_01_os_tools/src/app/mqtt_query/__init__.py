"""Query the MQTT documents and save each harness result as history."""

import contextvars
import json
import logging
import time
import uuid
from pathlib import Path

from impl_01_os_tools.src.libs.definitions.config import Config
from impl_01_os_tools.src.libs.harness.harness import HarnessError, run_harness
from impl_01_os_tools.src.libs.tools.history import generate_history_id, read_history_file, save_history


DOCUMENT_ROOT = Path(__file__).resolve().parents[4] / "resources/extracted/ibm/mqtt_v3.1ja"
_LOGGER = logging.getLogger(__name__)
history_id_context: contextvars.ContextVar[str | None] = contextvars.ContextVar("history_id", default=None)
SYSTEM_PROMPT = (
    "{document_root} にある MQTT 資料を調べて質問に答えてください。"
    "execute_command で資料を検索・確認し、回答には根拠となるファイル名を示してください。"
    "資料から確認できない場合はその旨を伝えてください。"
    "コマンドはシェルを介さず実行されるため、引数を分けて指定してください。"
    "検索初期段階は大文字小文字を区別しない検索とする"
    "解析時には大文字小文字を区別して正確に資料を確認する"
)


def query_mqtt(prompt: str, config: Config) -> tuple[str, str]:
    """Save the conversation, then return its history ID and saved final answer."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must not be empty")
    if not Path(config.document_root).is_dir():
        raise ValueError(f"document_root is not a directory: {config.document_root}")

    created_at_ms = time.time_ns() // 1_000_000
    category = "mqtt_query"
    history_id = f"{category}_{created_at_ms}_{uuid.uuid4()}"
    context_token = history_id_context.set(history_id)
    try:
        _LOGGER.info("問い合わせ開始")
        generate_history_id(config.history_directory, category, history_id, created_at_ms)

        try:
            result = run_harness(
                prompt,
                config.system_prompt_template,
                config.document_root,
                host=config.ollama_host,
                model=config.model,
                max_calls=config.harness_max_calls,
                max_tokens=config.harness_max_tokens,
                token_buffer=config.harness_token_buffer,
                timeout=config.llm_timeout,
                think=config.llm_think,
            )
        except HarnessError as error:
            error.result["metadata"]["history_id"] = history_id
            error.result["error"] = {"type": type(error).__name__, "message": str(error)}
            try:
                save_history(
                    config.history_directory, history_id, "result.json",
                    json.dumps(error.result, ensure_ascii=False, indent=2),
                    retention_days=config.history_retention_days,
                    max_files=config.history_max_files,
                )
            except OSError as save_error:
                raise OSError(f"Could not save history {history_id}: {save_error}") from save_error
            raise

        result["metadata"]["history_id"] = history_id
        try:
            save_history(
                config.history_directory, history_id, "result.json",
                json.dumps(result, ensure_ascii=False, indent=2),
                retention_days=config.history_retention_days,
                max_files=config.history_max_files,
            )
        except OSError as error:
            raise OSError(f"Could not save history {history_id}: {error}") from error
        saved = json.loads(read_history_file(config.history_directory, history_id, "result.json"))
        answer = saved["outputs"][-1]["response"]["message"]["content"]
        _LOGGER.info("問い合わせ完了")
        return history_id, answer
    except Exception as error:
        _LOGGER.warning("問い合わせ失敗: %s", error)
        raise
    finally:
        history_id_context.reset(context_token)
