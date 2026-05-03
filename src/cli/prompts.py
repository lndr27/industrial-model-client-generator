"""Interactive prompts using InquirerPy."""

import getpass

from InquirerPy import inquirer
from InquirerPy.base.control import Choice


def prompt_mode() -> str:
    """Prompt user to select output mode."""
    return inquirer.select(
        message="Select output mode:",
        choices=[
            Choice(value="ts", name="TypeScript"),
            Choice(value="py", name="Python"),
        ],
    ).execute()


def prompt_auth_method() -> str:
    """Prompt user to select authentication method."""
    return inquirer.select(
        message="Select authentication method:",
        choices=[
            Choice(value="token", name="Bearer token"),
            Choice(value="client_credentials", name="Client credentials (OAuth)"),
        ],
    ).execute()


def prompt_token() -> str:
    """Prompt for bearer token (no echo, Linux-style)."""
    while True:
        token = getpass.getpass("? Enter bearer token: ")
        if token:
            return token
        print("  Token cannot be empty.")


def prompt_client_credentials() -> tuple[str, str, str, str]:
    """Prompt for OAuth client credentials.

    Returns (token_url, client_id, client_secret, scopes).
    """
    token_url = inquirer.text(
        message="Token URL:",
        validate=lambda val: len(val) > 0,
        invalid_message="Token URL cannot be empty.",
    ).execute()
    client_id = inquirer.text(
        message="Client ID:",
        validate=lambda val: len(val) > 0,
        invalid_message="Client ID cannot be empty.",
    ).execute()
    while True:
        client_secret = getpass.getpass("? Client secret: ")
        if client_secret:
            break
        print("  Client secret cannot be empty.")
    scopes = inquirer.text(
        message="Scopes (comma-separated):",
        default="https://api.cognitedata.com/.default",
    ).execute()
    return token_url, client_id, client_secret, scopes


def prompt_project() -> str:
    """Prompt for CDF project name."""
    return inquirer.text(
        message="CDF project name:",
        validate=lambda val: len(val) > 0,
        invalid_message="Project name cannot be empty.",
    ).execute()


def prompt_base_url() -> str:
    """Prompt for CDF base URL."""
    return inquirer.text(
        message="CDF base URL:",
        default="https://az-eastus-1.cognitedata.com",
        validate=lambda val: val.startswith("http"),
        invalid_message="Must be a valid URL starting with http.",
    ).execute()


def prompt_client_name() -> str:
    """Prompt for CDF client name."""
    return inquirer.text(
        message="CDF client name (identifier for your app):",
        default="industrial-model-generator",
    ).execute()


def prompt_data_model(
    data_models: list[tuple[str, str, str]],
) -> tuple[str, str, str]:
    """Fuzzy-select a data model from a list of (space, external_id, version) tuples."""
    choices = [
        Choice(
            value=dm,
            name=f"{dm[0]} / {dm[1]}  v{dm[2]}",
        )
        for dm in data_models
    ]

    selected: tuple[str, str, str] = inquirer.fuzzy(
        message="Select a data model:",
        choices=choices,
        max_height="70%",
    ).execute()

    return selected


def prompt_output_path(default: str = "generated") -> str:
    """Prompt for output directory path."""
    return inquirer.text(
        message="Output path:",
        default=default,
    ).execute()
