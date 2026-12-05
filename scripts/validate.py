"""Offline publication checks; official server-side validation is separate."""

import argparse
import ast
import json
import re
import struct
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "print_cost"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(release=False):
    python_files = list(ROOT.rglob("*.py"))
    for path in python_files:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for path in ROOT.rglob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))
    for pattern in ("*.yaml", "*.yml"):
        for path in ROOT.rglob(pattern):
            yaml.safe_load(path.read_text(encoding="utf-8"))
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    required = {
        "domain",
        "name",
        "version",
        "documentation",
        "issue_tracker",
        "codeowners",
        "config_flow",
    }
    require(required <= manifest.keys(), "Missing manifest keys")
    require(manifest["domain"] == COMPONENT.name, "Domain/folder mismatch")
    require(manifest["config_flow"] is True, "UI configuration is required")
    require(re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]), "Use a three-part release version")
    folders = [
        p for p in (ROOT / "custom_components").iterdir() if p.is_dir() and p.name != "__pycache__"
    ]
    require(folders == [COMPONENT], "Only one integration may be shipped")
    english = json.loads((COMPONENT / "translations" / "en.json").read_text(encoding="utf-8"))
    fields = english["config"]["step"]["user"]["data"]
    require(
        {"currency", "price_entity", "energy_entity", "exchange_rate"} <= fields.keys(),
        "Missing setup labels",
    )
    require(
        not (COMPONENT / "strings.json").exists(),
        "Custom translations belong in translations/en.json",
    )
    require(
        not (COMPONENT / "translations" / "da.json").exists(), "This project ships an English UI"
    )
    services = yaml.safe_load((COMPONENT / "services.yaml").read_text(encoding="utf-8"))
    require(set(services) == set(english["services"]), "Action translations do not match actions")
    for name in ("icon.png", "icon@2x.png", "dark_icon.png", "dark_icon@2x.png"):
        raw = (COMPONENT / "brand" / name).read_bytes()
        require(raw[:8] == b"\x89PNG\r\n\x1a\n", f"Invalid PNG: {name}")
        size = 512 if "@2x" in name else 256
        require(struct.unpack(">II", raw[16:24]) == (size, size), f"Invalid icon size: {name}")
    for filename in ("README.md", "LICENSE", "hacs.json", "CHANGELOG.md", "docs/PUBLISHING.md"):
        require((ROOT / filename).is_file(), f"Missing {filename}")
    if release:
        require("REPLACE_ME" not in json.dumps(manifest), "Configure repository metadata first")
        require(manifest["codeowners"], "A maintainer is required")
        require(
            manifest["documentation"].startswith("https://github.com/"), "Invalid repository URL"
        )
        require(
            manifest["issue_tracker"] == manifest["documentation"] + "/issues", "Issue URL mismatch"
        )
    print(
        f"Parsed {len(python_files)} Python files, all JSON/YAML, translations, icons and package metadata."
    )
    print("Offline publication checks passed. GitHub Marketplace/HACS checks are separate.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", action="store_true")
    validate(parser.parse_args().release)
