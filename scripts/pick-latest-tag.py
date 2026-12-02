#!/usr/bin/env python3
"""Parse `git ls-remote --tags --refs` output and print the highest stable v5.X.Y version."""
import re
import sys

TAG_RE = re.compile(r"refs/tags/v(5)\.(\d+)\.(\d+)$")


def pick_latest_v5(ls_remote_output: str) -> str | None:
    versions: list[tuple[int, int, int]] = []
    for line in ls_remote_output.splitlines():
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        m = TAG_RE.fullmatch(parts[1])
        if m:
            versions.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    if not versions:
        return None
    maj, minor, patch = max(versions)
    return f"{maj}.{minor}.{patch}"


def main() -> int:
    ver = pick_latest_v5(sys.stdin.read())
    if ver is None:
        return 1
    print(ver)
    return 0


if __name__ == "__main__":
    sys.exit(main())
