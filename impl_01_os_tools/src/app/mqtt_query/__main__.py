"""Command-line entry point for MQTT document queries."""

import argparse
import itertools
import os
import sys
import threading

from impl_01_os_tools.src.libs.definitions.config import create_config
from impl_01_os_tools.src.libs.harness.harness import HarnessError
from . import DOCUMENT_ROOT, SYSTEM_PROMPT, query_mqtt


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask a question about the MQTT documents.")
    parser.add_argument("--history-directory", required=True, help="Directory reserved for history")
    parser.add_argument("--ollama-host", help="Ollama URL (overrides OLLAMA_HOST)")
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--history-retention-days", type=int)
    parser.add_argument("--history-max-files", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--token-buffer", type=int)
    args = parser.parse_args()

    try:
        config = create_config(
            DOCUMENT_ROOT,
            args.history_directory,
            ollama_host=args.ollama_host if args.ollama_host is not None else os.environ.get("OLLAMA_HOST"),
            model=args.model,
            llm_timeout=args.timeout,
            system_prompt_template=SYSTEM_PROMPT,
            history_retention_days=args.history_retention_days,
            history_max_files=args.history_max_files,
            harness_max_calls=args.max_calls,
            harness_max_tokens=args.max_tokens,
            harness_token_buffer=args.token_buffer,
        )
        print(
            f"ホスト: {config.ollama_host}\n"
            f"モデル: {config.model}\n"
            "プロンプトを入力してください。Ctrl+Dで入力終了です。",
            file=sys.stderr,
            flush=True,
        )
        prompt = sys.stdin.read()
        if not prompt.strip():
            raise ValueError("prompt must not be empty")
        print("プロンプトを受け付けました。回答までしばらくお待ちください。", file=sys.stderr, flush=True)

        stop_spinner = threading.Event()
        spinner = None
        if sys.stderr.isatty():
            def show_spinner() -> None:
                for frame in itertools.cycle("|/-\\"):
                    sys.stderr.write(f"\r{frame}")
                    sys.stderr.flush()
                    if stop_spinner.wait(0.1):
                        break

            spinner = threading.Thread(target=show_spinner)
            spinner.start()
        try:
            history_id, answer = query_mqtt(prompt, config)
        finally:
            if spinner is not None:
                stop_spinner.set()
                spinner.join()
                sys.stderr.write("\r \r")
                sys.stderr.flush()
        print(f"history_id: {history_id}", file=sys.stderr)
        print(answer)
    except HarnessError as error:
        print(f"mqtt_query: {error} (history_id: {error.result['metadata']['history_id']})", file=sys.stderr)
        raise SystemExit(1) from error
    except (OSError, ValueError, RuntimeError) as error:
        print(f"mqtt_query: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
