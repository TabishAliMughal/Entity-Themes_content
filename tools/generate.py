"""Procedural art made locally (no services, no cost). Candidates land in a staging folder for review."""
import json
import math
import random
import subprocess
import zipfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

PALETTES = [
    ("Aurora", ["#0b1f3a", "#1b7f79", "#7be0a8"]),
    ("Dusk", ["#1a1040", "#6a2c70", "#f08a5d"]),
    ("Tide", ["#021b36", "#05668d", "#00a896"]),
    ("Ember", ["#150a0a", "#6b1a1a", "#ff7a2f"]),
    ("Orchid", ["#140b2d", "#5a2a82", "#ff5ec4"]),
    ("Moss", ["#0d1b12", "#2f5d3a", "#c5d86d"]),
    ("Slate", ["#10141f", "#3a4a6b", "#aab8d8"]),
]
# Components the icon pack covers, one original geometric glyph each.
GLYPHS = {
    "phone": ["com.google.android.dialer/com.google.android.dialer.extensions.GoogleDialtactsActivity"],
    "message": ["com.google.android.apps.messaging/com.google.android.apps.messaging.ui.ConversationListActivity"],
    "browser": ["com.android.chrome/com.google.android.apps.chrome.Main"],
    "camera": ["com.google.android.GoogleCamera/com.android.camera.CameraLauncher", "com.android.camera2/com.android.camera.CameraLauncher"],
    "settings": ["com.android.settings/com.android.settings.Settings"],
    "music": ["com.spotify.music/com.spotify.music.MainActivity"],
}
MIX = ["wallpaper", "liveWallpaper", "scene3d", "iconPack", "launcherPreset", "tvWallpaper",
       "wallpaper", "wallpaper", "tvWallpaper", "wallpaper"]


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def art(size, colours, rng, phase=0.0, blobs=None):
    """Vertical gradient with soft glows; `phase` 0..1 moves the glows on a closed loop."""
    w, h = 90, max(1, round(90 * size[1] / size[0]))
    top, bottom = rgb(colours[0]), rgb(colours[1])
    base = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(base)
    for y in range(h):
        t = y / max(1, h - 1)
        draw.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    blobs = blobs or make_blobs(rng)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    for x, y, r, k in blobs:
        cx = (x + 0.12 * math.sin(2 * math.pi * phase + k)) * w
        cy = (y + 0.08 * math.cos(2 * math.pi * phase + k)) * h
        g.ellipse([cx - r * w, cy - r * w, cx + r * w, cy + r * w], fill=tuple(c // 2 for c in rgb(colours[1 + k % 2])))
    glow = glow.filter(ImageFilter.GaussianBlur(9))
    return ImageChops.screen(base, glow).resize(size, Image.BICUBIC)


def make_blobs(rng):
    return [(rng.random(), rng.random(), 0.18 + rng.random() * 0.22, k) for k in range(4)]


def thumbnail(image, path):
    small = image.convert("RGB")
    small.thumbnail((360, 360))
    small.save(path, "WEBP", quality=75)


def video(path, size, colours, rng, seconds=6, fps=24):
    blobs = make_blobs(rng)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-",
         "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "28", "-movflags", "+faststart", str(path)],
        stdin=subprocess.PIPE)
    first = None
    for i in range(seconds * fps):
        frame = art(size, colours, rng, i / (seconds * fps), blobs)
        first = first or frame
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")
    return first


def hills(size, colour, level, rng):
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    w, h = size
    k = rng.random() * 6
    points = [(x, h * (level + 0.06 * math.sin(x / w * 7 + k))) for x in range(0, w + 20, 20)]
    ImageDraw.Draw(image).polygon(points + [(w, h), (0, h)], fill=rgb(colour) + (235,))
    return image


def glyph(name, colour):
    image = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle([8, 8, 184, 184], radius=48, fill=rgb(colour) + (255,))
    white = (255, 255, 255, 255)
    if name == "phone":
        d.rounded_rectangle([68, 44, 124, 148], radius=14, outline=white, width=10)
    elif name == "message":
        d.rounded_rectangle([44, 56, 148, 124], radius=20, outline=white, width=10)
        d.polygon([(70, 122), (70, 150), (100, 122)], fill=white)
    elif name == "browser":
        d.ellipse([48, 48, 144, 144], outline=white, width=10)
        d.line([48, 96, 144, 96], fill=white, width=8)
        d.ellipse([74, 48, 118, 144], outline=white, width=8)
    elif name == "camera":
        d.rounded_rectangle([40, 64, 152, 140], radius=16, outline=white, width=10)
        d.ellipse([74, 80, 118, 124], outline=white, width=10)
    elif name == "settings":
        for y, x in ((66, 72), (96, 124), (126, 92)):
            d.line([48, y, 144, y], fill=white, width=8)
            d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=white)
    else:
        d.ellipse([56, 108, 96, 142], fill=white)
        d.line([92, 124, 92, 52, 138, 64], fill=white, width=10)
    return image


