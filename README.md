# Bebe (Madoka Magica) OpenPets/Codex Pet

A fan-made animated **Bebe (Madoka Magica)** pet package for [OpenPets](https://openpets.dev/) and Codex local pets.

This repository contains the final pet package, source PNG frames, and scripts to rebuild the sprite atlas from the source frames.

## Animation Samples

| Idle | Waving | Jumping |
| --- | --- | --- |
| ![Idle animation](dist/qa/gifs/idle.gif) | ![Waving animation](dist/qa/gifs/waving.gif) | ![Jumping animation](dist/qa/gifs/jumping.gif) |

| Running Right | Waiting | Review |
| --- | --- | --- |
| ![Running right animation](dist/qa/gifs/running-right.gif) | ![Waiting animation](dist/qa/gifs/waiting.gif) | ![Review animation](dist/qa/gifs/review.gif) |

## Full Sprite Sheet Preview

![Bebe pet contact sheet](contact-sheet.png)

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
|-- pet.json
`-- spritesheet.webp
```

On Windows, that is usually:

```text
C:\Users\<you>\.codex\pets\bebe-madoka-magica\
```

3. Restart OpenPets, or reopen `Manage Pets...`.
4. Select **Bebe (Madoka Magica)** from the local/Codex pets area.

Note: this is a local/Codex pet package. It is not installed with `openpets install bebe-madoka-magica`, because that command installs pets from the official OpenPets catalog only.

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
python scripts\build_pet.py --source . --output dist --pet-id bebe-madoka-magica --display-name "Bebe (Madoka Magica)" --force
```

Install/update the local Codex/OpenPets copies:

```powershell
python scripts\install_pet.py --dist dist --pet-id bebe-madoka-magica
```

Or run the Windows convenience script:

```powershell
.\update_bebe_pet.bat
```

## Repository Layout

```text
.
|-- idle/                 # Source PNG frames
|-- running-right/
|-- running-left/
|-- waving/
|-- jumping/
|-- failed/
|-- waiting/
|-- running/
|-- review/
|-- dist/                 # Generated build output
|-- package/              # Release-ready pet folder
|-- scripts/
|-- update_bebe_pet.bat
|-- credits.txt
`-- README.md
```

## Release Assets

For each release, attach:

- `bebe-madoka-magica.zip`, containing only:
  - `bebe-madoka-magica/pet.json`
  - `bebe-madoka-magica/spritesheet.webp`
- Optionally attach `contact-sheet.png` for visual inspection.

## Attribution And Rights

This is an unofficial fan-made pet inspired by Bebe from *Puella Magi Madoka Magica*. It is not affiliated with, endorsed by, or sponsored by the rights holders of *Puella Magi Madoka Magica*.

Sprite credits: **OHMSBY**.

Source: https://sites.google.com/view/ohmsby-mugen/characters
