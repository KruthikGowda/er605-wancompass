"""Render a self-contained Linux history stack outside the source checkout."""
import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import tempfile
import urllib.parse

from monitoring.provision import dashboard

ROOT = Path(__file__).resolve().parents[1]
PORTS = {"home": 9186, "vps": 19186}


def render(profile, output):
    port = PORTS[profile]
    dest = Path(output).expanduser().resolve()
    if dest.is_relative_to(ROOT) or dest.exists():
        raise ValueError("Choose a new directory outside the checkout")
    provisioning = ROOT / "monitoring/provisioning"
    source = (provisioning / "datasources/home.yml").read_text(encoding="utf-8")
    if source.count("http://history:9090") != 1:
        raise ValueError("Review the shared Grafana data source before rendering")
    files = {
        "compose.yml": (ROOT / "deploy/compose.yml").read_text(encoding="utf-8"),
        "home.json": json.dumps(dashboard(), indent=2),
        "provider.yml": (provisioning / "dashboards/home.yml").read_text(encoding="utf-8"),
        "datasource.yml": source.replace("http://history:9090", "http://127.0.0.1:9090"),
        "prometheus.yml": f"""global:
  scrape_interval: 30s
scrape_configs:
  - job_name: wancompass
    static_configs:
      - targets: ["127.0.0.1:{port}"]
""",
        ".env": f"WANCOMPASS_INITIAL_PASSWORD={secrets.token_urlsafe(32)}\n",
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        # Mount individual read-only files so container UIDs never need access to .env.
        folder = Path(tmp) / "bundle"
        folder.mkdir(mode=0o700)
        for name, content in files.items():
            path = folder / name
            path.write_text(content, encoding="utf-8", newline="\n")
            if os.name == "posix":
                path.chmod(0o600 if name == ".env" else 0o644)
        folder.rename(dest)


def read_json(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Unexpected HTTP status")
        return json.loads(response.read(65536))
    finally:
        conn.close()


def check():
    """Require a fresh export, a successful scrape and a working Grafana database."""
    health = read_json(3270, "/api/health")
    if health.get("database") != "ok":
        return False
    query = 'wc_monitor_export_ok{job="wancompass"} == 1 and up{job="wancompass"} == 1'
    result = read_json(9090, "/api/v1/query?" + urllib.parse.urlencode({"query": query}))
    return result.get("status") == "success" and len(result["data"]["result"]) == 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=[*PORTS, "check"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.profile == "check":
        if args.output:
            parser.error("check uses local services and takes no output directory")
        try:
            healthy = check()
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
            healthy = False
        print("Grafana and fresh metrics available" if healthy else "Check Grafana, Prometheus and the export path")
        return int(not healthy)
    if not args.output:
        parser.error("--output is required")
    try:
        render(args.profile, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print("Bundle ready. Keep .env private. Run docker compose config --quiet in the output directory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
