"""Fetch the pinned CPU base model and verify its published checksum."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


def prepare():
    root = Path(__file__).resolve().parent.parent / "models"
    spec = json.loads((root / "manifest.json").read_text())["base"]
    target = root / spec["filename"]
    url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{spec['filename']}"
    digest = hashlib.sha256()
    temporary = target.with_suffix(".part")
    with urlopen(url, timeout=120) as response, temporary.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != spec["sha256"]:
        raise ValueError("Base model checksum mismatch")
    temporary.replace(target)
    print(f"Verified {target.name}")


if __name__ == "__main__":
    prepare()
