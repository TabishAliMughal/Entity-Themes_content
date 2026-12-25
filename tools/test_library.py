"""python -m unittest discover -s tools"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import library  # noqa: E402


def make(data, ident, day, kind="wallpaper"):
    rel = f"wallpapers/{ident}.webp"
    (data / rel).parent.mkdir(parents=True, exist_ok=True)
    (data / rel).write_bytes(ident.encode())
    return {"id": ident, "type": kind, "name": ident, "devices": ["phone"], "minAppVersion": "26.12.23", "source": "own",
            "license": "Proprietary", "addedAt": f"2026-01-{day:02d}", "asset": library.file_info(data, rel)}


class LibraryTest(unittest.TestCase):
    def setUp(self):
        base = os.environ.get("THEMES_CONTENT_TMP", "F:/TrashCache")
        self.tmp = tempfile.TemporaryDirectory(dir=base if Path(base).is_dir() else None)
        self.data = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, items):
        library.build_index(self.data, {"schema": 1, "catalogVersion": 1, "items": items, "sets": []})

    def test_rotation_removes_the_oldest_and_keeps_the_floor(self):
        self.write([make(self.data, f"wallpaper.w{n}", n) for n in range(1, 9)])
        added = ["wallpaper.w7", "wallpaper.w8"]
        self.assertEqual(library.rotate(self.data, added), ["wallpaper.w1", "wallpaper.w2"])
        self.assertFalse((self.data / "wallpapers/wallpaper.w1.webp").exists())
        # 6 left: only one more may go, whatever was added
        self.assertEqual(library.rotate(self.data, added + ["x", "y"]), ["wallpaper.w3"])
        self.assertEqual(library.validate(self.data), [])

    def test_sets_are_repaired_or_dropped(self):
        library.write_json(self.data / "sets/a.json", {"id": "set.a", "name": "A", "members": ["wallpaper.w1", "wallpaper.w7", "wallpaper.w8"]})
        library.write_json(self.data / "sets/b.json", {"id": "set.b", "name": "B", "members": ["wallpaper.w1", "wallpaper.w8"]})
        self.write([make(self.data, f"wallpaper.w{n}", n) for n in range(1, 9)])
        library.rotate(self.data, ["wallpaper.w8"])
        index = library.load_index(self.data)
        self.assertEqual([s["members"] for s in index["sets"]], [["wallpaper.w7", "wallpaper.w8"]])
        self.assertEqual(library.validate(self.data), [])

    def test_tampering_and_traversal_fail_validation(self):
        item = make(self.data, "wallpaper.w1", 1)
        self.write([item])
        (self.data / "wallpapers/wallpaper.w1.webp").write_bytes(b"changed")
        self.assertIn("hash or size mismatch", library.validate(self.data)[0])
        self.write([{**item, "asset": {**item["asset"], "url": "../x"}}])
        self.assertIn("unsafe", library.validate(self.data)[0])


if __name__ == "__main__":
    unittest.main()
