#!/usr/bin/env bash
# Fetch only the upstream Blender files touched by packages/blender5-fast/*.patch
# at the specified git tag and verify every patch applies cleanly (--dry-run).
set -euo pipefail

TAG="${1:-v5.3.0}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PATCH_DIR="$REPO_ROOT/packages/blender5-fast"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

shopt -s nullglob
PATCHES=("$PATCH_DIR"/*.patch)
if [ "${#PATCHES[@]}" -eq 0 ]; then
    echo "No patches found in $PATCH_DIR" >&2
    exit 1
fi

# Collect unique relative target file paths from +++ headers
mapfile -t FILES < <(
    python3 - "${PATCHES[@]}" << 'PYEOF'
import re, sys
paths = set()
for pf in sys.argv[1:]:
    with open(pf, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("+++ "):
                raw = line[4:].split("\t")[0].strip().split()[0]
                if raw == "/dev/null":
                    continue
                # Strip leading component (a/, b/, blender.mod/, etc.) like patch -p1
                parts = raw.split("/", 1)
                if len(parts) == 2:
                    paths.add(parts[1])
for p in sorted(paths):
    print(p)
PYEOF
)

echo "Fetching ${#FILES[@]} upstream files from blender/blender @ $TAG ..."
for rel in "${FILES[@]}"; do
    mkdir -p "$WORK/$(dirname "$rel")"
    url="https://raw.githubusercontent.com/blender/blender/${TAG}/${rel}"
    if ! curl -fsSL "$url" -o "$WORK/$rel"; then
        echo "MISSING UPSTREAM FILE: $rel ($url)" >&2
        exit 1
    fi
done

FAIL=0
for pf in "${PATCHES[@]}"; do
    name="$(basename "$pf")"
    # Termux replaces @TERMUX_PREFIX@ before patching; mirror that in our dry-run
    sed 's|@TERMUX_PREFIX@|/data/data/com.termux/files/usr|g' "$pf" > "$WORK/_tmp.patch"
    if patch -d "$WORK" -p1 --batch --dry-run --fuzz=2 < "$WORK/_tmp.patch" >/dev/null 2>&1; then
        echo "[OK]   $name"
        patch -d "$WORK" -p1 --batch --fuzz=2 < "$WORK/_tmp.patch" >/dev/null 2>&1
    else
        echo "[FAIL] $name"
        patch -d "$WORK" -p1 --batch --dry-run --fuzz=2 < "$WORK/_tmp.patch" 2>&1 || true
        FAIL=1
    fi
done

exit "$FAIL"
