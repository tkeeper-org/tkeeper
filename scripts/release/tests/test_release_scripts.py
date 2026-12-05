import hashlib
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

RELEASE = Path(__file__).resolve().parent.parent
CHECK_EDITION = RELEASE / "check-edition.py"
OCI_LAYOUT = RELEASE / "oci-layout.py"
OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
OCI_INDEX = "application/vnd.oci.image.index.v1+json"
EDITION = "keeper-test"
MODULES = ["tkeeper", "tkeeper.platform_ecc"]


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True, timeout=60)


def digest_of(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class CheckEditionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp())
        self.editions = self.directory / "editions.json"
        self.editions.write_text(json.dumps([{"image": EDITION, "modules": MODULES}]))

    def jar(self, modules, manifest_profile="production", inventory_profile="production") -> Path:
        path = self.directory / "tkeeper.jar"
        with zipfile.ZipFile(path, "w") as jar:
            jar.writestr("META-INF/MANIFEST.MF", f"Manifest-Version: 1.0\nTKeeper-Profile: {manifest_profile}\n")
            jar.writestr("META-INF/tkeeper/service-inventory.json",
                         json.dumps({"profile": inventory_profile, "modules": modules}))
        return path

    def check(self, jar: Path, image: str = EDITION) -> subprocess.CompletedProcess:
        return run(CHECK_EDITION, str(self.editions), image, str(jar))

    def test_exact_modules_pass_and_foreign_modules_are_ignored(self) -> None:
        result = self.check(self.jar(MODULES + ["helidon.webserver"]))

        self.assertEqual(0, result.returncode, result.stderr)

    def test_missing_module_fails(self) -> None:
        result = self.check(self.jar(MODULES[:1]))

        self.assertNotEqual(0, result.returncode)
        self.assertIn("missing modules ['tkeeper.platform_ecc']", result.stderr)

    def test_extra_module_fails(self) -> None:
        for module in ("tkeeper.features.recovery", "tkeeper.features.auth_dev", "tkeeper.features.dry_run"):
            with self.subTest(module=module):
                result = self.check(self.jar(MODULES + [module]))

                self.assertNotEqual(0, result.returncode)
                self.assertIn(f"unexpected modules ['{module}']", result.stderr)

    def test_non_production_profiles_fail(self) -> None:
        for jar in (self.jar(MODULES, manifest_profile="dev"), self.jar(MODULES, inventory_profile="dev")):
            with self.subTest(jar=jar):
                self.assertNotEqual(0, self.check(jar).returncode)

    def test_unknown_edition_fails(self) -> None:
        result = self.check(self.jar(MODULES), image="keeper-unknown")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("unknown edition", result.stderr)


class Registry:
    def __init__(self, blobs: dict, manifests: dict, digest_header: dict) -> None:
        handler = self.handler(blobs, manifests, digest_header)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @staticmethod
    def handler(blobs: dict, manifests: dict, digest_header: dict):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                name = self.path.rsplit("/", 1)[-1]
                body = manifests.get(name) if "/manifests/" in self.path else blobs.get(name)
                if body is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                if name in digest_header:
                    self.send_header("Docker-Content-Digest", digest_header[name])
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:
                pass

        return Handler

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self) -> "Registry":
        self.thread.start()
        return self

    def __exit__(self, *args) -> None:
        self.server.shutdown()
        self.server.server_close()


class OciLayoutTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp())

    def image(self, architecture: str, layer: bytes = b"layer", media_type: str = OCI_MANIFEST):
        config = json.dumps({"architecture": architecture, "os": "linux"}).encode()
        manifest = json.dumps({
            "schemaVersion": 2,
            "mediaType": media_type,
            "config": {"digest": digest_of(config), "size": len(config)},
            "layers": [{"digest": digest_of(layer), "size": len(layer)}],
        }).encode()
        return manifest, {digest_of(config): config, digest_of(layer): layer}

    def pull(self, registry: Registry, out: Path) -> subprocess.CompletedProcess:
        return run(OCI_LAYOUT, "pull", registry.address, "keeper-test", "candidate", str(out))

    def pulled(self, architecture: str) -> Path:
        manifest, blobs = self.image(architecture)
        out = self.directory / architecture
        with Registry(blobs, {"candidate": manifest}, {"candidate": digest_of(manifest)}) as registry:
            result = self.pull(registry, out)
        self.assertEqual(0, result.returncode, result.stderr)
        return out

    def test_pull_copies_every_blob_and_records_the_platform(self) -> None:
        manifest, blobs = self.image("amd64")
        out = self.directory / "layout"

        with Registry(blobs, {"candidate": manifest}, {"candidate": digest_of(manifest)}) as registry:
            result = self.pull(registry, out)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(digest_of(manifest), result.stdout.strip())
        (descriptor,) = json.loads((out / "index.json").read_text())["manifests"]
        self.assertEqual({"architecture": "amd64", "os": "linux"}, descriptor["platform"])
        for digest, data in blobs.items():
            self.assertEqual(data, (out / "blobs" / "sha256" / digest.removeprefix("sha256:")).read_bytes())

    def test_pull_rejects_a_layer_that_does_not_match_its_digest(self) -> None:
        manifest, blobs = self.image("amd64")
        tampered = {digest: data + b"!" if data == b"layer" else data for digest, data in blobs.items()}

        with Registry(tampered, {"candidate": manifest}, {"candidate": digest_of(manifest)}) as registry:
            result = self.pull(registry, self.directory / "layout")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("digest mismatch", result.stderr)

    def test_pull_rejects_a_manifest_that_does_not_match_the_registry_digest(self) -> None:
        manifest, blobs = self.image("amd64")

        with Registry(blobs, {"candidate": manifest}, {"candidate": digest_of(b"other")}) as registry:
            result = self.pull(registry, self.directory / "layout")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("digest mismatch", result.stderr)

    def test_pull_accepts_only_a_single_platform_oci_manifest(self) -> None:
        manifest, blobs = self.image("amd64", media_type=OCI_INDEX)

        with Registry(blobs, {"candidate": manifest}, {}) as registry:
            result = self.pull(registry, self.directory / "layout")

        self.assertNotEqual(0, result.returncode)
        self.assertIn("single-platform", result.stderr)

    def test_pull_refuses_an_existing_layout(self) -> None:
        out = self.directory / "layout"
        out.mkdir()
        manifest, blobs = self.image("amd64")

        with Registry(blobs, {"candidate": manifest}, {}) as registry:
            result = self.pull(registry, out)

        self.assertNotEqual(0, result.returncode)
        self.assertIn("already exists", result.stderr)

    def test_merge_builds_one_index_over_both_platforms(self) -> None:
        arm = self.pulled("arm64")
        amd = self.pulled("amd64")
        out = self.directory / "release"

        result = run(OCI_LAYOUT, "merge", str(out), "1.2.3", str(arm), str(amd))

        self.assertEqual(0, result.returncode, result.stderr)
        digest = result.stdout.strip()
        index_blob = (out / "blobs" / "sha256" / digest.removeprefix("sha256:")).read_bytes()
        self.assertEqual(digest, digest_of(index_blob))
        index = json.loads(index_blob)
        self.assertEqual(["amd64", "arm64"], [m["platform"]["architecture"] for m in index["manifests"]])
        (top,) = json.loads((out / "index.json").read_text())["manifests"]
        self.assertEqual(digest, top["digest"])
        self.assertEqual("1.2.3", top["annotations"]["org.opencontainers.image.ref.name"])

    def test_merge_rejects_a_tampered_blob(self) -> None:
        amd = self.pulled("amd64")
        arm = self.pulled("arm64")
        blob = next((arm / "blobs" / "sha256").iterdir())
        blob.write_bytes(blob.read_bytes() + b"!")

        result = run(OCI_LAYOUT, "merge", str(self.directory / "release"), "1.2.3", str(amd), str(arm))

        self.assertNotEqual(0, result.returncode)
        self.assertIn("digest mismatch", result.stderr)

    def test_merge_rejects_two_layouts_for_one_platform(self) -> None:
        first = self.pulled("amd64")
        second = self.directory / "again"
        manifest, blobs = self.image("amd64", layer=b"other layer")
        with Registry(blobs, {"candidate": manifest}, {}) as registry:
            self.assertEqual(0, self.pull(registry, second).returncode)

        result = run(OCI_LAYOUT, "merge", str(self.directory / "release"), "1.2.3", str(first), str(second))

        self.assertNotEqual(0, result.returncode)
        self.assertIn("same platform", result.stderr)


if __name__ == "__main__":
    unittest.main()
