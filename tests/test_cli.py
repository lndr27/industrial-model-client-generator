"""Tests for the CLI module (main, display, resolve helpers).

Run with: python -m pytest tests/test_cli.py -v
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import click
import pytest
from click.testing import CliRunner

from src.cli.display import (
    print_data_model_table,
    print_error,
    print_header,
    print_info,
    print_step,
    print_success,
)
from src.cli.main import (
    _resolve_credentials,
    _resolve_data_model,
    main,
)
from src.core.config import (
    CogniteConfig,
    Credentials,
    DataModelId,
    TokenCredentials,
)

# ---------------------------------------------------------------------------
# _resolve_credentials
# ---------------------------------------------------------------------------


class TestResolveCredentials:
    def test_token_flag_takes_priority(self) -> None:
        result = _resolve_credentials(
            token="my-token",
            client_id=None,
            client_secret=None,
            token_url=None,
            scopes=None,
            config_credentials=Credentials(
                token=TokenCredentials(token="config-token"),
            ),
        )
        assert result.token is not None
        assert result.token.token == "my-token"
        assert result.client_credentials is None

    def test_client_credentials_flags(self) -> None:
        result = _resolve_credentials(
            token=None,
            client_id="cid",
            client_secret="csecret",
            token_url="https://login.example.com/token",
            scopes="scope1, scope2",
            config_credentials=None,
        )
        assert result.client_credentials is not None
        assert result.client_credentials.client_id == "cid"
        assert result.client_credentials.client_secret == "csecret"
        assert result.client_credentials.token_url == "https://login.example.com/token"
        assert result.client_credentials.scopes == ["scope1", "scope2"]
        assert result.token is None

    def test_client_credentials_flags_no_scopes(self) -> None:
        result = _resolve_credentials(
            token=None,
            client_id="cid",
            client_secret="csecret",
            token_url="https://login.example.com/token",
            scopes=None,
            config_credentials=None,
        )
        assert result.client_credentials is not None
        assert result.client_credentials.scopes == []

    def test_config_fallback(self) -> None:
        config_creds = Credentials(
            token=TokenCredentials(token="from-config"),
        )
        result = _resolve_credentials(
            token=None,
            client_id=None,
            client_secret=None,
            token_url=None,
            scopes=None,
            config_credentials=config_creds,
        )
        assert result.token is not None
        assert result.token.token == "from-config"

    @patch("src.cli.main.prompts")
    def test_interactive_token_fallback(self, mock_prompts: MagicMock) -> None:
        mock_prompts.prompt_auth_method.return_value = "token"
        mock_prompts.prompt_token.return_value = "interactive-token"

        result = _resolve_credentials(
            token=None,
            client_id=None,
            client_secret=None,
            token_url=None,
            scopes=None,
            config_credentials=None,
        )
        assert result.token is not None
        assert result.token.token == "interactive-token"
        mock_prompts.prompt_auth_method.assert_called_once()
        mock_prompts.prompt_token.assert_called_once()

    @patch("src.cli.main.prompts")
    def test_interactive_client_credentials_fallback(
        self, mock_prompts: MagicMock
    ) -> None:
        mock_prompts.prompt_auth_method.return_value = "client_credentials"
        mock_prompts.prompt_client_credentials.return_value = (
            "https://login.example.com/token",
            "cid",
            "csecret",
            "s1, s2",
        )

        result = _resolve_credentials(
            token=None,
            client_id=None,
            client_secret=None,
            token_url=None,
            scopes=None,
            config_credentials=None,
        )
        assert result.client_credentials is not None
        assert result.client_credentials.client_id == "cid"
        assert result.client_credentials.scopes == ["s1", "s2"]

    def test_token_flag_beats_client_creds_flags(self) -> None:
        """When both token and client creds flags are provided, token wins."""
        result = _resolve_credentials(
            token="my-token",
            client_id="cid",
            client_secret="csecret",
            token_url="https://example.com/token",
            scopes="scope",
            config_credentials=None,
        )
        assert result.token is not None
        assert result.token.token == "my-token"
        assert result.client_credentials is None

    def test_partial_client_creds_falls_to_config(self) -> None:
        """If only some client cred flags are set, fall through to config."""
        config_creds = Credentials(
            token=TokenCredentials(token="fallback"),
        )
        result = _resolve_credentials(
            token=None,
            client_id="cid",
            client_secret=None,  # missing
            token_url="https://example.com/token",
            scopes=None,
            config_credentials=config_creds,
        )
        assert result.token is not None
        assert result.token.token == "fallback"


# ---------------------------------------------------------------------------
# _resolve_data_model
# ---------------------------------------------------------------------------


class TestResolveDataModel:
    def _make_cognite_config(self) -> CogniteConfig:
        return CogniteConfig(
            project="test",
            client_name="test",
            base_url="https://test.cognitedata.com",
            credentials=Credentials(token=TokenCredentials(token="t")),
        )

    def test_flags_take_priority(self) -> None:
        config_dm = DataModelId(
            space="config-sp", external_id="ConfigModel", version="1",
        )
        result = _resolve_data_model(
            space="flag-sp",
            external_id="FlagModel",
            version="2",
            config_data_model=config_dm,
            cognite_config=self._make_cognite_config(),
        )
        assert result.space == "flag-sp"
        assert result.external_id == "FlagModel"
        assert result.version == "2"

    def test_config_fallback(self) -> None:
        config_dm = DataModelId(
            space="config-sp", external_id="ConfigModel", version="1",
        )
        result = _resolve_data_model(
            space=None,
            external_id=None,
            version=None,
            config_data_model=config_dm,
            cognite_config=self._make_cognite_config(),
        )
        assert result.space == "config-sp"
        assert result.external_id == "ConfigModel"

    @patch("src.cli.main._fetch_data_models")
    @patch("src.cli.main._build_cognite_client")
    @patch("src.cli.main.prompts")
    def test_interactive_fallback(
        self,
        mock_prompts: MagicMock,
        _mock_build_client: MagicMock,
        mock_fetch: MagicMock,
    ) -> None:
        mock_fetch.return_value = [
            ("sp1", "Model1", "1"),
            ("sp2", "Model2", "2"),
        ]
        mock_prompts.prompt_data_model.return_value = ("sp2", "Model2", "2")

        result = _resolve_data_model(
            space=None,
            external_id=None,
            version=None,
            config_data_model=None,
            cognite_config=self._make_cognite_config(),
        )
        assert result.space == "sp2"
        assert result.external_id == "Model2"
        assert result.version == "2"
        mock_prompts.prompt_data_model.assert_called_once()

    @patch("src.cli.main._fetch_data_models")
    @patch("src.cli.main._build_cognite_client")
    def test_interactive_no_models_aborts(
        self,
        _mock_build_client: MagicMock,
        mock_fetch: MagicMock,
    ) -> None:
        mock_fetch.return_value = []

        with pytest.raises(click.Abort):
            _resolve_data_model(
                space=None,
                external_id=None,
                version=None,
                config_data_model=None,
                cognite_config=self._make_cognite_config(),
            )

    def test_partial_flags_falls_to_config(self) -> None:
        """If only some data model flags are provided, fall through to config."""
        config_dm = DataModelId(
            space="config-sp", external_id="ConfigModel", version="1",
        )
        result = _resolve_data_model(
            space="flag-sp",
            external_id=None,  # missing
            version="2",
            config_data_model=config_dm,
            cognite_config=self._make_cognite_config(),
        )
        # Partial flags don't satisfy all 3, so config is used
        assert result.space == "config-sp"
        assert result.external_id == "ConfigModel"


# ---------------------------------------------------------------------------
# main() click command (integration-style via CliRunner)
# ---------------------------------------------------------------------------


class TestMainCommand:
    @patch("src.cli.main.TsGenerator")
    def test_fully_flag_driven(self, mock_generator_cls: MagicMock) -> None:
        """All flags provided — no prompts, no config file."""
        mock_generator = MagicMock()
        mock_generator_cls.return_value = mock_generator

        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--mode", "ts",
                "--token", "test-token",
                "--project", "my-proj",
                "--base-url", "https://test.cognitedata.com",
                "--cdf-client-name", "test-client",
                "--data-model-space", "sp",
                "--data-model-id", "MyModel",
                "--data-model-version", "1",
                "--output-path", "/tmp/opencode/cli-test-out",
            ],
        )
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"
        mock_generator_cls.assert_called_once()
        mock_generator.generate.assert_called_once()

        # Verify the config passed to the generator
        config = mock_generator_cls.call_args[0][0]
        assert config.cognite.project == "my-proj"
        assert config.cognite.credentials.token is not None
        assert config.cognite.credentials.token.token == "test-token"
        assert config.data_model.space == "sp"
        assert config.data_model.external_id == "MyModel"
        assert config.data_model.version == "1"
        assert config.output_path == "/tmp/opencode/cli-test-out"

    @patch("src.cli.main.TsGenerator")
    def test_client_credentials_flags(self, mock_generator_cls: MagicMock) -> None:
        mock_generator_cls.return_value = MagicMock()

        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--mode", "ts",
                "--client-id", "cid",
                "--client-secret", "csecret",
                "--token-url", "https://login.example.com/token",
                "--scopes", "s1,s2",
                "--project", "proj",
                "--base-url", "https://test.cognitedata.com",
                "--cdf-client-name", "test",
                "--data-model-space", "sp",
                "--data-model-id", "M",
                "--data-model-version", "1",
                "--output-path", "/tmp/opencode/out",
            ],
        )
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"
        config = mock_generator_cls.call_args[0][0]
        assert config.cognite.credentials.client_credentials is not None
        cc = config.cognite.credentials.client_credentials
        assert cc.client_id == "cid"
        assert cc.scopes == ["s1", "s2"]

    def test_py_mode_aborts(self) -> None:
        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--mode", "py",
                "--token", "t",
                "--project", "p",
                "--base-url", "https://test.cognitedata.com",
                "--cdf-client-name", "c",
                "--data-model-space", "sp",
                "--data-model-id", "M",
                "--data-model-version", "1",
                "--output-path", "/tmp/opencode/out",
            ],
        )
        assert result.exit_code != 0
        assert "Python generator is not yet available" in result.output

    def test_invalid_mode_rejected(self) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["--mode", "invalid"])
        assert result.exit_code != 0
        assert "Invalid value" in result.output

    def test_invalid_config_path(self) -> None:
        runner = CliRunner()
        result = runner.invoke(main, ["--config", "nonexistent.yaml", "--mode", "ts"])
        assert result.exit_code != 0

    @patch("src.cli.main.TsGenerator")
    def test_config_file_driven(self, mock_generator_cls: MagicMock, tmp_path: Path) -> None:
        """Config file provides everything, mode from flag."""
        mock_generator_cls.return_value = MagicMock()

        config_content = """\
