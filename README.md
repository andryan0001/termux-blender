# termux-blender

GitHub Actions ARM64 build pipeline for **Slim Blender 5.3+ (`-O3`, pure ARMv8.0-A)** and optional **`-O3` Mesa (`llvmpipe`)** `.deb` packages for Termux on Android.

## Why this exists
- Upstream Blender's CMake sets `-march=armv8.2-a+dotprod+fp16+lse` on `aarch64`, causing `Illegal instruction (SIGILL)` on ARMv8.0-A phones (e.g. Cortex-A53 / Cortex-A73).
- Stock Termux/TUR packages compile with `-Oz` (size) instead of `-O3` (speed + NEON vectorization) and bundle heavy desktop subsystems (`USD`, `Alembic`, `OpenVDB`, `OpenXR`, `Fluid`, `OceanSim`, `Freestyle`, `Cycles OSL`).
- This repo builds `blender5-fast` natively inside `termux/termux-docker:aarch64` on GitHub's `ubuntu-26.04-arm` runners, verifies **zero** ARMv8.1+ instructions with `scripts/verify-armv80.py`, smoke-tests `bpy` inside the container, and publishes `.deb` + `SHA256SUMS.txt` to GitHub Releases.

## Install on Termux
```bash
curl -fsSL https://raw.githubusercontent.com/andryan0001/termux-blender/master/scripts/install.sh | bash
```
Options:
- `--version 5.3.0` — install a specific release tag (`blender-v5.3.0`)
- `--mesa` — also install `-O3` Mesa `llvmpipe` `.deb` if attached to the release (pin afterward with `apt-mark hold mesa mesa-vulkan-icd-swrast`)
- `--dry-run` — download and verify SHA256 without running `apt`

`blender5-fast` installs slotted binaries (`blender-5.3`, `blender-5.3-thumbnailer`) so it coexists cleanly alongside TUR's `blender5` (`blender-5.2`) and won't be overwritten by `pkg upgrade`.

## Triggering Builds
- **Manual:** Actions → **Build Slim Blender (Termux ARM64)** → Run workflow (inputs: `blender_version`, `build_mesa`, `tur_ref`, `publish_release`).
- **Automatic:** `.github/workflows/check-upstream.yml` checks `projects.blender.org` weekly for new stable `v5.*` tags and builds/publishes any missing release automatically.

## Local Checks & Tests
```bash
python3 -m unittest discover -s tests -v
bash scripts/check-patches.sh v5.3.0
```
