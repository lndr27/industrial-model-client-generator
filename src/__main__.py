"""CLI entry point for the code generator."""

import argparse
from pathlib import Path

from .core.config import Config
from .typescript.generator import TsGenerator


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate typed client code from a Cognite Data Fusion data model."
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["ts", "py"],
        required=True,
        help="Output mode: 'ts' for TypeScript, 'py' for Python.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to generator-config.yaml (defaults to ./generator-config.yaml)",
    )
    args = parser.parse_args()

    config = Config.from_config(config_path=args.config)

    generator = TsGenerator(config)
    generator.generate()


if __name__ == "__main__":
    main()
