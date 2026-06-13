#!/usr/bin/env python3
"""Install a built pet into Codex and the local OpenPets pet folders."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


REQUIRED_FILES = ("pet.json", "spritesheet.webp")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", type=Path, default=Path.cwd() / "dist")
    parser.add_argument("--pet-id", required=True)
    parser.add_argument(
        "--codex-pets-dir",
        type=Path,
        default=Path.home() / ".codex" / "pets",
    )
    parser.add_argument(
        "--openpets-pets-dir",
        type=Path,
        default=Path(os.environ.get("APPDATA", "")) / "@open-pets" / "desktop" / "pets",
    )
    parser.add_argument(
        "--skip-openpets-app-copy",
        action="store_true",
        help="Only update the Codex local pet folder.",
    )
    return parser.parse_args()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"Could not read JSON: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"JSON must be an object: {path}")
    return value


def validate_dist(dist: Path, pet_id: str) -> dict[str, Any]:
    if not dist.is_dir():
        raise SystemExit(f"Build output does not exist: {dist}")
    missing = [name for name in REQUIRED_FILES if not (dist / name).is_file()]
    if missing:
        raise SystemExit(f"Build output is missing required files: {', '.join(missing)}")
    pet_json = read_json(dist / "pet.json")
    actual_id = pet_json.get("id")
    spritesheet_path = pet_json.get("spritesheetPath")
    if actual_id != pet_id:
        raise SystemExit(f"pet.json id is {actual_id!r}, expected {pet_id!r}")
    if spritesheet_path != "spritesheet.webp":
        raise SystemExit("pet.json must use spritesheetPath: \"spritesheet.webp\"")
    return pet_json


def copy_pet_files(dist: Path, target: Path) -> None:
    temp = target.with_name(f"{target.name}.__updating__")
    backup = target.with_name(f"{target.name}.__previous__")
    if temp.exists():
        shutil.rmtree(temp)
    if backup.exists():
        shutil.rmtree(backup)
    temp.mkdir(parents=True, exist_ok=True)
    for name in REQUIRED_FILES:
        shutil.copy2(dist / name, temp / name)

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.rename(backup)
    try:
        temp.rename(target)
    except Exception:
        if backup.exists() and not target.exists():
            backup.rename(target)
        raise
    if backup.exists():
        shutil.rmtree(backup)


def install(dist: Path, pet_id: str, root: Path) -> Path:
    target = root / pet_id
    copy_pet_files(dist, target)
    return target


def main() -> None:
    args = parse_args()
    dist = args.dist.resolve()
    pet_json = validate_dist(dist, args.pet_id)

    installed: list[dict[str, str]] = []
    codex_target = install(dist, args.pet_id, args.codex_pets_dir.resolve())
    installed.append({"target": "codex", "path": str(codex_target)})

    openpets_root = args.openpets_pets_dir.resolve()
    if not args.skip_openpets_app_copy:
        if openpets_root.parent.exists():
            openpets_target = install(dist, args.pet_id, openpets_root)
            installed.append({"target": "openpets-app", "path": str(openpets_target)})
        else:
            installed.append(
                {
                    "target": "openpets-app",
                    "path": str(openpets_root / args.pet_id),
                    "warning": "OpenPets app data folder was not found.",
                }
            )

    result = {
        "ok": True,
        "pet": {
            "id": pet_json.get("id"),
            "displayName": pet_json.get("displayName"),
            "spritesheetPath": pet_json.get("spritesheetPath"),
        },
        "installed": installed,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
