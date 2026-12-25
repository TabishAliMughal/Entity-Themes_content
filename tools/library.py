"""Library rules: build index.json, validate, rotate, repair sets. Mirrors the app's src/catalog/schema.js."""
import datetime
import hashlib
import json
import re
import zipfile
from pathlib import Path

MB = 1024 * 1024
MAX_BYTES = {"wallpaper": 2 * MB, "tvWallpaper": 2 * MB, "liveWallpaper": 8 * MB, "iconPack": 10 * MB, "scene3d": 6 * MB}
THUMB_MAX = 100 * 1024
TYPES = set(MAX_BYTES) | {"launcherPreset"}
DEVICES = {"phone", "tablet", "tv", "wear"}
SOURCES = {"own", "ai-assisted", "cc0", "permissive"}
MIN_PER_TYPE = 5
ZIP_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*\.(png|webp|json)$")
BUNDLED_IDS = Path(__file__).with_name("bundled-ids.json")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8", newline="\n")


def file_info(data_dir, rel):
    blob = (Path(data_dir) / rel).read_bytes()
    return {"url": rel, "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)}


def load_index(data_dir):
    path = Path(data_dir) / "index.json"
    if path.exists():
        return read_json(path)
    return {"schema": 1, "catalogVersion": 1, "updatedAt": "", "flags": {"volumePanel": True, "launcher": True}, "items": [], "sets": []}


def build_index(data_dir, previous=None):
    """index.json = its own items, plus launchers/*.json, sets/*.json and 3d/<slug>/scene.json merged in."""
    data_dir = Path(data_dir)
    index = previous or load_index(data_dir)
    items = [i for i in index["items"] if i["type"] != "launcherPreset"]
    for item in items:
        if item["type"] == "scene3d":
            scene = data_dir / "3d" / item["id"].split(".", 1)[1] / "scene.json"
            item["params"] = {**item.get("params", {}), "layers": [
                {**file_info(data_dir, f"3d/{scene.parent.name}/{layer['file']}"), "depth": layer["depth"]}
                for layer in read_json(scene)["layers"]
            ]}
    items += [read_json(p) for p in sorted((data_dir / "launchers").glob("*.json"))]
    index["items"] = items
    index["sets"] = [read_json(p) for p in sorted((data_dir / "sets").glob("*.json"))]
    index["updatedAt"] = datetime.date.today().isoformat()
    write_json(data_dir / "index.json", index)
    return index


def files_of(item):
    out = []
    for f in (item.get("asset"), item.get("thumb")):
        if f and f.get("url"):
            out.append(f)
    return out + item.get("params", {}).get("layers", [])


def _check_file(data_dir, f, limit, errors, who):
    rel = f.get("url", "")
    path = Path(data_dir) / rel
    if not rel or ".." in rel or rel.startswith("/") or ":" in rel or not path.is_file():
        errors.append(f"{who}: missing or unsafe file {rel!r}")
        return
    real = file_info(data_dir, rel)
    if f.get("sha256") != real["sha256"] or f.get("bytes") != real["bytes"]:
        errors.append(f"{who}: hash or size mismatch for {rel}")
    if real["bytes"] > limit:
        errors.append(f"{who}: {rel} is over the size limit")


def validate(data_dir):
    """Returns a list of problems; empty means publishable."""
    errors = []
    index = load_index(data_dir)
    bundled = set(read_json(BUNDLED_IDS)) if BUNDLED_IDS.exists() else set()
    if index.get("schema") != 1 or not isinstance(index.get("catalogVersion"), int):
        errors.append("index: bad schema or catalogVersion")
    ids = set()
    for item in index["items"]:
        who = item.get("id", "?")
        if not re.match(r"^[a-z0-9]+\.[a-z0-9-]+$", who) or who in ids:
            errors.append(f"{who}: bad or duplicate id")
        ids.add(who)
        kind = item.get("type")
        if kind not in TYPES:
            errors.append(f"{who}: unknown type")
            continue
        if not item.get("name") or not item.get("license") or item.get("source") not in SOURCES:
            errors.append(f"{who}: needs name, license and an allowed source")
        if not item.get("devices") or not set(item["devices"]) <= DEVICES:
            errors.append(f"{who}: bad devices")
        if not re.match(r"^\d{2}\.\d{2}\.\d{2}$", item.get("minAppVersion", "")):
            errors.append(f"{who}: bad minAppVersion")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", item.get("addedAt", "")):
            errors.append(f"{who}: bad addedAt")
        if item.get("thumb"):
            _check_file(data_dir, item["thumb"], THUMB_MAX, errors, who)
        if kind == "launcherPreset":
            if not isinstance(item.get("params"), dict):
                errors.append(f"{who}: missing params")
            continue
        if kind == "scene3d":
            layers = item.get("params", {}).get("layers", [])
            if not 2 <= len(layers) <= 5:
                errors.append(f"{who}: needs 2 to 5 layers")
            for layer in layers:
                _check_file(data_dir, layer, MAX_BYTES[kind], errors, who)
            if sum(layer.get("bytes", 0) for layer in layers) > MAX_BYTES[kind]:
                errors.append(f"{who}: layers over the size limit")
            continue
        _check_file(data_dir, item.get("asset", {}), MAX_BYTES[kind], errors, who)
        if kind == "iconPack":
            errors += [f"{who}: {e}" for e in check_pack(Path(data_dir) / item.get("asset", {}).get("url", ""))]
    for item in index["items"]:
        if item.get("type") == "launcherPreset":
            for key in ("wallpaper", "iconPack"):
                ref = item.get("params", {}).get(key)
                if ref and ref not in ids | bundled:
                    errors.append(f"{item['id']}: {key} {ref} does not exist")
    for s in index["sets"]:
        missing = [m for m in s.get("members", []) if m not in ids | bundled]
        if missing or not s.get("id") or not s.get("name"):
            errors.append(f"set {s.get('id')}: bad or missing members {missing}")
    return errors


def check_pack(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except (OSError, zipfile.BadZipFile):
        return ["not a zip"]
    if "map.json" not in names or not all(ZIP_NAME.match(n) for n in names):
        return ["pack must be flat images plus map.json"]
    return []


def rotate(data_dir, added):
    """Removes as many of the oldest items as were added; no type drops below MIN_PER_TYPE."""
    data_dir = Path(data_dir)
    index = load_index(data_dir)
    counts = {}
    for item in index["items"]:
        counts[item["type"]] = counts.get(item["type"], 0) + 1
    removed = []
    for item in sorted(index["items"], key=lambda i: (i["addedAt"], i["id"])):
        if len(removed) >= len(added):
            break
        if item["id"] in added or counts[item["type"]] <= MIN_PER_TYPE:
            continue
        counts[item["type"]] -= 1
        removed.append(item)
    gone = {i["id"] for i in removed}
    for item in removed:
        for f in files_of(item):
            (data_dir / f["url"]).unlink(missing_ok=True)
        slug = item["id"].split(".", 1)[1]
        if item["type"] == "launcherPreset":
            (data_dir / "launchers" / f"{slug}.json").unlink(missing_ok=True)
        if item["type"] == "scene3d":
            (data_dir / "3d" / slug / "scene.json").unlink(missing_ok=True)
            if (data_dir / "3d" / slug).is_dir() and not any((data_dir / "3d" / slug).iterdir()):
                (data_dir / "3d" / slug).rmdir()
    index["items"] = [i for i in index["items"] if i["id"] not in gone]
    repair(data_dir, gone)
    build_index(data_dir, index)
    return sorted(gone)


def repair(data_dir, gone):
    """Drops removed members from sets (deleting sets left with one) and dangling preset references."""
    for path in (Path(data_dir) / "sets").glob("*.json"):
        s = read_json(path)
        members = [m for m in s["members"] if m not in gone]
        if len(members) < 2:
            path.unlink()
        elif members != s["members"]:
            write_json(path, {**s, "members": members})
    for path in (Path(data_dir) / "launchers").glob("*.json"):
        preset = read_json(path)
        kept = {k: v for k, v in preset["params"].items() if not (k in ("wallpaper", "iconPack") and v in gone)}
        if kept != preset["params"]:
            write_json(path, {**preset, "params": kept})
