"""CLI entry point for the TypeScript generator."""

import argparse
from pathlib import Path

from .generator import generate


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate TypeScript types and client from a Cognite Data Fusion data model."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to generator-config.yaml (defaults to ./generator-config.yaml)",
    )
    args = parser.parse_args()
    generate(config_path=args.config)


if __name__ == "__main__":
    main()
