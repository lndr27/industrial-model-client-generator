"""Integration test — connects to a real Cognite project and generates TypeScript.

Usage:
  python tests/test_generate_integration.py

You will be prompted for connection details interactively.
Output is written to tests/output_integration/.
"""

import os
import shutil
from pathlib import Path

from src.config import CogniteConfig, Config, Credentials, DataModelId, TokenCredentials
from src.generator import generate

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_integration")


def main() -> None:
    print("─── Cognite Integration Test ───\n")

    # Gather inputs
    base_url = input("Base URL (e.g. https://mycluster.cognitedata.com): ").strip()
    project = input("Project: ").strip()
    token = input("Bearer token: ").strip()
    space = input("Data model space: ").strip()
    external_id = input("Data model external ID: ").strip()
    version = input("Data model version: ").strip()

    # Build config
    config = Config(
        output_path=OUTPUT_DIR,
        cognite=CogniteConfig(
            project=project,
            client_name="industrial-model-ts-integration-test",
            base_url=base_url,
            credentials=Credentials(token=TokenCredentials(token=token)),
        ),
        data_model=DataModelId(
            space=space,
            external_id=external_id,
            version=version,
        ),
    )

    # Write temporary config file
    config_path = Path(OUTPUT_DIR) / "_config.yaml"
    if os.path.exists(OUTPUT_DIR):
        shutil.rmtree(OUTPUT_DIR)
    os.makedirs(OUTPUT_DIR)

    # Run generator directly (bypass config file loading)
    from unittest.mock import patch

    with patch("src.generator.Config.from_config", return_value=config):
        generate()

    # Show results
    print(f"\n✅ Generation complete! Output written to: {OUTPUT_DIR}/\n")

    for root, dirs, files in sorted(os.walk(OUTPUT_DIR)):
        for fname in sorted(files):
            if fname.startswith("_"):
                continue
            fpath = os.path.join(root, fname)
            rel = os.path.relpath(fpath, OUTPUT_DIR)
            content = Path(fpath).read_text()
            print(f"{'─' * 60}")
            print(f"📄 {rel}")
            print(f"{'─' * 60}")
            print(content)
            print()


if __name__ == "__main__":
    main()
