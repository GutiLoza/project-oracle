"""Stage one approved GGUF from the model manifest and verify the saved file."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class HTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise RuntimeError("Artifact redirect was not HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def stage_model(model, directory):
    filename = model["filename"]
    size = model["size_bytes"]
    checksum = model["sha256"]
    metadata_url = model["artifact_metadata_url"]
    download_url = model["download_url"]
    if Path(filename).name != filename or any(
        urlsplit(url).scheme != "https" for url in (metadata_url, download_url)
    ):
        raise ValueError("The model manifest must use a basename and HTTPS URLs.")
    opener = build_opener(ProxyHandler({}), HTTPSRedirects())
    with opener.open(metadata_url, timeout=20) as response:
        metadata = json.load(response)
    artifact = next(item for item in metadata["siblings"] if item["rfilename"] == filename)
    if (
        metadata["sha"] != model["artifact_revision"]
        or metadata["cardData"]["license"] != model["license"]
        or artifact["size"] != size
        or artifact["lfs"]["sha256"] != checksum
    ):
        raise RuntimeError("Published artifact metadata differs from the pinned manifest")
    print("Pinned model license, size, and publisher checksum verified.", flush=True)

    directory.mkdir(mode=0o700, exist_ok=True)
    target = directory / filename
    if target.exists():
        if target.stat().st_size != size or sha256(target) != checksum:
            raise RuntimeError("An existing target differs from the pinned file and was retained")
        print(f"Existing file verified, {size} bytes, SHA-256 {checksum}", flush=True)
        return
    if shutil.disk_usage(directory).free < size:
        raise RuntimeError("Insufficient space for the pinned model")

    started = time.monotonic()
    request = Request(download_url, headers={"Accept-Encoding": "identity"})
    with tempfile.NamedTemporaryFile(dir=directory, prefix=filename + ".", suffix=".part") as partial:
        with opener.open(request, timeout=45) as response:
            length = response.headers.get("Content-Length")
            if response.status != 200 or (length is not None and int(length) != size):
                raise RuntimeError("Unexpected artifact response status or size")
            written = 0
            progress = 512 * 1024**2
            next_report = progress
            while chunk := response.read(8 * 1024**2):
                written += len(chunk)
                if written > size:
                    raise RuntimeError("Received more bytes than the pinned size")
                partial.write(chunk)
                if written >= next_report:
                    print(f"Downloaded {written} of {size} bytes", flush=True)
                    next_report += progress
        partial.flush()
        os.fsync(partial.fileno())
        saved = Path(partial.name)
        if written != size or saved.stat().st_size != size or sha256(saved) != checksum:
            raise RuntimeError("Saved artifact failed size or SHA-256 verification")
        os.link(saved, target)
    print(f"Verified {filename}, {size} bytes, SHA-256 {checksum}, in {time.monotonic() - started:.1f} seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--filename", required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_bytes())
    matches = [model for model in manifest["models"] if model["filename"] == args.filename]
    if len(matches) != 1:
        parser.error("The manifest must contain exactly one entry for the requested filename.")
    os.umask(0o077)
    stage_model(matches[0], args.destination)
