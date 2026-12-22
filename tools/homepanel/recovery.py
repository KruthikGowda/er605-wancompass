"""Daily sealed recovery snapshots for a private, paired phone and Pi."""
from contextlib import closing
from pathlib import Path
import hashlib
import http.client
import json
import os
import sqlite3
import ssl
import subprocess
import tarfile
import tempfile
import time

ROOT = Path("/var/lib/netpulse")
CONFIG = Path("/etc/netpulse")
DEST = Path("/var/backups/wancompass-home")
CERT = CONFIG / "recovery.crt"


def seal(source, dest):
    subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER",
                    "-in", str(source), "-out", str(dest), str(CERT)], check=True, timeout=60)


def collector_files(directory):
    if directory is None:
        return
    root = Path(directory)
    if not root.is_absolute() or not root.is_dir() or root.resolve() != root:
        raise ValueError("Expected an absolute, non-symlink collector directory")
    for file in root.iterdir():
        if file.suffix in (".py", ".json", ".crt", ".sh") and not file.is_symlink() and file.is_file():
            yield file


def snapshot(directory, collector=None):
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        scratch = Path(temporary)
        copy = scratch / "netpulse.db"
        with closing(sqlite3.connect(f"file:{ROOT}/netpulse.db?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(copy)) as db:
            src.backup(db, pages=256)
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("Database verification failed")
        with tarfile.open(scratch/"archive.tgz", "w:gz", compresslevel=2) as tar:
            tar.add(copy, "netpulse.db")
            for name in ("config.toml","router.toml","web.auth","links.json","cloud.json","tablet","recovery.crt"):
                if (CONFIG/name).exists():
                    tar.add(CONFIG/name, "settings/"+name)
            for file in (Path("/etc/alloy/config.alloy"), Path("/etc/alloy/wancompass.token")):
                if file.is_file():
                    tar.add(file, "alloy/"+file.name)
            for file in collector_files(collector):
                tar.add(file, "collector/"+file.name)
        seal(scratch/"archive.tgz", scratch/"snapshot.cms")
        return (scratch/"snapshot.cms").read_bytes()


def save(name, body):
    target = DEST / (name + time.strftime("-%Y-%m-%d.cms"))
    tmp = target.with_suffix(".new")
    tmp.write_bytes(body)
    tmp.replace(target)
    for expired in sorted(DEST.glob(name+"-????-??-??.cms"))[:-7]:
        expired.unlink()


def main():
    os.umask(0o077)
    DEST.mkdir(mode=0o700, parents=True, exist_ok=True)
    settings = json.loads((CONFIG/"tablet/settings.json").read_text())
    phone = settings["phone"]
    body = snapshot(DEST, settings.get("collectorDirectory"))
    save("pi", body)
    checksum = hashlib.sha256(body).hexdigest()
    conn = http.client.HTTPSConnection(phone["host"], phone["port"], timeout=45,
                                       context=ssl.create_default_context(cafile=phone["certificate"]))
    try:
        conn.request("POST", "/v1/recovery", body, {"X-SHA256": checksum,
                     "Authorization": "Bearer "+settings["recoveryToken"]})
        response = conn.getresponse()
        data = response.read(10*1024*1024)
        if (response.status != 200 or response.getheader("X-Received") != checksum or len(data)<512
                or hashlib.sha256(data).hexdigest() != response.getheader("X-SHA256")):
            raise ValueError("Phone exchange failed")
        save("vivo", data)
        (DEST/"success").touch()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
