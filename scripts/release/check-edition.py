#!/usr/bin/env python3
"""Check that a production jar holds exactly the TKeeper modules its edition declares.

usage: check-edition.py EDITIONS_JSON IMAGE JAR

The jar's service inventory lists every module baked into it at build time. A jar with
a missing or an extra module (a wrong selector, a new default feature) fails the release
before an image is built from it.
"""

import json
import sys
import zipfile

INVENTORY = "META-INF/tkeeper/service-inventory.json"
MANIFEST = "META-INF/MANIFEST.MF"


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: check-edition.py EDITIONS_JSON IMAGE JAR")
    editions_path, image, jar_path = sys.argv[1:]

    with open(editions_path, encoding="utf-8") as stream:
        editions = {edition["image"]: edition for edition in json.load(stream)}
    if image not in editions:
        raise SystemExit(f"unknown edition {image}")
    expected = set(editions[image]["modules"])

    with zipfile.ZipFile(jar_path) as jar:
        manifest = jar.read(MANIFEST).decode("utf-8")
        inventory = json.loads(jar.read(INVENTORY))

    profiles = [line.split(":", 1)[1].strip() for line in manifest.splitlines() if line.startswith("TKeeper-Profile:")]
    if profiles != ["production"]:
        raise SystemExit(f"{jar_path}: expected TKeeper-Profile production, got {profiles}")
    if inventory.get("profile") != "production":
        raise SystemExit(f"{jar_path}: inventory profile is {inventory.get('profile')}")

    actual = {module for module in inventory["modules"] if module.split(".")[0] == "tkeeper"}
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        raise SystemExit(f"{image}: missing modules {missing}, unexpected modules {extra}")

    print(f"{image}: {', '.join(sorted(actual))}")


if __name__ == "__main__":
    main()
