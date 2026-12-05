"""Build manual-install and full-source ZIPs without external dependencies."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "print_cost"


def files_under(root):
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and not any(
            part in {"__pycache__", ".git", ".venv", ".pytest_cache", ".ruff_cache", "dist"}
            for part in path.relative_to(root).parts
        )
        and path.suffix not in {".pyc", ".pyo", ".zip"}
    )


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    version = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))["version"]
    install = destination / f"print-cost-{version}.zip"
    source = destination / f"print-cost-source-{version}.zip"
    marketplace = destination / f"print-cost-helper-marketplace-{version}.zip"
    with ZipFile(install, "w", ZIP_DEFLATED) as archive:
        for path in files_under(COMPONENT) + [ROOT / "README.md", ROOT / "LICENSE"]:
            archive.write(path, path.relative_to(ROOT).as_posix())
    with ZipFile(source, "w", ZIP_DEFLATED) as archive:
        for path in files_under(ROOT):
            archive.write(path, (Path("ha-print-cost") / path.relative_to(ROOT)).as_posix())
    with ZipFile(marketplace, "w", ZIP_DEFLATED) as archive:
        for path in files_under(ROOT):
            archive.write(path, path.relative_to(ROOT).as_posix())
    artifacts = (install, source, marketplace)
    for path in artifacts:
        with ZipFile(path) as archive:
            assert archive.testzip() is None
            print(
                f"{path.name}: {len(archive.namelist())} files, {path.stat().st_size} bytes; archive verified"
            )
    checksums = "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in artifacts
    )
    (destination / f"print-cost-{version}-SHA256SUMS.txt").write_text(checksums, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT.parent)
    build(parser.parse_args().output.resolve())
