"""Default values for application configuration."""

from typing import TypedDict


class ConfigTemplate(TypedDict):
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


config_template: ConfigTemplate = {
    "document_root": "",
    "history_directory": "",
    "log_directory": "tmp/impl_01_os_tools_work/logs",
    "model": "qwen3:8b",
    "ollama_host": "http://localhost:11434",
    "llm_timeout": 120.0,
    "llm_think": None,
    "system_prompt_template": "{document_root} を検索、解析等するためのシステムです、それ以外の質問には応答しないでください。",
    "history_retention_days": 7,
    "history_max_files": 100,
    "harness_max_calls": 10,
    "harness_max_tokens": 20000,
    "harness_token_buffer": 2000,
}
