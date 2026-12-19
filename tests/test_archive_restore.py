"""archive-restore: 目録どおりに取り出し、sha256 が一致したときだけ置く（通信は偽の保存先）。"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from storyengine import cli, google_drive


class FakeStore:
    def __init__(self, blobs):
        self.blobs, self.calls = blobs, []

    def download(self, uri, dest):
        self.calls.append(uri)
        if uri not in self.blobs:
            raise google_drive.DriveError("not found")
        Path(dest).write_bytes(self.blobs[uri])
        return Path(dest)


class ArchiveRestoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data = b"\x89PNG fake reference"
        self.man = self.tmp / "storage_manifest.json"
        self.man.write_text(json.dumps({"folder_name": "X", "files": [
            {"path": "references/ref.png", "bytes": len(self.data),
             "sha256": hashlib.sha256(self.data).hexdigest(), "uri": "gdrive://abc", "verified": True}]}))

    def run_cmd(self, store, paths=("references/ref.png",)):
        args = SimpleNamespace(manifest=str(self.man), base=str(self.tmp), paths=list(paths))
        return cli.cmd_archive_restore(None, args, store=store)

    def test_downloads_and_verifies(self):
        st = FakeStore({"gdrive://abc": self.data})
        self.assertEqual(self.run_cmd(st), 0)
        self.assertEqual((self.tmp / "references/ref.png").read_bytes(), self.data)

    def test_skips_when_present(self):
        (self.tmp / "references").mkdir()
        (self.tmp / "references/ref.png").write_bytes(self.data)
        st = FakeStore({})
        self.assertEqual(self.run_cmd(st), 0)
        self.assertEqual(st.calls, [])

    def test_mismatch_not_written(self):
        st = FakeStore({"gdrive://abc": b"other"})
        self.assertEqual(self.run_cmd(st), 1)
        self.assertFalse((self.tmp / "references/ref.png").exists())

    def test_unknown_path(self):
        self.assertEqual(self.run_cmd(FakeStore({}), paths=["nope.png"]), 2)


if __name__ == "__main__":
    unittest.main()
