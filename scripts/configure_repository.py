"""Fill publication metadata for a real repository; does not publish anything."""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repository", help="GitHub owner/repository")
    parser.add_argument("--owner", required=True, help="Maintainer's real GitHub handle")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", args.repository):
        parser.error("Use owner/repository without a URL")
    owner = args.owner.lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        parser.error("Invalid GitHub maintainer handle")
    path = ROOT / "custom_components" / "print_cost" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest.update(
        documentation=f"https://github.com/{args.repository}",
        issue_tracker=f"https://github.com/{args.repository}/issues",
        codeowners=[f"@{owner}"],
    )
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Repository metadata updated locally. No repository was created or published.")


if __name__ == "__main__":
    main()
