#!/usr/bin/env python3
"""Build a Codex/OpenPets pet atlas from transparent PNG animation folders."""

from __future__ import annotations

import argparse
import json
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

from PIL import Image, ImageDraw, ImageSequence


CELL_W = 192
CELL_H = 208
COLS = 8
ROWS = 9
ATLAS_W = CELL_W * COLS
ATLAS_H = CELL_H * ROWS

STATE_ORDER = [
    ("idle", 6, [280, 110, 110, 140, 140, 320]),
    ("running-right", 8, [120, 120, 120, 120, 120, 120, 120, 220]),
    ("running-left", 8, [120, 120, 120, 120, 120, 120, 120, 220]),
    ("waving", 4, [140, 140, 140, 280]),
    ("jumping", 5, [140, 140, 140, 140, 280]),
    ("failed", 8, [140, 140, 140, 140, 140, 140, 140, 240]),
    ("waiting", 6, [150, 150, 150, 150, 150, 260]),
    ("running", 6, [120, 120, 120, 120, 120, 220]),
    ("review", 6, [150, 150, 150, 150, 150, 280]),
]

STATE_ROWS = {name: row for row, (name, _, _) in enumerate(STATE_ORDER)}
PREVIEW_FRAME_MS = 140


@dataclass(frozen=True)
class Policy:
    mode: str
    anchor: str
    margin_x: int = 10
    margin_top: int = 10
    margin_bottom: int = 10
    max_upscale: float = 1.8
    target_h: int = 156


POLICIES = {
    "idle": Policy("common", "ground", max_upscale=1.62, target_h=176),
    "running-right": Policy("common", "ground", max_upscale=1.75, target_h=140),
    "running-left": Policy("common", "ground", max_upscale=1.75, target_h=140),
    "waving": Policy("common", "ground", max_upscale=1.48, target_h=146),
    "jumping": Policy("common", "jump", max_upscale=1.58, target_h=160),
    "failed": Policy("adaptive", "ground", max_upscale=1.45, target_h=154),
    "waiting": Policy("adaptive", "ground", max_upscale=1.35, target_h=150),
    "running": Policy("common", "ground", max_upscale=1.44, target_h=132),
    "review": Policy("common", "ground", max_upscale=1.62, target_h=150),
}

JUMP_LIFT = [0, 26, 52, 26, 0]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path.cwd() / "dist")
    parser.add_argument("--pet-id", default="custom-pet")
    parser.add_argument("--display-name", default="Custom Pet")
    parser.add_argument(
        "--description",
        default="A custom animated pet prepared for OpenPets and Codex.",
    )
    parser.add_argument(
        "--preview-frame-ms",
        type=int,
        default=PREVIEW_FRAME_MS,
        help="Uniform frame duration used by inspector preview GIFs.",
    )
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def alpha_bbox(image: Image.Image) -> tuple[int, int, int, int] | None:
    if image.mode != "RGBA":
        image = image.convert("RGBA")
    return image.getchannel("A").getbbox()


def load_frames(source: Path) -> dict[str, list[dict[str, Any]]]:
    states: dict[str, list[dict[str, Any]]] = {}
    for state, expected, _ in STATE_ORDER:
        folder = source / state
        if not folder.is_dir():
            raise SystemExit(f"Missing animation folder: {folder}")
        files = sorted(folder.glob("*.png"))
        if len(files) != expected:
            raise SystemExit(
                f"{state} expects {expected} PNG frames, found {len(files)} in {folder}"
            )
        frames = []
        for index, path in enumerate(files):
            expected_name = f"{index:02d}.png"
            if path.name != expected_name:
                raise SystemExit(f"{state} frame {index} must be named {expected_name}, got {path.name}")
            image = Image.open(path).convert("RGBA")
            bbox = alpha_bbox(image)
            if bbox is None:
                raise SystemExit(f"{path} has no visible non-transparent pixels")
            left, top, right, bottom = bbox
            frames.append(
                {
                    "path": path,
                    "image": image,
                    "bbox": bbox,
                    "bbox_w": right - left,
                    "bbox_h": bottom - top,
                    "width": image.width,
                    "height": image.height,
                }
            )
        states[state] = frames
    return states


