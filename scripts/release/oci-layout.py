#!/usr/bin/env python3
"""Move release images between a build registry and OCI layouts without changing a byte.

pull:  copy one single-platform image from a plain-HTTP registry into an OCI layout.
merge: join single-platform layouts into one layout whose tag points at a multi-arch index.

Every blob is checked against its sha256 digest, so the digests preflight checked are
the digests that reach the public registry.
"""

import hashlib
import json
import shutil
import sys
import urllib.request
from pathlib import Path

OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
OCI_INDEX = "application/vnd.oci.image.index.v1+json"


def digest_of(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def fetch(url: str, accept: str | None = None) -> tuple[bytes, dict]:
    request = urllib.request.Request(url, headers={"Accept": accept} if accept else {})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read(), dict(response.headers)


def write_blob(layout: Path, data: bytes, expected: str | None = None) -> str:
    digest = digest_of(data)
    if expected is not None and digest != expected:
        raise SystemExit(f"digest mismatch: expected {expected}, got {digest}")
    path = layout / "blobs" / "sha256" / digest.removeprefix("sha256:")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return digest


def write_index(layout: Path, descriptor: dict) -> None:
    (layout / "oci-layout").write_text(json.dumps({"imageLayoutVersion": "1.0.0"}))
    (layout / "index.json").write_text(
        json.dumps({"schemaVersion": 2, "mediaType": OCI_INDEX, "manifests": [descriptor]})
    )


def pull(registry: str, repository: str, reference: str, out: str) -> None:
    layout = Path(out)
    if layout.exists():
        raise SystemExit(f"{layout} already exists")
    base = f"http://{registry}/v2/{repository}"
    manifest, headers = fetch(f"{base}/manifests/{reference}", OCI_MANIFEST)
    parsed = json.loads(manifest)
    if parsed.get("mediaType") != OCI_MANIFEST:
        raise SystemExit(f"expected a single-platform OCI manifest, got {parsed.get('mediaType')}")
    digest = write_blob(layout, manifest, headers.get("Docker-Content-Digest"))

    config_digest = parsed["config"]["digest"]
    config, _ = fetch(f"{base}/blobs/{config_digest}")
    write_blob(layout, config, config_digest)
    for layer in parsed["layers"]:
        blob, _ = fetch(f"{base}/blobs/{layer['digest']}")
        write_blob(layout, blob, layer["digest"])

    image = json.loads(config)
    platform = {"architecture": image["architecture"], "os": image["os"]}
    if image.get("variant"):
        platform["variant"] = image["variant"]
    write_index(
        layout,
        {"mediaType": OCI_MANIFEST, "digest": digest, "size": len(manifest), "platform": platform},
    )
    print(digest)


def merge(out: str, tag: str, *inputs: str) -> None:
    layout = Path(out)
    if layout.exists():
        raise SystemExit(f"{layout} already exists")
    descriptors = []
    for source in map(Path, inputs):
        for blob in (source / "blobs" / "sha256").iterdir():
            write_blob(layout, blob.read_bytes(), "sha256:" + blob.name)
        (descriptor,) = json.loads((source / "index.json").read_text())["manifests"]
        if "platform" not in descriptor:
            raise SystemExit(f"{source} has no platform in its index")
        descriptors.append(descriptor)

    platforms = [json.dumps(d["platform"], sort_keys=True) for d in descriptors]
    if len(set(platforms)) != len(platforms):
        raise SystemExit("two inputs have the same platform")
    descriptors.sort(key=lambda d: (d["platform"]["os"], d["platform"]["architecture"]))

    index = json.dumps(
        {"schemaVersion": 2, "mediaType": OCI_INDEX, "manifests": descriptors},
        separators=(",", ":"),
    ).encode()
    digest = write_blob(layout, index)
    write_index(
        layout,
        {
            "mediaType": OCI_INDEX,
            "digest": digest,
            "size": len(index),
            "annotations": {"org.opencontainers.image.ref.name": tag},
        },
    )
    print(digest)


def main() -> None:
    commands = {"pull": (pull, 4), "merge": (merge, None)}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: oci-layout.py pull REGISTRY REPOSITORY REFERENCE OUT\n"
            "       oci-layout.py merge OUT TAG LAYOUT..."
        )
    command, arity = commands[sys.argv[1]]
    args = sys.argv[2:]
    if (arity is not None and len(args) != arity) or (arity is None and len(args) < 3):
        raise SystemExit(f"wrong number of arguments for {sys.argv[1]}")
    command(*args)


if __name__ == "__main__":
    main()
