"""Integration test — connects to a real Cognite project and generates TypeScript.

Usage:
  python tests/test_generate_integration.py

Reads configuration from tests/generator-config.yaml.
Environment variables ($COGNITE_TOKEN, etc.) are substituted automatically.
A .env file in the project root is loaded if present.

Output is written to tests/output_integration/.
"""

import os
from pathlib import Path

from src.core.config import Config
from src.typescript.generator import TsGenerator

TESTS_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = TESTS_DIR / "generator-config.yaml"
OUTPUT_DIR = TESTS_DIR / "output_integration"


def main() -> None:
    print("--- Cognite Integration Test ---\n")

    config = Config.from_config(CONFIG_PATH)
    # Override output path to ensure it goes to the test output dir
    config.output_path = str(OUTPUT_DIR)

    dm = config.data_model
    print(f"Project: {config.cognite.project}")
    print(f"Base URL: {config.cognite.base_url}")
    print(f"Data model: {dm.space}/{dm.external_id} v{dm.version}")
    print(f"Output: {config.output_path}\n")

    generator = TsGenerator(config)
    generator.generate()

    print(f"\nGeneration complete! Output written to: {OUTPUT_DIR}/\n")

    for root, _dirs, files in sorted(os.walk(OUTPUT_DIR)):
        for fname in sorted(files):
            fpath = os.path.join(root, fname)
            rel = os.path.relpath(fpath, OUTPUT_DIR)
            content = Path(fpath).read_text()
            print(f"{'─' * 60}")
            print(f"  {rel}")
            print(f"{'─' * 60}")
            print(content)
            print()


if __name__ == "__main__":
    main()
