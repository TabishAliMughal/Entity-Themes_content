"""Content refresh. Dry run by default: everything happens on a copy under the temp folder.

    python tools/refresh.py generate                  candidates only, to look at
    python tools/refresh.py run [--candidates DIR]    package, rotate, validate on a copy (dry run)
    python tools/refresh.py run --local               same on data/ itself, no commit
    python tools/refresh.py run --publish             commit and push (needs THEMES_CONTENT_TOKEN)

Run by a person only. Never schedule it.
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import library  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(os.environ.get("THEMES_CONTENT_TMP", "F:/TrashCache/themes-content"))
TOKEN_ENV = "THEMES_CONTENT_TOKEN"
PAGES_INDEX = "https://tabishalimughal.github.io/Entity-Themes_content/data/index.json"
MIN_APP_VERSION = "26.12.23"
PER_RUN = 10
FOLDERS = {"wallpaper": "wallpapers", "tvWallpaper": "wallpapers", "liveWallpaper": "live", "iconPack": "icons"}
PREFIX = {"wallpaper": "wallpaper", "tvWallpaper": "tvwallpaper", "liveWallpaper": "live", "iconPack": "icons", "scene3d": "scene", "launcherPreset": "launcher"}


def add(data_dir, candidate, today):
    """Moves one reviewed candidate into the library. Returns its id and provenance."""
    meta = library.read_json(candidate / "candidate.json")
    kind, slug = meta["type"], meta["slug"]
    ident = f"{PREFIX[kind]}.{slug}"
    index = library.load_index(data_dir)
    if any(i["id"] == ident for i in index["items"]):
        raise ValueError(f"{ident} already exists (ids are never reused)")

    def place(source, rel):
        target = data_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate / source, target)
        return library.file_info(data_dir, rel)

    item = {"id": ident, "type": kind, "name": meta["name"], "devices": meta["devices"], "tags": meta.get("tags", []),
            "minAppVersion": MIN_APP_VERSION, "source": meta.get("source", "own"), "license": meta.get("license", "Proprietary"),
            "addedAt": today, "enabled": True, "params": meta.get("params", {}),
            "thumb": place("preview.webp", f"thumbs/{ident}.webp")}
    if kind == "launcherPreset":
        library.write_json(data_dir / "launchers" / f"{slug}.json", item)
    elif kind == "scene3d":
        for layer in meta["layers"]:
            place(layer["file"], f"3d/{slug}/{layer['file']}")
        library.write_json(data_dir / "3d" / slug / "scene.json", {"layers": meta["layers"]})
    else:
        source = next(candidate.glob("asset.*"))
        item["asset"] = place(source.name, f"{FOLDERS[kind]}/{ident}{source.suffix}")
    if kind != "launcherPreset":
        index["items"].append(item)
    library.build_index(data_dir, index)
    return ident, {"id": ident, "date": today, **meta.get("provenance", {})}


def apply(data_dir, candidates, today, rotate=True):
    added, rejected, notes = [], [], []
    for candidate in candidates:
        try:
            ident, note = add(data_dir, candidate, today)
            added.append(ident)
            notes.append(note)
        except (OSError, ValueError, KeyError, StopIteration) as error:
            rejected.append(f"{candidate.name}: {error}")
    removed = library.rotate(data_dir, added) if rotate else []
    index = library.load_index(data_dir)
    index["catalogVersion"] += 1
    library.build_index(data_dir, index)
    log = data_dir / "provenance.json"
    library.write_json(log, (library.read_json(log) if log.exists() else []) + notes)
    return {"added": added, "removed": removed, "rejected": rejected, "catalogVersion": index["catalogVersion"], "errors": library.validate(data_dir)}


def git(*args, env=None):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def push():
    # The helper reads the token from the environment, so it never appears in a command line, file or remote URL.
    helper = f'!f() {{ echo username=x-access-token; echo "password=${TOKEN_ENV}"; }}; f'
    git("-c", "credential.helper=", "-c", f"credential.helper={helper}", "push", env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def wait_for_pages(version, attempts=20):
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(f"{PAGES_INDEX}?v={version}", timeout=15) as response:
                if json.load(response).get("catalogVersion") == version:
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(30)
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["generate", "run"])
    parser.add_argument("--candidates", type=Path, help="reviewed candidate folder; rejected ones deleted")
    parser.add_argument("--count", type=int, default=PER_RUN)
    parser.add_argument("--seed", type=int, default=int(time.time()) % 100000)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--local", action="store_true")
    mode.add_argument("--publish", action="store_true")
    parser.add_argument("--no-rotate", action="store_true")
    parser.add_argument("--small", action="store_true", help="tiny art, for test fixtures")
    args = parser.parse_args(argv)

    if args.publish:  # preflight before anything is generated
        if not os.environ.get(TOKEN_ENV):
            parser.error(f"{TOKEN_ENV} is not set")
        if not args.candidates:
            parser.error("publish needs --candidates that you have looked at")
        if not (ROOT / ".git").exists() or git("status", "--porcelain"):
            parser.error("publish needs a clean git clone of the content repo")

    run = TMP / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder = args.candidates
    if not folder:
        import generate
        folder = run / "candidates"
        generate.generate(folder, min(args.count, PER_RUN), args.seed, args.small)
    if args.step == "generate":
        print(f"Look at every preview, delete the folders you reject, then run with --candidates {folder}")
        return 0

    data = ROOT / "data"
    if not (args.local or args.publish):
        data = run / "data"
        shutil.copytree(ROOT / "data", data) if (ROOT / "data").exists() else data.mkdir(parents=True)
    candidates = sorted(p for p in folder.iterdir() if (p / "candidate.json").is_file())[:PER_RUN]
    report = apply(data, candidates, datetime.date.today().isoformat(), rotate=not args.no_rotate)
    print(json.dumps({"mode": "publish" if args.publish else "local" if args.local else "dry run", "data": str(data), **report}, indent=1))
    if report["errors"]:
        print("Validation failed: nothing published.")
        return 1
    if args.publish:
        git("add", "data")
        git("commit", "-m", f"Content {report['catalogVersion']}: +{len(report['added'])} -{len(report['removed'])}")
        push()
        if not wait_for_pages(report["catalogVersion"]):
            print("Pushed, but Pages does not serve the new version yet. Check it; revert the commit to roll back.")
            return 1
        print("Published.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
