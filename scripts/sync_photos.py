#!/usr/bin/env python3
"""Sync the gallery paths excluded from the external-photo Hugo build."""
import base64
import hashlib
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
BUCKET = "bucket-lie-media"
GALLERY_DIRS = {"Photo", "photo", "Photos", "photos", "Previews", "previews"}


def gallery(key):
    parts = key.split("/")
    return bool(key) and (parts[-1] == "Everyone.jpg" or any(p in GALLERY_DIRS for p in parts[:-1]))


def digest_file(path):
    digest = hashlib.md5()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upload(client, key):
    path = STATIC / key
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Not a regular gallery file: {key}")
    md5 = digest_file(path)
    with path.open("rb") as body:
        client.put_object(Bucket=BUCKET, Key=key, Body=body,
                          ContentLength=path.stat().st_size,
                          ContentMD5=base64.b64encode(bytes.fromhex(md5)).decode(),
                          ContentType=mimetypes.guess_type(key)[0] or "application/octet-stream",
                          StorageClass="STANDARD")
    print(f"Uploaded {key}", flush=True)


def changes(before, after):
    if not re.fullmatch(r"[0-9a-f]{40}", before) or not re.fullmatch(r"[0-9a-f]{40}", after):
        raise ValueError("Expected full Git commit IDs")
    if before == "0" * 40:
        raise ValueError("No previous commit; run the manual reconciliation workflow")
    data = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", before, after, "--", "static/"], cwd=ROOT)
    fields = data.split(b"\0")
    for i in range(0, len(fields) - 1, 2):
        status = fields[i].decode("ascii")
        path = os.fsdecode(fields[i + 1])
        key = path.removeprefix("static/")
        if gallery(key):
            yield status, key


def delta(client, entries):
    for status, key in entries:
        if status == "D":
            client.delete_object(Bucket=BUCKET, Key=key)
            print(f"Deleted {key}", flush=True)
        elif status in ("A", "M", "T"):
            upload(client, key)
        else:
            raise ValueError(f"Unsupported Git change {status}: {key}")


def remote_digest(client, item):
    etag = item.get("ETag", "").strip('"')
    if re.fullmatch(r"[0-9a-fA-F]{32}", etag):
        return etag.lower()
    response = client.get_object(Bucket=BUCKET, Key=item["Key"])
    body = response["Body"]
    digest = hashlib.md5()
    try:
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            digest.update(chunk)
    finally:
        body.close()
    return digest.hexdigest()


def reconcile(client):
    local = {p.relative_to(STATIC).as_posix(): p for p in STATIC.rglob("*")
             if p.is_file() and gallery(p.relative_to(STATIC).as_posix())}
    if not local:
        raise ValueError("No local gallery files found; refusing reconciliation")
    remote = {}
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=BUCKET):
        for item in page.get("Contents", []):
            if gallery(item["Key"]):
                remote[item["Key"]] = item
    for key, path in sorted(local.items()):
        item = remote.get(key)
        if item is None or item["Size"] != path.stat().st_size or remote_digest(client, item) != digest_file(path):
            upload(client, key)
    for key in sorted(remote.keys() - local.keys()):
        client.delete_object(Bucket=BUCKET, Key=key)
        print(f"Deleted {key}", flush=True)
    print("Gallery reconciliation complete", flush=True)


def main():
    entries = None
    if len(sys.argv) == 4 and sys.argv[1] == "delta":
        entries = list(changes(sys.argv[2], sys.argv[3]))
        if not entries:
            print("No gallery changes")
            return
    elif sys.argv[1:] != ["reconcile"]:
        raise ValueError("Usage: sync_photos.py delta BEFORE AFTER | reconcile")
    if not all(os.environ.get(name) for name in ("CLOUDRU_TENANT_ID", "CLOUDRU_KEY_ID", "CLOUDRU_KEY_SECRET")):
        raise ValueError("Cloud.ru credentials are missing from Actions secrets")
    import boto3
    from botocore.config import Config
    client = boto3.client("s3", endpoint_url="https://s3.cloud.ru", region_name="ru-central-1",
        aws_access_key_id=f"{os.environ['CLOUDRU_TENANT_ID']}:{os.environ['CLOUDRU_KEY_ID']}",
        aws_secret_access_key=os.environ["CLOUDRU_KEY_SECRET"],
        config=Config(request_checksum_calculation="when_required", response_checksum_validation="when_required"))
    if entries is not None:
        delta(client, entries)
    else:
        reconcile(client)


if __name__ == "__main__":
    main()
