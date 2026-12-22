"""Exercise the public launcher with disposable synthetic release archives and no network."""
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "install.sh"


@unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("sha256sum"),
                     "bootstrap shell integration requires Linux utilities")
class BootstrapTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "user home"
        self.home.mkdir()
        curl = self.home / "curl"
        curl.write_text("""#!/bin/bash
set -eu
while [[ $1 != -o ]]; do shift; done
echo "$3" >> "$HOME/requests"
case "$3" in
    */latest/download/SHA256SUMS) cp "$HOME/manifest" "$2" ;;
    */download/v1.2.3/wancompass-1.2.3.tar.gz) cp "$HOME/source.tar.gz" "$2" ;;
    *) exit 1 ;;
esac
""")
        curl.chmod(0o700)
        self.make_archive()

    def make_archive(self, extra=None):
        archive = self.home / "source.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for name in ("tools/setup.py", "scripts/install.sh", "config.example.toml"):
                content = b"raise RuntimeError('download-only must never execute code')"
                info = tarfile.TarInfo("wancompass-1.2.3/" + name)
                info.size = len(content)
                info.mode = 0o755 if name.endswith("sh") else 0o644
                tar.addfile(info, io.BytesIO(content))
            if extra:
                tar.addfile(extra)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.manifest = self.home / "manifest"
        self.manifest.write_text(f"{digest}  wancompass-1.2.3.tar.gz\n")

    def launch(self):
        env = dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}", HOME=str(self.home),
                   TMPDIR=str(self.home))
        return subprocess.run(["bash", str(SCRIPT), "--download-only"], env=env,
                              capture_output=True, text=True, timeout=15)

    def test_download_pins_tag_and_does_not_overwrite(self):
        for _ in range(2):
            result = self.launch()
            self.assertEqual(result.returncode, 0, result.stderr)
        folders = list(self.home.glob("wancompass-*"))
        self.assertEqual(len(folders), 2)
        for path in folders:
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
            self.assertTrue(os.access(path / "scripts/install.sh", os.X_OK))
            self.assertEqual((path / "tools/setup.py").stat().st_mode & 0o777, 0o644)
        self.assertFalse(list(self.home.glob("tmp.*")))

    def test_mismatch_missing_and_duplicate_manifest_stop_before_extraction(self):
        valid = self.manifest.read_text()
        for invalid in ("not a checksum", valid + valid, "0"*64 + valid[64:]):
            self.manifest.write_text(invalid)
            self.assertNotEqual(self.launch().returncode, 0)
        self.assertFalse(list(self.home.glob("wancompass-*")))

    def test_untrusted_paths_links_and_devices_are_never_extracted(self):
        for name, kind in (("wancompass-1.2.3/../escape", tarfile.REGTYPE),
                           ("/absolute", tarfile.REGTYPE), ("wrong/file", tarfile.REGTYPE),
                           ("wancompass-1.2.3/link", tarfile.SYMTYPE),
                           ("wancompass-1.2.3/fifo", tarfile.FIFOTYPE)):
            item = tarfile.TarInfo(name)
            item.type = kind
            self.make_archive(item)
            self.assertNotEqual(self.launch().returncode, 0)
            self.assertFalse(list(self.home.glob("wancompass-*")))