cognite:
  project: cfg-proj
  client_name: cfg-client
  base_url: https://cfg.cognitedata.com
  credentials:
    token:
      token: cfg-token

data_model:
  space: cfg-space
  external_id: CfgModel
  version: "3"

output_path: cfg-output
"""
        config_file = tmp_path / "generator-config.yaml"
        config_file.write_text(config_content)

        runner = CliRunner()
        result = runner.invoke(
            main,
            ["--mode", "ts", "--config", str(config_file)],
        )
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"

        config = mock_generator_cls.call_args[0][0]
        assert config.cognite.project == "cfg-proj"
        assert config.data_model.external_id == "CfgModel"
        assert config.output_path == "cfg-output"

    @patch("src.cli.main.TsGenerator")
    def test_flags_override_config(self, mock_generator_cls: MagicMock, tmp_path: Path) -> None:
        """CLI flags override config file values."""
        mock_generator_cls.return_value = MagicMock()

        config_content = """\
cognite:
  project: cfg-proj
  client_name: cfg-client
  base_url: https://cfg.cognitedata.com
  credentials:
    token:
      token: cfg-token

data_model:
  space: cfg-space
  external_id: CfgModel
  version: "3"

output_path: cfg-output
"""
        config_file = tmp_path / "generator-config.yaml"
        config_file.write_text(config_content)

        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--mode", "ts",
                "--config", str(config_file),
                "--project", "flag-proj",
                "--token", "flag-token",
                "--output-path", "flag-output",
            ],
        )
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"

        config = mock_generator_cls.call_args[0][0]
        assert config.cognite.project == "flag-proj"
        assert config.cognite.credentials.token is not None
        assert config.cognite.credentials.token.token == "flag-token"
        assert config.output_path == "flag-output"
        # Data model still comes from config since no flags provided
        assert config.data_model.external_id == "CfgModel"

    @patch("src.cli.main.TsGenerator")
    def test_client_mode_flag(self, mock_generator_cls: MagicMock) -> None:
        mock_generator_cls.return_value = MagicMock()

        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--mode", "ts",
                "--token", "t",
                "--project", "p",
                "--base-url", "https://test.cognitedata.com",
                "--cdf-client-name", "c",
                "--data-model-space", "sp",
                "--data-model-id", "M",
                "--data-model-version", "1",
                "--output-path", "/tmp/opencode/out",
                "--client-mode", "sync",
                "--client-name", "MyClient",
            ],
        )
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"
        config = mock_generator_cls.call_args[0][0]
        assert config.client_mode == "sync"
        assert config.client_name == "MyClient"


# ---------------------------------------------------------------------------
# display helpers (smoke tests — just ensure they don't raise)
# ---------------------------------------------------------------------------


class TestDisplay:
    def test_print_header(self) -> None:
        print_header()

    def test_print_success(self) -> None:
        print_success("test message")

    def test_print_error(self) -> None:
        print_error("test error")

    def test_print_info(self) -> None:
        print_info("test info")

    def test_print_step(self) -> None:
        print_step(1, 3, "doing something")

    def test_print_data_model_table(self) -> None:
        print_data_model_table([
            ("space1", "Model1", "1"),
            ("space2", "Model2", "2"),
        ])

    def test_print_data_model_table_empty(self) -> None:
        print_data_model_table([])
