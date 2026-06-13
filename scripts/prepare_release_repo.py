#!/usr/bin/env python3
"""Prepare a standalone release repository for the Bebe OpenPets/Codex pet."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path


PET_ID = "bebe-madoka-magica"
DISPLAY_NAME = "Bebe (Madoka Magica)"
DESCRIPTION = "A fan-made animated Bebe pet for OpenPets and Codex."
REQUIRED_STATES = [
    "idle",
    "running-right",
    "running-left",
    "waving",
    "jumping",
    "failed",
    "waiting",
    "running",
    "review",
]


README = """# Bebe (Madoka Magica) OpenPets/Codex Pet

A fan-made animated **Bebe (Madoka Magica)** pet package for [OpenPets](https://openpets.dev/) and Codex local pets.

This repository contains the final pet package, source PNG frames, and scripts to rebuild the sprite atlas from the source frames.

## Preview

Open the generated inspector locally after building:

```text
dist/qa/inspector.html
```

The inspector lets you review each animation, switch timing modes, and inspect the final atlas before installing the pet.

## Install From A Release

1. Download `bebe-madoka-magica.zip` from the latest GitHub Release.
2. Extract it into your Codex pets folder so the final layout is:

```text
~/.codex/pets/bebe-madoka-magica/
├── pet.json
└── spritesheet.webp
```

On Windows, that is usually:

```text
C:\\Users\\<you>\\.codex\\pets\\bebe-madoka-magica\\
```

3. Restart OpenPets, or reopen `Manage Pets...`.
4. Select **Bebe (Madoka Magica)** from the local/Codex pets area.

## Rebuild Locally

Requirements:

- Python 3.10+
- Pillow

Install Pillow if needed:

```powershell
python -m pip install pillow
```

Build the pet:

```powershell
python scripts\\build_pet.py --source . --output dist --pet-id bebe-madoka-magica --display-name "Bebe (Madoka Magica)" --force
```

Install/update the local Codex/OpenPets copies:

```powershell
python scripts\\install_pet.py --dist dist --pet-id bebe-madoka-magica
```

Or run the Windows convenience script:

```powershell
.\\update_bebe_pet.bat
```

## Repository Layout

```text
.
├── idle/                 # Source PNG frames
├── running-right/
├── running-left/
├── waving/
├── jumping/
├── failed/
├── waiting/
├── running/
├── review/
├── dist/                 # Generated build output
├── package/              # Release-ready pet folder
├── scripts/
├── update_bebe_pet.bat
├── credits.txt
└── README.md
```

## Release Assets

For each release, attach:

- `bebe-madoka-magica.zip`, containing only:
  - `bebe-madoka-magica/pet.json`
  - `bebe-madoka-magica/spritesheet.webp`
- Optionally attach `contact-sheet.png` for visual inspection.

## Attribution And Rights

This is an unofficial fan-made pet inspired by Bebe from *Puella Magi Madoka Magica*. It is not affiliated with, endorsed by, or sponsored by the rights holders of *Puella Magi Madoka Magica*.

Original sprite/reference credit source:

```text
https://sites.google.com/view/ohmsby-mugen/characters
```

Only publish this pet publicly if you have the rights or permissions required for your intended use and platform.
"""


GITIGNORE = """# Generated caches
__pycache__/
*.pyc

# Local tooling
.opencode/
.playwright-mcp/

# Temporary build folders
dist.__building__/
dist.__previous__/
*.backup-*/

# OS files
Thumbs.db
.DS_Store
"""


RELEASE_NOTES = """# Release Notes

## v1.0.0

Initial release of the Bebe (Madoka Magica) fan-made OpenPets/Codex pet.

### Assets

- `bebe-madoka-magica.zip`: installable pet package.
- `contact-sheet.png`: visual QA sheet for the generated atlas.

### Install

Extract the ZIP so it creates:

```text
~/.codex/pets/bebe-madoka-magica/pet.json
~/.codex/pets/bebe-madoka-magica/spritesheet.webp
```
"""


LICENSE = """Fan Asset Notice

This repository packages an unofficial fan-made pet inspired by Bebe from Puella Magi Madoka Magica.

No ownership of Puella Magi Madoka Magica, Bebe, or related intellectual property is claimed by this repository.

Source credit:
https://sites.google.com/view/ohmsby-mugen/characters

Before redistributing, confirm that your intended use complies with the rights, licenses, and platform policies that apply to the original character and source assets.
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path.cwd())
    parser.add_argument("--target", type=Path, required=True)
    return parser.parse_args()


def copy_tree(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)


def copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def run(command: list[str], cwd: Path) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def main() -> None:
    args = parse_args()
    source = args.source.resolve()
    target = args.target.resolve()
    target.mkdir(parents=True, exist_ok=True)

    dist = source / "dist"
    if not (dist / "pet.json").is_file() or not (dist / "spritesheet.webp").is_file():
        raise SystemExit("Build dist is missing pet.json or spritesheet.webp. Run build_pet.py first.")

    pet_json = json.loads((dist / "pet.json").read_text(encoding="utf-8"))
    if pet_json.get("id") != PET_ID:
        raise SystemExit(f"dist/pet.json id must be {PET_ID!r}")

    for state in REQUIRED_STATES:
        copy_tree(source / state, target / state)

    copy_tree(source / "scripts", target / "scripts")
    copy_tree(dist, target / "dist")

    package_dir = target / "package" / PET_ID
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir(parents=True, exist_ok=True)
    copy_file(dist / "pet.json", package_dir / "pet.json")
    copy_file(dist / "spritesheet.webp", package_dir / "spritesheet.webp")

    copy_file(source / "update_bebe_pet.bat", target / "update_bebe_pet.bat")
    copy_file(source / "credits.txt", target / "credits.txt")
    (target / "README.md").write_text(README, encoding="utf-8")
    (target / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (target / "RELEASE_NOTES.md").write_text(RELEASE_NOTES, encoding="utf-8")
    (target / "LICENSE").write_text(LICENSE, encoding="utf-8")

    if (dist / "qa" / "contact-sheet.png").is_file():
        copy_file(dist / "qa" / "contact-sheet.png", target / "contact-sheet.png")

    archive_base = target / PET_ID
    archive_path = shutil.make_archive(str(archive_base), "zip", root_dir=target / "package")
    print(json.dumps({"ok": True, "target": str(target), "zip": archive_path}, indent=2))


if __name__ == "__main__":
    main()
