"""Command-line entry point for MQTT document queries."""

import argparse
import itertools
import logging
import os
import sys
import threading
from pathlib import Path

from impl_01_os_tools.src.libs.definitions.config import create_config
from impl_01_os_tools.src.libs.harness.harness import HarnessError
from . import DOCUMENT_ROOT, SYSTEM_PROMPT, history_id_context, query_mqtt


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        print(f"mqtt_query: {message}", file=sys.stdout, flush=True)
        super().error(message)


class _LogFileHandler(logging.FileHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        print(f"mqtt_query: ログファイルへの書き込みに失敗しました: {sys.exc_info()[1]}", file=sys.stdout, flush=True)
        if record.levelno < logging.ERROR:
            print(self.format(record), file=sys.stdout, flush=True)


def _add_history_id(record: logging.LogRecord) -> bool:
    record.history_id = getattr(record, "history_id", None) or history_id_context.get() or "-"
    return True


def main() -> None:
    parser = _ArgumentParser(description="Ask a question about the MQTT documents.")
    parser.add_argument("--history-directory", required=True, help="Directory reserved for history")
    parser.add_argument("--log-directory", help="Directory for application logs")
    parser.add_argument("--ollama-host", help="Ollama URL (overrides OLLAMA_HOST)")
    parser.add_argument("--model")
    parser.add_argument("--timeout", type=float)
    think_options = parser.add_mutually_exclusive_group()
    think_options.add_argument("--think", choices=("true", "false"), help="Enable or disable model thinking")
    think_options.add_argument("--no-think", dest="think", action="store_const", const="false", help=argparse.SUPPRESS)
    parser.add_argument("--history-retention-days", type=int)
    parser.add_argument("--history-max-files", type=int)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--token-buffer", type=int)
    args = parser.parse_args()

    logger = logging.getLogger("impl_01_os_tools")
    handlers: list[logging.Handler] = []
    previous_level = logger.level
    previous_propagate = logger.propagate
    logging_started = False
    try:
        config = create_config(
            DOCUMENT_ROOT,
            args.history_directory,
            log_directory=args.log_directory,
            ollama_host=args.ollama_host if args.ollama_host is not None else os.environ.get("OLLAMA_HOST"),
            model=args.model,
            llm_timeout=args.timeout,
            llm_think=None if args.think is None else args.think == "true",
            system_prompt_template=SYSTEM_PROMPT,
            history_retention_days=args.history_retention_days,
            history_max_files=args.history_max_files,
            harness_max_calls=args.max_calls,
            harness_max_tokens=args.max_tokens,
            harness_token_buffer=args.token_buffer,
        )
        logger.setLevel(logging.INFO)
        logger.propagate = False
        console = logging.StreamHandler(sys.stdout)
        console.setLevel(logging.ERROR)
        console.addFilter(_add_history_id)
        console.setFormatter(logging.Formatter("%(levelname)s: %(message)s [history_id=%(history_id)s]"))
        logger.addHandler(console)
        handlers.append(console)
        try:
            log_directory = Path(config.log_directory)
            log_directory.mkdir(parents=True, exist_ok=True)
            file_handler = _LogFileHandler(log_directory / "mqtt_query.log", encoding="utf-8")
            file_handler.addFilter(_add_history_id)
            file_handler.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)s %(name)s: %(message)s [history_id=%(history_id)s]"
            ))
            logger.addHandler(file_handler)
            handlers.append(file_handler)
        except OSError as error:
            print(f"mqtt_query: ログファイルを開けません: {error}", file=sys.stdout, flush=True)
            console.setLevel(logging.INFO)
            console.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)s %(name)s: %(message)s [history_id=%(history_id)s]"
            ))
        logging_started = True
        logger.info("mqtt_query 開始")
        print(
            f"ホスト: {config.ollama_host}\n"
            f"モデル: {config.model}\n"
            f"think: {'モデル既定' if config.llm_think is None else str(config.llm_think).lower()}\n"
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
        message = f"mqtt_query: {error} (history_id: {error.result['metadata']['history_id']})"
        logger.error("%s", message, extra={"history_id": error.result["metadata"]["history_id"]})
        print(message, file=sys.stderr)
        raise SystemExit(1) from error
    except (OSError, ValueError, RuntimeError) as error:
        message = f"mqtt_query: {error}"
        if logging_started:
            logger.error("%s", message)
        else:
            print(message, file=sys.stdout, flush=True)
        print(message, file=sys.stderr)
        raise SystemExit(1) from error
    except Exception:
        if logging_started:
            logger.exception("mqtt_query: 予期しないエラー")
        else:
            print("mqtt_query: 予期しないエラー", file=sys.stdout, flush=True)
        raise
    finally:
        if logging_started:
            logger.info("mqtt_query 終了")
        for handler in handlers:
            logger.removeHandler(handler)
            try:
                handler.close()
            except OSError as error:
                print(f"mqtt_query: ログファイルを閉じられません: {error}", file=sys.stdout, flush=True)
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate


if __name__ == "__main__":
    main()
