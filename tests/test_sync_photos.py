import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "sync_photos.py"
spec = importlib.util.spec_from_file_location("sync_photos", MODULE)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class Storage:
    def __init__(self, objects):
        self.objects = objects.copy()
        self.writes = []

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, **kwargs):
        yield {"Contents": [{"Key": k, "Size": len(v),
                              "ETag": '"' + hashlib.md5(v).hexdigest() + '"'}
                             for k, v in self.objects.items()]}

    def put_object(self, **kwargs):
        data = kwargs["Body"].read()
        self.objects[kwargs["Key"]] = data
        self.writes.append(("put", kwargs["Key"]))
        assert kwargs["StorageClass"] == "STANDARD"

    def delete_object(self, **kwargs):
        del self.objects[kwargs["Key"]]
        self.writes.append(("delete", kwargs["Key"]))


class SyncTests(unittest.TestCase):
    def test_gallery_filter(self):
        for key in ("2018/photo/1.jpg", "2012/Photos/1.JPG", "2024/Previews/1.jpg", "2024/Everyone.jpg"):
            self.assertTrue(sync.gallery(key), key)
        for key in ("2018/Photos.pdf", "2024/previews-notes/file", "2024/index.html"):
            self.assertFalse(sync.gallery(key), key)

    def test_reconcile_uploads_changes_and_deletes_only_gallery(self):
        old_static = sync.STATIC
        with tempfile.TemporaryDirectory() as directory:
            sync.STATIC = Path(directory)
            self.addCleanup(setattr, sync, "STATIC", old_static)
            for name, data in {"2012/Photos/same.jpg": b"same", "2012/Photos/changed.jpg": b"new", "2018/photo/new.jpg": b"new"}.items():
                path = sync.STATIC / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            storage = Storage({"2012/Photos/same.jpg": b"same", "2012/Photos/changed.jpg": b"old", "2012/Photos/deleted.jpg": b"gone", "unrelated.txt": b"keep"})
            sync.reconcile(storage)
            self.assertEqual(set(storage.writes), {("put", "2012/Photos/changed.jpg"), ("put", "2018/photo/new.jpg"), ("delete", "2012/Photos/deleted.jpg")})
            self.assertEqual(storage.objects["unrelated.txt"], b"keep")

    def test_empty_local_gallery_cannot_delete_remote(self):
        old_static = sync.STATIC
        with tempfile.TemporaryDirectory() as directory:
            sync.STATIC = Path(directory)
            self.addCleanup(setattr, sync, "STATIC", old_static)
            storage = Storage({"2012/Photos/1.jpg": b"photo"})
            with self.assertRaises(ValueError):
                sync.reconcile(storage)
            self.assertEqual(storage.writes, [])

    def test_delta_uploads_and_deletes_only_selected_changes(self):
        old_static = sync.STATIC
        with tempfile.TemporaryDirectory() as directory:
            sync.STATIC = Path(directory)
            self.addCleanup(setattr, sync, "STATIC", old_static)
            path = sync.STATIC / "2018/photo/new name.jpg"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"new")
            storage = Storage({"2012/Photos/old.JPG": b"old"})
            sync.delta(storage, [("A", "2018/photo/new name.jpg"), ("D", "2012/Photos/old.JPG")])
            self.assertEqual(storage.objects, {"2018/photo/new name.jpg": b"new"})

    def test_non_md5_etag_downloads_for_comparison(self):
        class Client:
            def get_object(self, **kwargs):
                return {"Body": io.BytesIO(b"photo")}
        self.assertEqual(sync.remote_digest(Client(), {"Key": "a", "ETag": '"multipart-2"'}), hashlib.md5(b"photo").hexdigest())


if __name__ == "__main__":
    unittest.main()
