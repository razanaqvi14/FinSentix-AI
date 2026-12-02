"""Push backend/ to a Hugging Face Space, which builds and runs its Dockerfile.

Run by .github/workflows/deploy-api.yml. Needs:
  HF_TOKEN       Hugging Face access token with write permission
  HF_SPACE       e.g. "your-name/finsentix-ai-api" (created if it doesn't exist)
  DATABASE_URL   Postgres connection string, stored as a Space secret
  API_KEY        shared secret the website sends, stored as a Space secret
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

BACKEND = Path(__file__).resolve().parents[2] / "backend"

# Hugging Face reads the Space's settings from this README front matter.
SPACE_README = """---
title: FinSentix AI API
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 8000
pinned: false
short_description: FastAPI + FinBERT backend for FinSentix AI
---

The API behind FinSentix AI. This Space is deployed automatically from the
`backend/` folder of the GitHub repository; don't edit files here directly.
"""

SPACE_SECRETS = ("DATABASE_URL", "API_KEY")

IGNORED = shutil.ignore_patterns(
    "tests", "__pycache__", "*.pyc", ".pytest_cache", "*.db", ".env", ".venv", "venv"
)


def require(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Missing {name}. Add it under Settings → Secrets and variables → Actions.")
    return value


def main():
    token = require("HF_TOKEN")
    space = require("HF_SPACE")
    secrets = {name: require(name) for name in SPACE_SECRETS}
    revision = os.environ.get("GITHUB_SHA", "local")[:7]

    api = HfApi(token=token)
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)

    # Secrets first, so the build that the upload triggers starts with them.
    for name, value in secrets.items():
        api.add_space_secret(space, name, value)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "space"
        shutil.copytree(BACKEND, stage, ignore=IGNORED)
        (stage / "README.md").write_text(SPACE_README, encoding="utf-8")
        api.upload_folder(
            repo_id=space,
            repo_type="space",
            folder_path=stage,
            commit_message=f"Deploy {revision} from GitHub",
            # Remove files that were deleted from backend/ since the last deploy.
            delete_patterns="*",
        )

    host = space.lower().replace("/", "-").replace("_", "-").replace(".", "-")
    print(f"Uploaded. Hugging Face is now building the Space: https://huggingface.co/spaces/{space}")
    print(f"API URL once it's running: https://{host}.hf.space")


if __name__ == "__main__":
    main()
