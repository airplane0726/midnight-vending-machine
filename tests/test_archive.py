"""archive: 指定フォルダ（非公開）へ保存し、取り出して照合する。通信はせず、保存先を偽物に置き換えて確かめる。"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storyengine import cli, google_drive


class FakeStore:
    instances: list["FakeStore"] = []

    def __init__(self, config):
        self.folder_name = config["params"]["folder_name"]
        self.blobs: dict[str, bytes] = {}
        self.shared = False
        self.corrupt = False
        FakeStore.instances.append(self)

    def folder_id(self):
        return "FOLDER123"

    def upload(self, path, key):
        self.blobs[key] = Path(path).read_bytes()
        return f"gdrive://{key}"

    def download(self, uri, dest):
        data = self.blobs[uri[len("gdrive://"):]]
        Path(dest).write_bytes(data + (b"x" if self.corrupt else b""))
        return Path(dest)

    def share_public(self, uri):   # 呼ばれてはいけない
        self.shared = True
        raise AssertionError("公開リンクを作らない")


class TestArchive(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "work" / "media").mkdir(parents=True)
        self.a = self.tmp / "work" / "media" / "v.mp4"
        self.a.write_bytes(b"video-bytes")
        self.b = self.tmp / "work" / "records.json"
        self.b.write_text("{}")
        self.man = self.tmp / "man.json"
        FakeStore.instances.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_archive(self):
        with mock.patch.object(google_drive, "GoogleDriveStore", FakeStore):
            return cli.main(["archive", "--folder", "AIモデル", "--base", str(self.tmp / "work"),
                             "--manifest", str(self.man), str(self.a), str(self.b)])

    def test_saves_verifies_and_records_without_sharing(self):
        self.assertEqual(self.run_archive(), 0)
        m = json.loads(self.man.read_text())
        self.assertEqual((m["folder_name"], m["folder_id"]), ("AIモデル", "FOLDER123"))
        self.assertEqual([f["path"] for f in m["files"]], ["media/v.mp4", "records.json"])
        self.assertEqual(m["files"][0]["sha256"], hashlib.sha256(b"video-bytes").hexdigest())
        self.assertTrue(all(f["verified"] for f in m["files"]))
        self.assertFalse(FakeStore.instances[0].shared)

    def test_mismatch_stops_and_writes_no_manifest(self):
        orig = FakeStore.download

        def bad(self, uri, dest):
            self.corrupt = True
            return orig(self, uri, dest)
        with mock.patch.object(FakeStore, "download", bad):
            self.assertEqual(self.run_archive(), 1)
        self.assertFalse(self.man.exists())
