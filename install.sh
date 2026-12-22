#!/usr/bin/env bash
# WANCompass bootstrap. Everything up to the reviewed setup command runs as the caller.
# Keep the only invocation last so a truncated pipe cannot launch setup mid-download.
wancompass_bootstrap() (
    set -euo pipefail
    umask 077
    local releases=https://github.com/KruthikGowda/er605-wancompass/releases
    local mode="install" file version digest dir line
    case "$#" in
        0) ;;
        1) case "$1" in
            --plan) mode=plan ;;
            --download-only) mode=download ;;
            -h|--help) echo 'Usage: bash install.sh [--plan | --download-only]'; exit 0 ;;
            *) echo 'Unexpected option. Run bash install.sh --help.' >&2; exit 2 ;;
        esac ;;
        *) echo 'Expected at most one option.' >&2; exit 2 ;;
    esac
    for tool in curl python3 sha256sum mktemp; do
        command -v "$tool" >/dev/null || { echo "Install $tool first." >&2; exit 1; }
    done
    python3 -I -c 'import sys; sys.exit(sys.version_info < (3,11))' ||
        { echo 'Python 3.11 or newer is required.' >&2; exit 1; }
    if [[ $mode == install ]]; then
        [[ -d /run/systemd/system ]] && command -v apt-get >/dev/null && command -v ip >/dev/null ||
            { echo 'Use Debian or Raspberry Pi OS with systemd and iproute2. Try --plan for a preview.' >&2; exit 1; }
        if [[ -e /etc/netpulse/config.toml || -L /etc/netpulse/config.toml ]]; then
            echo 'Settings already exist. See the upgrade guide in docs/SETUP.md.' >&2
            exit 1
        fi
        if (( EUID != 0 )); then
            command -v sudo >/dev/null || { echo 'Install sudo or run the reviewed script as root.' >&2; exit 1; }
        fi
    fi
    if [[ $mode != download && ! -t 0 ]]; then
        # stdin may be the bootstrap download itself. Never take answers from the pipe.
        exec </dev/tty || { echo 'Open an interactive terminal or use --download-only.' >&2; exit 1; }
    fi
    download() {
        curl -q --proto '=https' --proto-redir '=https' -fsSL --retry 2 \
            --connect-timeout 12 --max-time 180 --max-filesize "$3" -o "$2" "$1"
    }
    local temp
    temp=$(mktemp -d)
    temp=$(cd -- "$temp" && pwd -P)
    trap 'rm -f -- "$temp/manifest" "$temp/source"; rmdir -- "$temp"' EXIT
    echo 'Looking up the latest WANCompass release on GitHub...'
    download "$releases/latest/download/SHA256SUMS" "$temp/manifest" 65536
    file=""
    while IFS= read -r line || [[ -n $line ]]; do
        if [[ $line =~ ^([a-f0-9]{64})[[:space:]]{2}(wancompass-([0-9]+\.[0-9]+\.[0-9]+)\.tar\.gz)$ ]]; then
            [[ -z $file ]] || { echo 'Ambiguous release manifest.' >&2; exit 1; }
            digest=${BASH_REMATCH[1]}
            file=${BASH_REMATCH[2]}
            version=${BASH_REMATCH[3]}
        fi
    done < "$temp/manifest"
    [[ -n $file ]] || { echo 'Release manifest has no recognized source archive.' >&2; exit 1; }
    echo "Downloading WANCompass $version..."
    download "$releases/download/v$version/$file" "$temp/source" 67108864
    [[ $(sha256sum < "$temp/source") == "$digest  -" ]] ||
        { echo 'SHA-256 mismatch. Setup stopped before extraction.' >&2; exit 1; }
    echo "Verified $file against the GitHub release checksum."
    dir=$(python3 -I - "$temp/source" "wancompass-$version" <<'PY'
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile
import tempfile

archive, prefix = sys.argv[1:]
home = Path.home().resolve()
with tarfile.open(archive, "r:gz") as package, tempfile.TemporaryDirectory(dir=home) as work:
    os.umask(0o022)  # The workspace stays private. Installed code must be readable by netpulse.
    root = Path(work) / prefix
    size = 0
    for i, member in enumerate(package):
        path = PurePosixPath(member.name)
        size += member.size
        if (i >= 5000 or size > 128 * 1024**2 or not path.parts or path.parts[0] != prefix
                or ".." in path.parts or not (member.isdir() or member.isreg())):
            raise SystemExit("Unsafe or unexpected release contents.")
        target = Path(work) / path
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            target.chmod(0o755 if member.mode & 0o111 else 0o644)
    for required in ("tools/setup.py", "scripts/install.sh", "config.example.toml"):
        if not (root / required).is_file():
            raise SystemExit("Incomplete source archive.")
    destination = Path(tempfile.mkdtemp(prefix=prefix+"-", dir=home))
    root.chmod(0o700)
    os.replace(root, destination)
    print(destination)
PY
    )
    echo "Source saved in $dir"
    cd -- "$dir"
    umask 022
    case "$mode" in
        download) echo 'Review the files, then run sudo python3 -m tools.setup from that directory.' ;;
        plan) python3 -m tools.setup --plan ;;
        install)
            echo 'Starting the first-run guide. The wizard asks before changing host networking or installing.'
            if (( EUID == 0 )); then python3 -m tools.setup
            else sudo python3 -m tools.setup
            fi ;;
    esac
)
wancompass_bootstrap "$@"
