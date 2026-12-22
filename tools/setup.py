"""First-run guide for independent WAN probes on a wired Debian or Pi host."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass

from netpulse import config
from netpulse.router.profiles import PROFILES

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = Path("/etc/netpulse/config.toml")
IP = ipaddress.IPv4Address


@dataclass(frozen=True)
class Line:
    label: str
    address: str
    plan: int


@dataclass(frozen=True)
class Plan:
    profile: str
    interface: str
    management: str
    gateway: str
    lines: tuple[Line, Line]
    lan: bool = False

    def validate(self):
        if self.profile not in PROFILES or len(self.lines) != 2:
            raise ValueError("Select one router profile and two lines")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}", self.interface):
            raise ValueError("Enter a valid Linux interface name")
        if "/" not in self.management:
            raise ValueError("Include the network prefix on the host address")
        host = ipaddress.IPv4Interface(self.management)
        net = host.network
        addresses = [host.ip, IP(self.gateway), *(IP(line.address) for line in self.lines)]
        if len(set(addresses)) != 4:
            raise ValueError("The host, gateway and both probe addresses must all be different")
        for address in addresses:
            if (address not in net or address in (net.network_address, net.broadcast_address)
                    or address.is_loopback or address.is_link_local or address.is_multicast
                    or address.is_unspecified or address.is_reserved):
                raise ValueError("Use four usable IPv4 addresses on the same LAN")
        for line in self.lines:
            if not 0 <= line.plan <= 1000000:
                raise ValueError("Plan speeds must be 0 to 1000000 Mbps")
            if not 1 <= len(line.label.strip()) <= 40 or not line.label.isprintable():
                raise ValueError("Use a short, printable line name")
        if self.lines[0].label.casefold() == self.lines[1].label.casefold():
            raise ValueError("Choose different line names")


def render(plan):
    """Keep the full documented template and validate what the service will read."""
    plan.validate()
    updates = {
        "general": {"mode": "monitor", "preferred_wan": "WAN1"},
        "router": {"profile": plan.profile, "host": plan.gateway},
        "web": {"host": "0.0.0.0" if plan.lan else "127.0.0.1"},
    }
    for i, line in enumerate(plan.lines, 1):
        updates[f"wan{i}"] = {"label": line.label, "source_ip": line.address, "plan_mbps": line.plan}
    result, section, index = [], "", 0
    for row in (ROOT / "config.example.toml").read_text(encoding="utf-8").splitlines():
        if row == "[[wan]]":
            index += 1
            section = f"wan{index}"
        elif row.startswith("["):
            section = row.strip("[]")
        key = row.partition("=")[0].strip()
        if key in updates.get(section, {}):
            row = f"{key} = {json.dumps(updates[section].pop(key), ensure_ascii=False)}"
        result.append(row)
    body = "\n".join(result) + "\n"
    cfg = config.parse(tomllib.loads(body))
    r = cfg.router
    if any(updates.values()) or cfg.warnings or cfg.mode != "monitor" or any((
            r.enabled, r.controls_enabled, r.internet_controls_enabled, r.strict_wan_controls_enabled,
            r.traffic_usage_enabled, r.syslog_enabled, r.presence_probes_enabled,
            cfg.telegram.enabled, cfg.telegram.bot_token, cfg.telegram.chat_id,
            cfg.speedtest.schedule_enabled, cfg.backup.enabled)):
        raise ValueError("Unexpected configuration template. Use a clean release.")
    return body


def ask(label, default=""):
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(label + suffix + " > ").strip() or default
        if value:
            return value


def yes(label):
    return ask(label + " (y/N)", "n").lower() in ("y", "yes")


def command(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=20).stdout.strip()


def addresses():
    return {dev["ifname"]: [f"{ip['local']}/{ip['prefixlen']}" for ip in dev["addr_info"]
                             if ip.get("scope") == "global"]
            for dev in json.loads(command("ip", "-j", "-4", "addr", "show"))}


def defaults():
    if sys.platform != "linux" or not shutil.which("ip"):
        return "", "", ""
    routes = json.loads(command("ip", "-j", "-4", "route", "show", "default"))
    if len(routes) != 1:
        return "", "", ""
    dev = routes[0].get("dev", "")
    ips = addresses().get(dev, [])
    return dev, ips[0] if len(ips) == 1 else "", routes[0].get("gateway", "")


def choices():
    for i, (key, profile) in enumerate(PROFILES.items(), 1):
        print(f"  {i}. {profile.name} [{key}]")


def interview(profile=None):
    if not profile:
        choices()
        while True:
            value = ask("Router number or name", "1").lower()
            if value in PROFILES:
                profile = value
                break
            if value in map(str, range(1, len(PROFILES)+1)):
                profile = list(PROFILES)[int(value)-1]
                break
            print("Choose a listed number or profile ID.")
    dev, host, gateway = defaults()
    dev = ask("Wired interface", dev)
    host = ask("Host IPv4 address with prefix (for example 192.0.2.2/24)", host)
    gateway = ask("Router LAN IPv4 address", gateway)
    print("Use two unused addresses outside DHCP. Check reservations and static devices first.")
    lines = []
    for i, name in enumerate(("Primary", "Secondary"), 1):
        label = ask(f"WAN{i} display name", name)
        address = ask(f"WAN{i} unused probe IPv4")
        while True:
            value = ask("Subscribed download Mbps (0 if unknown)", "0")
            if re.fullmatch("[0-9]{1,7}", value) and int(value) <= 1000000:
                break
            print("Enter a whole number from 0 to 1000000.")
        lines.append(Line(label, address, int(value)))
    print("Localhost is safest. LAN mode serves password-protected HTTP on every IPv4 interface.")
    lan = yes("Allow access from a trusted, firewalled home LAN")
    return Plan(profile, dev, host, gateway, tuple(lines), lan)


def describe(plan):
    p = PROFILES[plan.profile]
    print(f"\n{p.name} • Monitor only • {plan.interface} • {plan.management}")
    print("Dashboard on " + ("all IPv4 interfaces" if plan.lan else "localhost") + ", port 8080")
    print("In the router, keep local traffic local. For Internet traffic apply these rules only.")
    for i, line in enumerate(plan.lines, 1):
        print(f"  {line.address}/32 -> WAN{i} only ({line.label})")
    print(p.instructions)
    if p.manual:
        print("Vendor guide", p.manual)
    print("The installer never edits your router. Basic monitoring requires no account or cloud subscription.")
    print("Configure the two rules yourself. Never route the entire host or LAN this way.")


def verify_paths(lines):
    """Require two consistent, different public IPv4 exits. Do not log the addresses."""
    previous = None
    for _ in range(2):
        exits = []
        for line in lines:
            value = command("curl", "-q", "-4", "--fail", "--silent", "--noproxy", "*",
                            "--max-time", "10", "--interface", line.address, "https://api.ipify.org")
            try:
                address = IP(value)
            except ValueError:
                raise ValueError("Unexpected egress check response") from None
            if not address.is_global or address.is_multicast:
                raise ValueError("No public IPv4 exit was confirmed")
            exits.append(address)
        if exits[0] == exits[1] or previous is not None and exits != previous:
            raise ValueError("Shared or changing exits. Check source rules, NAT and fallback before installing.")
        previous = exits


def missing_aliases(plan, inventory):
    selected = inventory.get(plan.interface, [])
    if plan.management not in selected:
        raise ValueError("The selected management address and prefix are not active on that interface")
    needed = []
    for line in plan.lines:
        owners = [dev for dev, values in inventory.items()
                  if any(ip.partition("/")[0] == line.address for ip in values)]
        if not owners:
            needed.append(line.address)
        elif owners != [plan.interface]:
            raise ValueError("A probe address belongs to another interface")
    return needed


def configure_aliases(plan, missing):
    """Add only missing aliases to one existing NetworkManager connection."""
    if not missing:
        return
    if not shutil.which("nmcli"):
        raise ValueError("Configure the two persistent probe addresses with your network manager, then rerun.")
    dev = plan.interface
    uuid = command("nmcli", "-g", "GENERAL.CON-UUID", "device", "show", dev)
    if not re.fullmatch(r"[A-Fa-f0-9-]{36}", uuid):
        raise ValueError("No active NetworkManager connection. Configure the aliases manually.")
    current = command("nmcli", "-g", "ipv4.addresses", "connection", "show", "uuid", uuid)
    prefix = ipaddress.IPv4Interface(plan.management).network.prefixlen
    for ip in missing:
        if re.search(r"(?<![0-9.])" + re.escape(ip) + "/", current):
            raise ValueError("An alias is saved but inactive. Check NetworkManager before continuing.")
        command("arping", "-D", "-c", "2", "-w", "4", "-I", dev, ip)
    values = [f"{ip}/{prefix}" for ip in missing]
    print("Add persistent addresses", ", ".join(values), "on", dev)
    print("Reapplying the connection may affect SSH. Keep console access available.")
    if not yes("Apply these host aliases with NetworkManager"):
        raise ValueError("No aliases applied. Add them manually and rerun.")
    if (command("nmcli", "-g", "GENERAL.CON-UUID", "device", "show", dev) != uuid
            or missing_aliases(plan, addresses()) != missing):
        raise ValueError("Active connection or addresses changed. Restart setup.")

    def modify(action):
        command("nmcli", "connection", "modify", "uuid", uuid,
                *(arg for value in values for arg in (action, value)))
        command("nmcli", "device", "reapply", dev)

    try:
        modify("+ipv4.addresses")
        if missing_aliases(plan, addresses()):
            raise ValueError("NetworkManager did not apply the requested addresses")
    except (Exception, KeyboardInterrupt):
        print("Alias setup failed. Attempting to remove only the newly requested aliases.")
        modify("-ipv4.addresses")
        raise
    print("Persistent aliases saved. They stay configured if later checks fail.")
    print("To remove just these aliases, run as root")
    print("nmcli connection modify uuid", uuid, *("-ipv4.addresses " + ip for ip in values))
    print("nmcli device reapply", dev)


def install(plan, body):
    print("\nRequires Debian or Pi OS with systemd. Installs missing packages, checks for address")
    print("conflicts and makes four direct HTTPS requests to ipify, which sees both public IPs.")
    if not yes("Have you checked the addresses, configured the rules and approved these checks"):
        return
    missing = missing_aliases(plan, addresses())
    packages = {"ping": "iputils-ping", "curl": "curl", "traceroute": "traceroute"}
    if missing:
        packages["arping"] = "iputils-arping"
    needed = [pkg for name, pkg in packages.items() if not shutil.which(name)]
    if needed:
        print("Installing", ", ".join(needed))
        subprocess.run(["apt-get", "update"], check=True)
        subprocess.run(["apt-get", "install", "-y", "--no-install-recommends", *needed], check=True)
    configure_aliases(plan, missing)
    verify_paths(plan.lines)
    print("Two distinct IPv4 exits observed twice. Check line order and failover behavior separately.")
    if not yes("Install and start WANCompass with these settings"):
        return
    if INSTALLED.exists() or INSTALLED.is_symlink():
        raise ValueError("Settings already exist. Use the upgrade guide.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "config.toml"
        private_write(path, body)
        subprocess.run(["bash", "scripts/install.sh"], cwd=ROOT, check=True,
                       env={**os.environ, "NETPULSE_CONFIG_SOURCE": str(path),
                            "NETPULSE_LIVE": "0", "SKIP_TESTS": "0"})
    if plan.profile == "er605" and yes("Connect the optional read-only ER605 client with your own login"):
        subprocess.run([sys.executable, "-m", "tools.router_setup"], cwd=ROOT, check=True)
    if yes("Connect your own Telegram bot and private chat"):
        subprocess.run([sys.executable, "-m", "tools.telegram_setup"], cwd=ROOT, check=True)
    if not plan.lan:
        print("For remote viewing use ssh -NT -L 8080:127.0.0.1:8080 USER@MONITOR")
    print("Open http://" + (plan.management.split("/")[0] if plan.lan else "127.0.0.1") + ":8080/")


def private_write(path, body):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--list-routers", action="store_true")
    parser.add_argument("--plan", action="store_true", help="Preview without packages, probes or service changes")
    parser.add_argument("--output", type=Path, help="Save a new private config outside the repository with --plan")
    args = parser.parse_args(argv)
    if args.list_routers:
        choices()
        return 0
    if args.output and (not args.plan or args.output.resolve().is_relative_to(ROOT)):
        parser.error("Use --plan with a new output path outside the checkout")
    if not args.plan:
        if sys.platform != "linux" or os.geteuid() != 0 or not Path("/run/systemd/system").is_dir():
            parser.error("Use sudo on a Debian systemd host, or preview anywhere with --plan")
        if INSTALLED.exists() or INSTALLED.is_symlink():
            parser.error("Existing installation preserved. Follow docs/SETUP.md for upgrades.")
        if not shutil.which("ip") or not shutil.which("apt-get"):
            parser.error("Install iproute2 on a Debian host or use --plan")
    try:
        plan = interview(args.profile)
        body = render(plan)
        describe(plan)
        if args.plan:
            if args.output:
                private_write(args.output, body)
            print("Preview complete. No network checks or service changes.")
        else:
            install(plan, body)
    except (EOFError, KeyboardInterrupt):
        print("\nSetup cancelled. Review any completed steps above.")
        return 1
    except subprocess.SubprocessError as error:
        print("Failed step:", error.cmd[0], "— check prerequisites, address conflicts or routing.", file=sys.stderr)
        return 1
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
