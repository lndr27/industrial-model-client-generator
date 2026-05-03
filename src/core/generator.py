"""Base generator with shared pipeline: config -> views -> render."""

import os
import shutil
from abc import ABC, abstractmethod
from importlib.metadata import version as pkg_version
from pathlib import Path

from cognite.client import CogniteClient
from cognite.client.data_classes.data_modeling import View
from jinja2 import Environment, FileSystemLoader

from .config import Config


class BaseGenerator(ABC):
    """Abstract base for code generators.

    Subclasses must implement:
        - templates_dir: path to Jinja2 templates
        - parse_views(): convert SDK Views to language-specific ViewDefinitions
        - render(): produce output files from parsed views
    Optionally override:
        - post_process(): run formatters, linters, etc.
    """

    def __init__(self, config: Config):
        self.config = config
        self.env = self._setup_jinja()

    @property
    @abstractmethod
    def templates_dir(self) -> str:
        """Absolute path to the Jinja2 templates directory."""
        ...

    def _setup_jinja(self) -> Environment:
        env = Environment(loader=FileSystemLoader(self.templates_dir))
        try:
            generator_version = pkg_version("industrial-model-generator")
        except Exception:
            generator_version = "0.0.0"
        env.globals["generator_version"] = generator_version
        return env

    def generate(self, views: list[View] | None = None) -> None:
        """Run the full generation pipeline."""
        if views is None:
            views = self.get_views()

        parsed = self.parse_views(views)

        output_path = self.config.output_path or "generated"
        self.prepare_output(output_path)
        self.render(parsed, output_path)
        self.post_process(output_path)

    def get_views(self) -> list[View]:
        """Fetch views from Cognite Data Fusion."""
        cognite = self.config.cognite
        creds = cognite.credentials

        credentials_config: dict = {}
        if creds.token:
            credentials_config["token"] = creds.token.token
        elif creds.client_credentials:
            cc = creds.client_credentials
            credentials_config["client_credentials"] = {
                "token_url": cc.token_url,
                "client_id": cc.client_id,
                "client_secret": cc.client_secret,
                "scopes": cc.scopes,
            }

        cognite_client = CogniteClient.load({
            "project": cognite.project,
            "client_name": cognite.client_name,
            "base_url": cognite.base_url,
            "credentials": credentials_config,
        })

        data_model_id = self.config.data_model.as_tuple()

        return (
            cognite_client.data_modeling.data_models.retrieve(
                ids=[data_model_id], inline_views=True
            )
            .latest_version()
            .views
        )

    def prepare_output(self, output_path: str) -> None:
        """Clean and recreate the output directory."""
        if os.path.exists(output_path):
            shutil.rmtree(output_path)
        os.makedirs(output_path, exist_ok=True)

    @abstractmethod
    def parse_views(self, views: list[View]) -> object:
        """Convert SDK Views to language-specific view definitions."""
        ...

    @abstractmethod
    def render(self, parsed: object, output_path: str) -> None:
        """Render templates to output files."""
        ...

    def post_process(self, output_path: str) -> None:  # noqa: B027
        """Optional post-processing (formatting, linting). Override in subclasses."""

    def render_file(
        self, template_name: str, output_file: str, context: dict
    ) -> None:
        """Render a single Jinja2 template to a file."""
        template = self.env.get_template(template_name)
        content = template.render(context)
        with open(output_file, "w") as f:
            f.write(content)