def common_scale(frames: list[dict[str, Any]], policy: Policy) -> float:
    max_w = max(frame["bbox_w"] for frame in frames)
    max_h = max(frame["bbox_h"] for frame in frames)
    fit_w = (CELL_W - 2 * policy.margin_x) / max_w
    fit_h = (CELL_H - policy.margin_top - policy.margin_bottom) / max_h
    return min(policy.max_upscale, fit_w, fit_h)


def adaptive_base_scale(frames: list[dict[str, Any]], policy: Policy) -> float:
    median_h = median(frame["bbox_h"] for frame in frames)
    median_w = median(frame["bbox_w"] for frame in frames)
    target_w = CELL_W - 2 * policy.margin_x
    return min(policy.max_upscale, policy.target_h / median_h, target_w / median_w)


def fit_scale(frame: dict[str, Any], policy: Policy) -> float:
    fit_w = (CELL_W - 2 * policy.margin_x) / frame["bbox_w"]
    fit_h = (CELL_H - policy.margin_top - policy.margin_bottom) / frame["bbox_h"]
    return min(fit_w, fit_h)


def checkerboard(size: tuple[int, int], square: int = 16) -> Image.Image:
    image = Image.new("RGBA", size, (255, 255, 255, 255))
    draw = ImageDraw.Draw(image)
    colors = [(238, 238, 238, 255), (204, 204, 204, 255)]
    for y in range(0, size[1], square):
        for x in range(0, size[0], square):
            color = colors[((x // square) + (y // square)) % 2]
            draw.rectangle([x, y, x + square - 1, y + square - 1], fill=color)
    return image


def normalize_state(
    state: str,
    frames: list[dict[str, Any]],
    output_dir: Path,
) -> tuple[list[Image.Image], list[dict[str, Any]], dict[str, Any]]:
    policy = POLICIES[state]
    base_scale = common_scale(frames, policy) if policy.mode == "common" else adaptive_base_scale(frames, policy)
    state_dir = output_dir / "normalized" / state
    state_dir.mkdir(parents=True, exist_ok=True)
    normalized: list[Image.Image] = []
    records: list[dict[str, Any]] = []

    max_scale_delta = 0.0
    for index, frame in enumerate(frames):
        warnings = []
        scale = base_scale
        frame_fit = fit_scale(frame, policy)
        if policy.mode == "adaptive" and frame_fit < scale:
            max_scale_delta = max(max_scale_delta, scale - frame_fit)
            scale = frame_fit
            warnings.append("scale reduced to fit large pose")
        if scale > 1.6:
            warnings.append("upscale above 1.6x")

        left, top, right, bottom = frame["bbox"]
        cropped = frame["image"].crop((left, top, right, bottom))
        new_w = max(1, int(round(cropped.width * scale)))
        new_h = max(1, int(round(cropped.height * scale)))
        resized = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

        x = int(round((CELL_W - new_w) / 2))
        if policy.anchor == "jump":
            lift = JUMP_LIFT[index] if index < len(JUMP_LIFT) else 0
            y = CELL_H - policy.margin_bottom - new_h - lift
            y = max(policy.margin_top, min(y, CELL_H - policy.margin_bottom - new_h))
        else:
            y = CELL_H - policy.margin_bottom - new_h

        if x < 0 or y < 0 or x + new_w > CELL_W or y + new_h > CELL_H:
            warnings.append("frame touches or exceeds cell bounds")
        canvas = Image.new("RGBA", (CELL_W, CELL_H), (0, 0, 0, 0))
        canvas.alpha_composite(resized, (x, y))
        out_path = state_dir / f"{index:02d}.png"
        canvas.save(out_path)
        normalized.append(canvas)
        records.append(
            {
                "state": state,
                "frame": index,
                "source": str(frame["path"]),
                "source_size": [frame["width"], frame["height"]],
                "bbox": [left, top, right, bottom],
                "bbox_size": [frame["bbox_w"], frame["bbox_h"]],
                "scale": round(scale, 4),
                "base_scale": round(base_scale, 4),
                "output_size": [new_w, new_h],
                "position": [x, y],
                "warnings": warnings,
            }
        )
    summary = {
        "state": state,
        "policy": policy.__dict__,
        "base_scale": round(base_scale, 4),
        "max_scale_delta": round(max_scale_delta, 4),
    }
    return normalized, records, summary


def compose_atlas(normalized: dict[str, list[Image.Image]], output: Path) -> Image.Image:
    atlas = Image.new("RGBA", (ATLAS_W, ATLAS_H), (0, 0, 0, 0))
    for row, (state, expected, _) in enumerate(STATE_ORDER):
        frames = normalized[state]
        if len(frames) != expected:
            raise SystemExit(f"{state} has {len(frames)} normalized frames, expected {expected}")
        for col, frame in enumerate(frames):
            atlas.alpha_composite(frame, (col * CELL_W, row * CELL_H))
    atlas.save(output / "spritesheet.png")
    atlas.save(output / "spritesheet.webp", lossless=True, quality=100, method=6)
    return atlas


def make_contact_sheet(normalized: dict[str, list[Image.Image]], output: Path) -> None:
    label_w = 150
    header_h = 30
    sheet = checkerboard((label_w + ATLAS_W, header_h + ATLAS_H), 16)
    draw = ImageDraw.Draw(sheet)
    draw.rectangle([0, 0, sheet.width, header_h], fill=(32, 32, 32, 255))
    for col in range(COLS):
        x = label_w + col * CELL_W
        draw.text((x + 8, 8), f"{col:02d}", fill=(255, 255, 255, 255))
    for row, (state, _, _) in enumerate(STATE_ORDER):
        y = header_h + row * CELL_H
        draw.rectangle([0, y, label_w - 1, y + CELL_H - 1], fill=(32, 32, 32, 255))
        draw.text((10, y + 10), state, fill=(255, 255, 255, 255))
        for col in range(COLS):
            draw.rectangle(
                [label_w + col * CELL_W, y, label_w + (col + 1) * CELL_W - 1, y + CELL_H - 1],
                outline=(90, 90, 90, 255),
            )
        for col, frame in enumerate(normalized[state]):
            sheet.alpha_composite(frame, (label_w + col * CELL_W, y))
    qa_dir = output / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(qa_dir / "contact-sheet.png")


def gif_frames(frames: list[Image.Image]) -> list[Image.Image]:
    bg = checkerboard((CELL_W, CELL_H), 12).convert("RGBA")
    rendered = []
    for frame in frames:
        canvas = bg.copy()
        canvas.alpha_composite(frame)
        rendered.append(canvas.convert("P", palette=Image.Palette.ADAPTIVE))
    return rendered


def make_gifs(normalized: dict[str, list[Image.Image]], output: Path, preview_frame_ms: int) -> None:
    gif_dir = output / "qa" / "gifs"
    gif_dir.mkdir(parents=True, exist_ok=True)
    contract_gif_dir = output / "qa" / "gifs-contract"
    contract_gif_dir.mkdir(parents=True, exist_ok=True)
    for state, _, durations in STATE_ORDER:
        frames = gif_frames(normalized[state])
        frames[0].save(
            gif_dir / f"{state}.gif",
            save_all=True,
            append_images=frames[1:],
            duration=preview_frame_ms,
            loop=0,
            disposal=2,
        )
        frames[0].save(
            contract_gif_dir / f"{state}.gif",
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            disposal=2,
        )


def validate_atlas(atlas: Image.Image, normalized: dict[str, list[Image.Image]]) -> list[str]:
    errors: list[str] = []
    if atlas.size != (ATLAS_W, ATLAS_H):
        errors.append(f"atlas size is {atlas.size}, expected {(ATLAS_W, ATLAS_H)}")
    for state, frames in normalized.items():
        for index, frame in enumerate(frames):
            if frame.size != (CELL_W, CELL_H):
                errors.append(f"{state}/{index:02d}.png has size {frame.size}")
    alpha = atlas.getchannel("A")
    for row, (state, used, _) in enumerate(STATE_ORDER):
        for col in range(used, COLS):
            cell_alpha = alpha.crop((col * CELL_W, row * CELL_H, (col + 1) * CELL_W, (row + 1) * CELL_H))
            if cell_alpha.getbbox() is not None:
                errors.append(f"unused cell is not transparent: {state} col {col}")
    return errors


def write_pet_json(output: Path, pet_id: str, display_name: str, description: str) -> None:
    payload = {
        "id": pet_id,
        "displayName": display_name,
        "description": description,
        "spritesheetPath": "spritesheet.webp",
    }
    (output / "pet.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def html_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_inspector(output: Path, analysis: dict[str, Any], preview_frame_ms: int) -> None:
    qa_dir = output / "qa"
    states = [
        {
            "name": state,
            "frames": [f"../normalized/{state}/{i:02d}.png" for i in range(count)],
            "gif": f"gifs/{state}.gif",
            "contractGif": f"gifs-contract/{state}.gif",
            "durations": durations,
            "uniformDuration": preview_frame_ms,
        }
        for state, count, durations in STATE_ORDER
    ]
    warning_rows = [
        record
        for record in analysis["frames"]
        if record.get("warnings")
    ]
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Pet Inspector</title>
  <style>
    :root {{ color-scheme: light dark; font-family: Arial, sans-serif; }}
    body {{ margin: 0; background: #171717; color: #f4f4f4; }}
    header {{ padding: 16px 20px; border-bottom: 1px solid #333; }}
    main {{ display: grid; grid-template-columns: minmax(300px, 420px) 1fr; gap: 20px; padding: 20px; }}
    button, select, input {{ font: inherit; }}
    button {{ border: 1px solid #555; background: #242424; color: #f4f4f4; padding: 8px 10px; border-radius: 6px; cursor: pointer; }}
    button.active {{ background: #0f766e; border-color: #14b8a6; }}
    .panel {{ border: 1px solid #333; border-radius: 8px; padding: 14px; background: #202020; }}
    .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .previewWrap {{ display: grid; place-items: center; min-height: 360px; }}
    .preview {{ width: 384px; height: 416px; image-rendering: pixelated; object-fit: contain; border: 1px solid #444; }}
    .checker {{ background-color: #ddd; background-image: linear-gradient(45deg,#bbb 25%,transparent 25%),linear-gradient(-45deg,#bbb 25%,transparent 25%),linear-gradient(45deg,transparent 75%,#bbb 75%),linear-gradient(-45deg,transparent 75%,#bbb 75%); background-size: 24px 24px; background-position: 0 0,0 12px,12px -12px,-12px 0; }}
    .light {{ background: #f2f2f2; }}
    .dark {{ background: #111; }}
    .stateButtons {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 12px; }}
    .meta, .warnings {{ font-size: 13px; color: #d6d6d6; line-height: 1.45; }}
    .warnings li {{ margin-bottom: 6px; }}
    .sheet {{ max-width: 100%; height: auto; border: 1px solid #444; background: #fff; }}
    a {{ color: #67e8f9; }}
    @media (max-width: 900px) {{ main {{ grid-template-columns: 1fr; }} .preview {{ width: 288px; height: 312px; }} }}
  </style>
</head>
<body>
  <header>
    <h1>Pet Inspector</h1>
    <div class="meta">Review normalized frames, GIFs, atlas, and contact sheet before installing the pet.</div>
  </header>
  <main>
    <section class="panel">
      <label for="stateSelect">Animation</label>
      <select id="stateSelect"></select>
      <div class="stateButtons" id="stateButtons"></div>
      <hr>
      <div class="controls">
        <button id="playPause">Pause</button>
        <button id="prevFrame">Prev</button>
        <button id="nextFrame">Next</button>
      </div>
      <p class="meta">Frame <span id="frameNow">1</span> / <span id="frameTotal">1</span></p>
      <label for="speed">Speed multiplier: <span id="speedValue">1.00x</span></label>
      <input id="speed" type="range" min="0.25" max="3" step="0.05" value="1">
      <label for="timingMode">Timing</label>
      <select id="timingMode">
        <option value="uniform" selected>Uniform preview</option>
        <option value="contract">Contract timing</option>
      </select>
      <p>Background</p>
      <div class="controls">
        <button data-bg="checker" class="bgBtn active">Checker</button>
        <button data-bg="light" class="bgBtn">Light</button>
        <button data-bg="dark" class="bgBtn">Dark</button>
      </div>
      <hr>
      <div class="meta">
        <div><a id="gifLink" href="#">Open GIF</a></div>
        <div><a id="contractGifLink" href="#">Open contract GIF</a></div>
        <div><a href="../spritesheet.png">Open spritesheet PNG</a></div>
        <div><a href="../spritesheet.webp">Open spritesheet WebP</a></div>
        <div><a href="contact-sheet.png">Open contact sheet</a></div>
        <div><a href="analysis.json">Open analysis JSON</a></div>
      </div>
    </section>
    <section class="panel">
      <div class="previewWrap">
        <img id="preview" class="preview checker" alt="Animation preview">
      </div>
      <h2>Warnings</h2>
      <ul id="warnings" class="warnings"></ul>
      <h2>Contact Sheet</h2>
      <img class="sheet" src="contact-sheet.png" alt="Contact sheet">
    </section>
  </main>
  <script>
    const STATES = {html_json(states)};
    const WARNING_ROWS = {html_json(warning_rows)};
    const select = document.getElementById('stateSelect');
    const buttons = document.getElementById('stateButtons');
    const preview = document.getElementById('preview');
    const frameNow = document.getElementById('frameNow');
    const frameTotal = document.getElementById('frameTotal');
    const playPause = document.getElementById('playPause');
    const speed = document.getElementById('speed');
    const speedValue = document.getElementById('speedValue');
    const timingMode = document.getElementById('timingMode');
    const gifLink = document.getElementById('gifLink');
    const contractGifLink = document.getElementById('contractGifLink');
    const warnings = document.getElementById('warnings');
    let stateIndex = 0;
    let frameIndex = 0;
    let playing = true;
    let timer = null;

    function state() {{ return STATES[stateIndex]; }}
    function schedule() {{
      clearTimeout(timer);
      if (!playing) return;
      const durations = timingMode.value === 'uniform'
        ? state().frames.map(() => state().uniformDuration)
        : state().durations;
      const delay = durations[frameIndex] / Number(speed.value);
      timer = setTimeout(() => {{
        frameIndex = (frameIndex + 1) % state().frames.length;
        render();
        schedule();
      }}, delay);
    }}
    function render() {{
      const current = state();
      preview.src = current.frames[frameIndex];
      frameNow.textContent = String(frameIndex + 1);
      frameTotal.textContent = String(current.frames.length);
      gifLink.href = current.gif;
      contractGifLink.href = current.contractGif;
      [...buttons.children].forEach((button, index) => button.classList.toggle('active', index === stateIndex));
      select.value = current.name;
      warnings.innerHTML = '';
      const rows = WARNING_ROWS.filter(row => row.state === current.name);
      if (!rows.length) {{
        const li = document.createElement('li');
        li.textContent = 'No warnings for this animation.';
        warnings.appendChild(li);
      }} else {{
        for (const row of rows) {{
          const li = document.createElement('li');
          li.textContent = `${{row.state}}/${{String(row.frame).padStart(2, '0')}}: ${{row.warnings.join(', ')}}. Scale ${{row.scale}}, output ${{row.output_size[0]}}x${{row.output_size[1]}} at ${{row.position[0]}},${{row.position[1]}}.`;
          warnings.appendChild(li);
        }}
      }}
    }}
    function choose(index) {{
      stateIndex = index;
      frameIndex = 0;
      render();
      schedule();
    }}
    STATES.forEach((item, index) => {{
      const option = document.createElement('option');
      option.value = item.name;
      option.textContent = item.name;
      select.appendChild(option);
      const button = document.createElement('button');
      button.textContent = item.name;
      button.addEventListener('click', () => choose(index));
      buttons.appendChild(button);
      for (const src of item.frames) {{
        const img = new Image();
        img.src = src;
      }}
    }});
    select.addEventListener('change', () => choose(STATES.findIndex(item => item.name === select.value)));
    playPause.addEventListener('click', () => {{
      playing = !playing;
      playPause.textContent = playing ? 'Pause' : 'Play';
      schedule();
    }});
    document.getElementById('prevFrame').addEventListener('click', () => {{
      playing = false;
      playPause.textContent = 'Play';
      frameIndex = (frameIndex - 1 + state().frames.length) % state().frames.length;
      render();
      schedule();
    }});
    document.getElementById('nextFrame').addEventListener('click', () => {{
      playing = false;
      playPause.textContent = 'Play';
      frameIndex = (frameIndex + 1) % state().frames.length;
      render();
      schedule();
    }});
    speed.addEventListener('input', () => {{
      speedValue.textContent = `${{Number(speed.value).toFixed(2)}}x`;
      schedule();
    }});
    timingMode.addEventListener('change', () => schedule());
    document.querySelectorAll('.bgBtn').forEach(button => {{
      button.addEventListener('click', () => {{
        document.querySelectorAll('.bgBtn').forEach(item => item.classList.remove('active'));
        button.classList.add('active');
        preview.className = `preview ${{button.dataset.bg}}`;
      }});
    }});
    choose(0);
  </script>
</body>
</html>
"""
    (qa_dir / "inspector.html").write_text(html, encoding="utf-8")


def write_analysis(output: Path, analysis: dict[str, Any]) -> None:
    qa_dir = output / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    (qa_dir / "analysis.json").write_text(json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    source = args.source.resolve()
    output = args.output.resolve()
    states = load_frames(source)
    build_output = output.with_name(f"{output.name}.__building__")
    previous_output = output.with_name(f"{output.name}.__previous__")
    if output.exists():
        if not args.force:
            raise SystemExit(f"Output already exists, pass --force to replace: {output}")
    if build_output.exists():
        shutil.rmtree(build_output)
    if previous_output.exists():
        shutil.rmtree(previous_output)
    build_output.mkdir(parents=True, exist_ok=True)

    normalized: dict[str, list[Image.Image]] = {}
    frame_records: list[dict[str, Any]] = []
    state_summaries: list[dict[str, Any]] = []
    for state, _, _ in STATE_ORDER:
        state_frames, records, summary = normalize_state(state, states[state], build_output)
        normalized[state] = state_frames
        frame_records.extend(records)
        state_summaries.append(summary)

    atlas = compose_atlas(normalized, build_output)
    make_contact_sheet(normalized, build_output)
    make_gifs(normalized, build_output, args.preview_frame_ms)
    errors = validate_atlas(atlas, normalized)
    analysis = {
        "ok": not errors,
        "source": str(source),
        "output": str(output),
        "cell": [CELL_W, CELL_H],
        "atlas": [ATLAS_W, ATLAS_H],
        "states": [
            {"name": state, "row": row, "frames": count, "durations_ms": durations}
            for row, (state, count, durations) in enumerate(STATE_ORDER)
        ],
        "state_summaries": state_summaries,
        "frames": frame_records,
        "validation_errors": errors,
    }
    write_analysis(build_output, analysis)
    write_inspector(build_output, analysis, args.preview_frame_ms)
    write_pet_json(build_output, args.pet_id, args.display_name, args.description)

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        raise SystemExit(1)
    if output.exists():
        output.rename(previous_output)
    build_output.rename(output)
    if previous_output.exists():
        shutil.rmtree(previous_output)
    print(json.dumps({"ok": True, "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
