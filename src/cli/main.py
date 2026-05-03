"""CLI entry point using click with interactive fallbacks."""

from pathlib import Path

import click
from cognite.client import CogniteClient
from rich.console import Console

from ..core.config import (
    ClientCredentials,
    CogniteConfig,
    Config,
    Credentials,
    DataModelId,
    TokenCredentials,
)
from ..typescript.generator import TsGenerator
from . import display, prompts

console = Console()


def _build_cognite_client(cognite_config: CogniteConfig) -> CogniteClient:
    """Build a CogniteClient from a CogniteConfig."""
    creds = cognite_config.credentials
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

    return CogniteClient.load({
        "project": cognite_config.project,
        "client_name": cognite_config.client_name,
        "base_url": cognite_config.base_url,
        "credentials": credentials_config,
    })


def _fetch_data_models(client: CogniteClient) -> list[tuple[str, str, str]]:
    """Fetch all data models and return as (space, external_id, version) tuples."""
    result = client.data_modeling.data_models.list(limit=-1)
    models: list[tuple[str, str, str]] = []
    for dm in result:
        models.append((dm.space, dm.external_id, str(dm.version)))
    return sorted(models, key=lambda m: (m[0], m[1], m[2]))


def _resolve_credentials(
    token: str | None,
    client_id: str | None,
    client_secret: str | None,
    token_url: str | None,
    scopes: str | None,
    config_credentials: Credentials | None,
) -> Credentials:
    """Resolve credentials from flags, config, or interactive prompt."""
    # CLI flags take priority
    if token:
        return Credentials(token=TokenCredentials(token=token))
    if client_id and client_secret and token_url:
        scope_list = [s.strip() for s in scopes.split(",")] if scopes else []
        return Credentials(
            client_credentials=ClientCredentials(
                token_url=token_url,
                client_id=client_id,
                client_secret=client_secret,
                scopes=scope_list,
            )
        )

    # Config file
    if config_credentials:
        return config_credentials

    # Interactive
    auth_method = prompts.prompt_auth_method()
    if auth_method == "token":
        return Credentials(token=TokenCredentials(token=prompts.prompt_token()))
    else:
        url, cid, csecret, scope_str = prompts.prompt_client_credentials()
        return Credentials(
            client_credentials=ClientCredentials(
                token_url=url,
                client_id=cid,
                client_secret=csecret,
                scopes=[s.strip() for s in scope_str.split(",")],
            )
        )


def _resolve_data_model(
    space: str | None,
    external_id: str | None,
    version: str | None,
    config_data_model: DataModelId | None,
    cognite_config: CogniteConfig,
) -> DataModelId:
    """Resolve data model from flags, config, or interactive selection."""
    if space and external_id and version:
        return DataModelId(space=space, external_id=external_id, version=version)

    if config_data_model:
        return config_data_model

    # Interactive: browse and select
    display.print_info("Fetching available data models...")
    client = _build_cognite_client(cognite_config)
    data_models = _fetch_data_models(client)

    if not data_models:
        display.print_error("No data models found in the project.")
        raise click.Abort()

    display.print_data_model_table(data_models)
    selected = prompts.prompt_data_model(data_models)
    return DataModelId(space=selected[0], external_id=selected[1], version=selected[2])


@click.command()
@click.option("--mode", type=click.Choice(["ts", "py"]), help="Output mode: TypeScript or Python.")
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Path to generator-config.yaml.",
)
@click.option("--project", default=None, help="CDF project name.")
@click.option("--base-url", default=None, help="CDF base URL.")
@click.option("--cdf-client-name", default=None, help="CDF client name identifier.")
@click.option("--token", default=None, help="Bearer token for authentication.")
@click.option("--client-id", default=None, help="OAuth client ID.")
@click.option("--client-secret", default=None, help="OAuth client secret.")
@click.option("--token-url", default=None, help="OAuth token URL.")
@click.option("--scopes", default=None, help="OAuth scopes (comma-separated).")
@click.option("--data-model-space", default=None, help="Data model space.")
@click.option("--data-model-id", default=None, help="Data model external ID.")
@click.option("--data-model-version", default=None, help="Data model version.")
@click.option("--output-path", default=None, help="Output directory path.")
@click.option("--client-name", default=None, help="Name for the generated client class.")
@click.option(
    "--client-mode",
    type=click.Choice(["both", "sync", "async"]),
    default=None,
    help="Client mode for Python generator.",
)
def main(
    mode: str | None,
    config_path: Path | None,
    project: str | None,
    base_url: str | None,
    cdf_client_name: str | None,
    token: str | None,
    client_id: str | None,
    client_secret: str | None,
    token_url: str | None,
    scopes: str | None,
    data_model_space: str | None,
    data_model_id: str | None,
    data_model_version: str | None,
    output_path: str | None,
    client_name: str | None,
    client_mode: str | None,
) -> None:
    """Generate typed client code from a Cognite Data Fusion data model."""
    display.print_header()

    # --- Load config file if provided ---
    file_config: Config | None = None
    if config_path:
        try:
            file_config = Config.from_config(config_path)
            display.print_success(f"Loaded config from {config_path}")
        except Exception as e:
            display.print_error(f"Failed to load config: {e}")
            raise click.Abort() from e

    # --- Resolve mode ---
    resolved_mode = mode or (
        prompts.prompt_mode()
    )

    # --- Resolve credentials ---
    credentials = _resolve_credentials(
        token=token,
        client_id=client_id,
        client_secret=client_secret,
        token_url=token_url,
        scopes=scopes,
        config_credentials=file_config.cognite.credentials if file_config else None,
    )

    # --- Resolve CDF connection details ---
    resolved_project = project or (
        file_config.cognite.project if file_config else None
    ) or prompts.prompt_project()

    resolved_base_url = base_url or (
        file_config.cognite.base_url if file_config else None
    ) or prompts.prompt_base_url()

    resolved_cdf_client_name = cdf_client_name or (
        file_config.cognite.client_name if file_config else None
    ) or prompts.prompt_client_name()

    cognite_config = CogniteConfig(
        project=resolved_project,
        base_url=resolved_base_url,
        client_name=resolved_cdf_client_name,
        credentials=credentials,
    )

    # --- Resolve data model ---
    data_model = _resolve_data_model(
        space=data_model_space,
        external_id=data_model_id,
        version=data_model_version,
        config_data_model=file_config.data_model if file_config else None,
        cognite_config=cognite_config,
    )
    dm_label = f"{data_model.space} / {data_model.external_id} v{data_model.version}"
    display.print_success(f"Data model: {dm_label}")

    # --- Resolve output path ---
    resolved_output_path = output_path or (
        file_config.output_path if file_config else None
    ) or prompts.prompt_output_path()

    # --- Resolve generator options ---
    resolved_client_name = client_name or (
        file_config.client_name if file_config else None
    )
    resolved_client_mode = client_mode or (
        file_config.client_mode if file_config else "both"
    )

    # --- Build final config ---
    config = Config(
        cognite=cognite_config,
        data_model=data_model,
        output_path=resolved_output_path,
        client_name=resolved_client_name,
        client_mode=resolved_client_mode,  # type: ignore[arg-type]
        instance_space_configs=file_config.instance_space_configs if file_config else [],
    )

    # --- Run generator ---
    display.print_step(1, 2, "Fetching views from CDF...")

    if resolved_mode == "ts":
        generator = TsGenerator(config)
    else:
        display.print_error("Python generator is not yet available.")
        raise click.Abort()

    generator.generate()
    display.print_step(2, 2, "Code generation complete!")
    display.print_success(f"Output written to: {resolved_output_path}")
