"""Rich output helpers for CLI display."""

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()
error_console = Console(stderr=True)


def print_header() -> None:
    """Print the CLI header banner."""
    console.print(
        Panel.fit(
            "[bold]Industrial Model Generator[/bold]\n"
            "Generate typed client code from Cognite Data Fusion data models",
            border_style="blue",
        )
    )


def print_success(message: str) -> None:
    """Print a success message."""
    console.print(f"[bold green]✓[/bold green] {message}")


def print_error(message: str) -> None:
    """Print an error message to stderr."""
    error_console.print(f"[bold red]✗[/bold red] {message}")


def print_info(message: str) -> None:
    """Print an informational message."""
    console.print(f"[dim]→[/dim] {message}")


def print_step(step: int, total: int, message: str) -> None:
    """Print a numbered step."""
    console.print(f"[bold cyan][{step}/{total}][/bold cyan] {message}")


def print_data_model_table(
    data_models: list[tuple[str, str, str]],
) -> None:
    """Print a table of data models (space, external_id, version)."""
    table = Table(title="Available Data Models", border_style="blue")
    table.add_column("#", style="dim", width=4)
    table.add_column("Space", style="cyan")
    table.add_column("External ID", style="green")
    table.add_column("Version", style="yellow")

    for i, (space, ext_id, version) in enumerate(data_models, 1):
        table.add_row(str(i), space, ext_id, version)

    console.print(table)