def icon_pack(path, colours):
    mapping = {}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, components in GLYPHS.items():
            blob = path.with_name(f"{name}.png")
            glyph(name, colours[1]).save(blob)
            z.write(blob, blob.name)
            blob.unlink()
            mapping.update({c: f"{name}.png" for c in components})
        z.writestr("map.json", json.dumps(mapping))
    return glyph("message", colours[1])


def candidate(out, kind, seed, small=False):
    """One candidate folder: candidate.json, files, preview.webp. `small` keeps test fixtures tiny."""
    rng = random.Random(seed)
    name, colours = PALETTES[seed % len(PALETTES)]
    slug = f"{name.lower()}-{seed}"
    folder = Path(out) / f"{kind.lower()}-{slug}"
    folder.mkdir(parents=True, exist_ok=True)
    scale = 4 if small else 1
    phone = (1440 // scale, 3040 // scale)
    meta = {"type": kind, "slug": slug, "name": name, "tags": ["procedural"], "devices": ["phone", "tablet"],
            "params": {"colors": colours},
            "provenance": {"tool": "tools/generate.py (Pillow, ffmpeg)", "model": None, "prompt": None, "seed": seed, "terms": "own work"}}
    if kind in ("wallpaper", "tvWallpaper"):
        size = phone
        if kind == "tvWallpaper":
            size, meta["devices"], meta["name"] = (3840 // scale, 2160 // scale), ["tv"], f"{name} TV"
        image = art(size, colours, rng)
        image.save(folder / "asset.webp", "WEBP", quality=82)
        meta["params"]["dim"] = 0.2
    elif kind == "liveWallpaper":
        image = video(folder / "asset.mp4", (360, 760) if small else (720, 1520), colours, rng, seconds=2 if small else 8)
        meta["name"] = f"{name} flow"
    elif kind == "scene3d":
        image = art(phone, colours, rng)
        meta["name"] = f"{name} depth"
        layers = [(image.convert("RGBA"), 0.1), (hills(phone, colours[1], 0.62, rng), 0.5), (hills(phone, colours[0], 0.78, rng), 1.0)]
        meta["layers"] = []
        for n, (layer, depth) in enumerate(layers):
            layer.save(folder / f"layer{n}.webp", "WEBP", quality=80)
            meta["layers"].append({"file": f"layer{n}.webp", "depth": depth})
    elif kind == "iconPack":
        image = icon_pack(folder / "asset.zip", colours)
        meta.update(name=f"{name} glyphs", devices=["phone", "tablet", "tv"])
        meta["params"].update(iconCount=len(GLYPHS))
    else:
        image = art(phone, colours, rng)
        meta["name"] = f"{name} layout"
        meta["params"].update(columns=4 + seed % 2, rows=5 + seed % 2, dock=4 + seed % 2, labels=True, drawer=["grid", "list"][seed % 2], accent=colours[2])
    thumbnail(image, folder / "preview.webp")
    (folder / "candidate.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return folder


def generate(out, count, seed, small=False):
    return [candidate(out, MIX[n % len(MIX)], seed + n, small) for n in range(count)]
