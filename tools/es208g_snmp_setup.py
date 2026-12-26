"""Store an owner-supplied, read-only ES208G SNMPv2c community privately."""
from __future__ import annotations

import argparse
import getpass
import ipaddress
import json
import os
import shutil
import tempfile
from pathlib import Path

SETTINGS = Path("/etc/netpulse/es208g-snmp.json")
COMMUNITY_DIR = Path("/etc/netpulse/es208g-snmp")
COMMUNITY_FILE = COMMUNITY_DIR / "snmp.conf"


def _atomic_write(path: Path, content: str, mode: int, uid: int, gid: int) -> None:
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(name, mode)
        os.chown(name, uid, gid)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", action="store_true", help="show requirements without writing files")
    args = parser.parse_args()
    if args.plan:
        print("Read-only ES208G collector prerequisites:")
        print("1. Verify the switch hardware revision and firmware support SNMPv1/v2c.")
        print("2. Configure read-only SNMP access on the switch and restrict its trusted host to this Pi.")
        if shutil.which("snmpwalk"):
            print("3. Net-SNMP tools are already installed on this host.")
        else:
            print("3. Install Net-SNMP tools (Debian package: snmp), then rerun without --plan.")
        print("This command does not change switch settings or router rules.")
        return 0
    if os.geteuid() != 0:
        raise SystemExit("Run this local setup with sudo; the community is entered privately in this terminal.")
    try:
        import grp
        import pwd
    except ImportError as exc:
        raise SystemExit("This setup runs on Linux after NetPulse is installed.") from exc
    try:
        group = grp.getgrnam("netpulse")
        pwd.getpwnam("netpulse")
    except KeyError as exc:
        raise SystemExit("NetPulse must be installed before configuring switch SNMP.") from exc
    host_text = input("ES208G private IPv4 address: ").strip()
    try:
        host = ipaddress.ip_address(host_text)
    except ValueError as exc:
        raise SystemExit("Enter the switch's IPv4 address.") from exc
    if host.version != 4 or not host.is_private or host.is_loopback or host.is_link_local:
        raise SystemExit("The switch address must be a private LAN IPv4 address.")
    community = getpass.getpass("SNMP read-only community (hidden): ")
    if not community or any(char in community for char in "\r\n\x00"):
        raise SystemExit("The community must be non-empty and single-line.")
    again = getpass.getpass("Confirm community (hidden): ")
    if community != again:
        raise SystemExit("The communities did not match; no settings were written.")
    escaped = community.replace("\\", "\\\\").replace('"', '\\"')
    if COMMUNITY_DIR.is_symlink() or SETTINGS.is_symlink() or COMMUNITY_FILE.is_symlink():
        raise SystemExit("Refusing symlinked SNMP settings paths; no settings were written.")
    COMMUNITY_DIR.mkdir(mode=0o750, parents=True, exist_ok=True)
    os.chown(COMMUNITY_DIR, 0, group.gr_gid)
    os.chmod(COMMUNITY_DIR, 0o750)
    _atomic_write(COMMUNITY_FILE, f'defCommunity "{escaped}"\n', 0o640, 0, group.gr_gid)
    _atomic_write(SETTINGS, json.dumps({"host": str(host)}, separators=(",", ":")) + "\n",
                  0o640, 0, group.gr_gid)
    print("Private SNMP settings saved for NetPulse. The switch has not been changed.")
    print("Restart netpulse.service after confirming SNMP is enabled and read-only on the switch.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
