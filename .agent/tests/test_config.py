import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from impl_01_os_tools.src.libs.definitions.config import create_config
from impl_01_os_tools.src.libs.definitions.config_template import config_template
from impl_01_os_tools.src.libs.llm.llm import chat, get_version


class ConfigTests(unittest.TestCase):
    def test_defaults_are_resolved_once_and_read_only(self):
        config = create_config(Path("/documents"), Path("/history"))
        self.assertEqual(config.document_root, "/documents")
        self.assertEqual(config.history_directory, "/history")
        self.assertEqual(config.log_directory, "tmp/impl_01_os_tools_work/logs")
        self.assertEqual(config.model, "qwen3:8b")
        self.assertEqual(config.ollama_host, "http://localhost:11434")
        self.assertEqual(config.llm_timeout, 120.0)
        self.assertIsNone(config.llm_think)
        self.assertEqual(config.history_retention_days, 7)
        self.assertEqual(config.history_max_files, 100)
        self.assertEqual(config.harness_max_calls, 10)
        self.assertEqual(config.harness_max_tokens, 20000)
        self.assertEqual(config.harness_token_buffer, 2000)
        self.assertIn("/documents", config.system_prompt_template)
        with self.assertRaises(AttributeError):
            setattr(config, "model", "changed")
        with patch.dict(config_template, {"model": "later"}):
            self.assertEqual(config.model, "qwen3:8b")

    def test_app_values_override_every_default(self):
        config = create_config(
            "/documents", "/history",
            log_directory=Path("/logs"),
            model="custom:model",
            ollama_host="http://example.test:11434",
            llm_timeout=30.5,
            llm_think=False,
            system_prompt_template="Read {document_root}",
            history_retention_days=0,
            history_max_files=0,
            harness_max_calls=3,
            harness_max_tokens=100,
            harness_token_buffer=5,
        )
        self.assertEqual(config.model, "custom:model")
        self.assertEqual(config.log_directory, "/logs")
        self.assertEqual(config.ollama_host, "http://example.test:11434")
        self.assertEqual(config.llm_timeout, 30.5)
        self.assertIs(config.llm_think, False)
        self.assertEqual(config.system_prompt_template, "Read /documents")
        self.assertEqual(config.history_retention_days, 0)
        self.assertEqual(config.history_max_files, 0)
        self.assertEqual(config.harness_max_calls, 3)
        self.assertEqual(config.harness_max_tokens, 100)
        self.assertEqual(config.harness_token_buffer, 5)
        self.assertEqual(config_template["model"], "qwen3:8b")

    def test_invalid_or_missing_required_configuration_is_rejected(self):
        invalid = (
            {"document_root": ""},
            {"history_directory": " "},
            {"log_directory": " "},
            {"model": ""},
            {"ollama_host": ""},
            {"llm_timeout": 0},
            {"llm_timeout": float("nan")},
            {"llm_think": "false"},
            {"history_retention_days": -1},
            {"history_max_files": -1},
            {"harness_max_calls": 0},
            {"harness_max_tokens": 0},
            {"harness_token_buffer": -1},
            {"harness_max_calls": True},
        )
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(ValueError):
                create_config(**{
                    "document_root": "/documents",
                    "history_directory": "/history",
                    "ollama_host": "http://chosen:11434",
                    **values,
                })

    def test_config_ignores_environment_values(self):
        with patch.dict(os.environ, {"OLLAMA_HOST": "http://environment:11434"}):
            self.assertEqual(
                create_config("/documents", "/history").ollama_host,
                "http://localhost:11434",
            )
            self.assertEqual(
                create_config("/documents", "/history", ollama_host=os.environ["OLLAMA_HOST"]).ollama_host,
                "http://environment:11434",
            )

    def test_think_override_preserves_false(self):
        with patch.dict(config_template, {"llm_think": True}):
            self.assertIs(create_config("/documents", "/history").llm_think, True)
            self.assertIs(create_config("/documents", "/history", llm_think=False).llm_think, False)

    def test_application_template_host_is_resolved_and_passed_explicitly(self):
        with patch.dict(config_template, {"ollama_host": "http://app-config:11434"}):
            config = create_config("/documents", "/history")
        with patch("impl_01_os_tools.src.libs.llm.llm.urlopen", return_value=io.BytesIO(b'{"version":"1"}')) as urlopen:
            get_version(config.ollama_host)
        self.assertEqual(urlopen.call_args.args[0].full_url, "http://app-config:11434/api/version")

    def test_llm_does_not_read_environment_host(self):
        with patch.dict(os.environ, {"OLLAMA_HOST": "http://environment:11434"}):
            with patch("impl_01_os_tools.src.libs.llm.llm.urlopen", return_value=io.BytesIO(b'{"version":"1"}')) as urlopen:
                with self.assertRaises(TypeError):
                    get_version()
                urlopen.assert_not_called()
            with patch("impl_01_os_tools.src.libs.llm.llm.urlopen", return_value=io.BytesIO(b'{"version":"1"}')) as urlopen:
                get_version("http://chosen:11434")
                self.assertEqual(urlopen.call_args.args[0].full_url, "http://chosen:11434/api/version")

    def test_resolved_values_can_be_passed_to_llm(self):
        config = create_config(
            "/documents", "/history", model="custom:model",
            ollama_host="http://chosen:11434", llm_timeout=15,
        )
        with patch(
            "impl_01_os_tools.src.libs.llm.llm.urlopen",
            return_value=io.BytesIO(b'{"done":true,"prompt_eval_count":1,"eval_count":1}'),
        ) as urlopen:
            chat(
                config.model, [{"role": "user", "content": "hello"}],
                host=config.ollama_host, timeout=config.llm_timeout,
            )
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "http://chosen:11434/api/chat")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 15)
        self.assertEqual(json.loads(request.data)["model"], "custom:model")


if __name__ == "__main__":
    unittest.main()
