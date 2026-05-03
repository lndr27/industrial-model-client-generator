"""Python generator: produces Pydantic models, request classes, and client files."""

import os
import subprocess
from dataclasses import dataclass

from cognite.client.data_classes.data_modeling import View

from ..core.generator import BaseGenerator
from ..core.helpers import to_snake
from .models import PyViewDefinition


@dataclass
class PyParsedViews:
    """Holds parsed view definitions for Python rendering."""

    view_definitions: list[PyViewDefinition]


class PyGenerator(BaseGenerator):
    @property
    def templates_dir(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

    def parse_views(self, views: list[View]) -> PyParsedViews:
        instance_space_configs_as_dict = {
            isc.view_or_space_external_id: isc
            for isc in self.config.instance_space_configs
        }

        view_definitions: list[PyViewDefinition] = []
        for view in sorted(views, key=lambda v: v.external_id):
            instance_space_config = instance_space_configs_as_dict.get(
                view.external_id
            ) or instance_space_configs_as_dict.get(view.space)

            view_definitions.append(
                PyViewDefinition.from_view(
                    view, instance_space_config=instance_space_config
                )
            )

        return PyParsedViews(view_definitions=view_definitions)

    def prepare_output(self, output_path: str) -> None:
        """Override to handle Python package structure."""
        super().prepare_output(output_path)
        os.makedirs(os.path.join(output_path, "models"), exist_ok=True)
        with open(os.path.join(output_path, "models", "__init__.py"), "w") as f:
            f.write("")
        os.makedirs(os.path.join(output_path, "requests"), exist_ok=True)
        with open(os.path.join(output_path, "requests", "__init__.py"), "w") as f:
            f.write("")

    def render(self, parsed: PyParsedViews, output_path: str) -> None:
        client_name = self.config.client_name or "GeneratedClient"
        client_mode = self.config.client_mode

        paths: dict[str, str] = {
            "__init__.j2": f"{output_path}/__init__.py",
            "clients_facade.j2": f"{output_path}/clients_facade.py",
            "requests_aggregation.j2": f"{output_path}/requests/aggregation.py",
            "requests_base.j2": f"{output_path}/requests/base.py",
            "requests_query.j2": f"{output_path}/requests/query.py",
            "requests_search.j2": f"{output_path}/requests/search.py",
            "models_aggregation.j2": f"{output_path}/models/aggregation.py",
            "models_entity.j2": f"{output_path}/models/entity.py",
            "models_entity_complete.j2": f"{output_path}/models/entity_complete.py",
            "models_search.j2": f"{output_path}/models/search.py",
        }

        if client_mode in ["both", "sync"]:
            paths["clients_sync.j2"] = f"{output_path}/clients_sync.py"
        if client_mode in ["both", "async"]:
            paths["clients_async.j2"] = f"{output_path}/clients_async.py"

        context = {
            "view_definitions": parsed.view_definitions,
            "client_name": client_name,
            "client_mode": client_mode,
        }

        for template_name, path in paths.items():
            self.render_file(template_name, path, context)

    def post_process(self, output_path: str) -> None:
        """Run ruff and mypy on generated output."""
        subprocess.run(["ruff", "format", output_path], check=False)
        subprocess.run(["ruff", "check", "--fix", output_path], check=False)
        subprocess.run(["mypy", output_path], check=False)
