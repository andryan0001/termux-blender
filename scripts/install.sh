#!/usr/bin/env bash
# Download, SHA256-verify, and install Slim Blender 5.x (ARMv8.0-A -O3) on Termux.
set -euo pipefail

REPO="andryan0001/termux-blender"
VERSION="latest"
WITH_MESA=0
DRY_RUN=0
LOCAL_DIR=""

usage() {
    cat << 'EOF'
Usage: install.sh [options]
  --version <5.3.0|latest>   Blender release version to install (default: latest)
  --mesa                     Also install -O3 Mesa .deb from the release if present
  --repo <owner/name>        GitHub repository (default: andryan0001/termux-blender)
  --local-dir <dir>          Install from a local directory containing .deb + SHA256SUMS.txt
  --dry-run                  Download & verify checksums, print install command, do not run apt
  -h, --help                 Show this help
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --version) VERSION="$2"; shift 2 ;;
        --version=*) VERSION="${1#*=}"; shift ;;
        --repo) REPO="$2"; shift 2 ;;
        --repo=*) REPO="${1#*=}"; shift ;;
        --local-dir) LOCAL_DIR="$2"; shift 2 ;;
        --local-dir=*) LOCAL_DIR="${1#*=}"; shift ;;
        --mesa) WITH_MESA=1; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if [ -n "$LOCAL_DIR" ]; then
    SRC_DIR="$(cd "$LOCAL_DIR" && pwd)"
else
    SRC_DIR="$WORK"
    if [ "$VERSION" = "latest" ]; then
        API_URL="https://api.github.com/repos/${REPO}/releases/latest"
    else
        API_URL="https://api.github.com/repos/${REPO}/releases/tags/blender-v${VERSION#v}"
    fi
    echo "[install] Querying release metadata from ${API_URL} ..."
    REL_JSON="$WORK/release.json"
    curl -fsSL "$API_URL" -o "$REL_JSON"

    mapfile -t URLS < <(
        python3 - "$REL_JSON" "$WITH_MESA" << 'PYEOF'
import json, sys
data = json.load(open(sys.argv[1]))
with_mesa = sys.argv[2] == "1"
for asset in data.get("assets", []):
    name = asset.get("name", "")
    url = asset.get("browser_download_url", "")
    if name == "SHA256SUMS.txt" or name.startswith("blender5-fast_") and name.endswith(".deb"):
        print(f"{name}\t{url}")
    elif with_mesa and (name == "SHA256SUMS-mesa.txt" or (name.startswith("mesa") and name.endswith(".deb"))):
        print(f"{name}\t{url}")
PYEOF
    )
    if [ "${#URLS[@]}" -eq 0 ]; then
        echo "ERROR: No matching release assets found for ${REPO} (${VERSION})." >&2
        exit 1
    fi
    for entry in "${URLS[@]}"; do
        fname="${entry%%$'\t'*}"
        furl="${entry#*$'\t'}"
        echo "[install] Downloading ${fname} ..."
        curl -fL "$furl" -o "$SRC_DIR/$fname"
    done
fi

# Strictly verify SHA256 before touching apt/dpkg
if [ ! -f "$SRC_DIR/SHA256SUMS.txt" ]; then
    echo "ERROR: Missing SHA256SUMS.txt in $SRC_DIR — refusing unverified install." >&2
    exit 1
fi
echo "[install] Verifying SHA256SUMS.txt ..."
(cd "$SRC_DIR" && sha256sum -c SHA256SUMS.txt)

shopt -s nullglob
DEBS=("$SRC_DIR"/blender5-fast_*.deb)
if [ "${#DEBS[@]}" -eq 0 ]; then
    echo "ERROR: No blender5-fast_*.deb files found in $SRC_DIR" >&2
    exit 1
fi

if [ "$WITH_MESA" -eq 1 ]; then
    MESA_DEBS=("$SRC_DIR"/mesa*.deb)
    if [ "${#MESA_DEBS[@]}" -eq 0 ]; then
        echo "ERROR: --mesa requested, but no mesa*.deb assets were found in $SRC_DIR" >&2
        exit 1
    fi
    if [ ! -f "$SRC_DIR/SHA256SUMS-mesa.txt" ]; then
        echo "ERROR: Missing SHA256SUMS-mesa.txt in $SRC_DIR — refusing unverified Mesa install." >&2
        exit 1
    fi
    echo "[install] Verifying SHA256SUMS-mesa.txt ..."
    (cd "$SRC_DIR" && sha256sum -c SHA256SUMS-mesa.txt)
    DEBS+=("${MESA_DEBS[@]}")
fi

if [ "$DRY_RUN" -eq 1 ]; then
    echo "[DRY-RUN] Verified checksums. Would run:"
    echo "  apt install -y ${DEBS[*]}"
    exit 0
fi

echo "[install] Installing packages via apt ..."
apt update -y || true
apt install -y "${DEBS[@]}"

# Copy tuned 5.2 userpref.blend to 5.x config dir if absent
for bin in /data/data/com.termux/files/usr/bin/blender-5.[3-9]; do
    [ -x "$bin" ] || continue
    bv="${bin##*blender-}"
    dst="$HOME/.config/blender/${bv}/config/userpref.blend"
    src="$HOME/.config/blender/5.2/config/userpref.blend"
    if [ -f "$src" ] && [ ! -f "$dst" ]; then
        mkdir -p "$(dirname "$dst")"
        cp -a "$src" "$dst"
        echo "[install] Copied tuned userpref.blend -> $dst"
    fi
done

if [ "$WITH_MESA" -eq 1 ]; then
    echo "[install] TIP: Pin -O3 Mesa so 'pkg upgrade' doesn't overwrite it:"
    echo "  apt-mark hold mesa mesa-vulkan-icd-swrast"
fi
echo "[install] Done!"
