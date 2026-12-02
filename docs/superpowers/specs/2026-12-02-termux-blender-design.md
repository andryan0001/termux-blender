# Design: Custom Optimized Blender 5.3.0 for Termux (`andryan0001/termux-blender`)

## Intent & Why
The user runs Blender on an ARMv8.0-A Android phone (`vivo 1806` / MediaTek Helio P60 `mt6771`, 4×Cortex-A53 + 4×Cortex-A73, 5.7 GB RAM, ARM Mali-G72 MP3, Termux + Termux:X11).

TUR's prebuilt `blender5` (`5.2.2-4`) has three drawbacks on this hardware:
1. Compiled with `-march=armv8.2-a+dotprod+fp16+lse` (upstream `build_files/cmake/macros.cmake`), emitting 29,391 ARMv8.1 LSE atomics that crash (`SIGILL`) on ARMv8.0-A without an `LD_PRELOAD` JIT wrapper.
2. Compiled with Termux's default **`-Oz`** (size optimization instead of `-O3` speed/NEON auto-vectorization).
3. Bundles heavy desktop subsystems (`USD`, `Alembic`, `OpenVDB`, `OpenXR`, `Fluid`, `OceanSim`, `Freestyle`, `Cycles OSL`, `Hydra`) that inflate binary size, startup time, and RAM usage on a 6 GB phone, and lags behind upstream **`v5.3.0`** (which matches the user's installed Blender 5.3 agent skills).

Because compiling Blender natively on-device needs ~15–30 GB disk and 8–16 GB RAM, builds will run in **GitHub Actions on free public ARM64 runners** (`ubuntu-26.04-arm`, same `termux-docker` harness as TUR) and publish ready-to-install `.deb` packages to **GitHub Releases**.

---

## Goals, Non-Goals & Anti-Goals

### Goals
- Build **Slim Blender `5.3.0`** natively for Termux `aarch64` with **`-O3 -march=armv8-a -mtune=cortex-a73`** (removing `-Oz` and upstream `-march=armv8.2-a+dotprod+fp16+lse`).
- Guarantee **zero ARMv8.1+ instructions** (`LSE`, `RDMA`, `DOTPROD`, `FP16-arith`) via an automated post-build ELF `.text` verification gate in CI before publishing.
- Trim heavy unused desktop subsystems (`USD`, `Hydra`, `Alembic`, `OpenVDB`, `OpenXR`, `Fluid`, `OceanSim`, `Freestyle`, `Cycles OSL`) while keeping core 3D/game-asset capabilities intact (`Cycles CPU`, `EEVEE`, `Workbench`, `OpenImageDenoise`, `OpenColorIO`, `OpenImageIO`, `OpenSubdiv`, `Python`, `glTF/Draco`, `FBX`, `FFmpeg`, `Geometry Nodes`, `Rigify`, `Sculpting`, `Texture Baking`, `VSE`).
- Coexist cleanly with TUR without `pkg upgrade` clobbering it: distinct package name **`blender5-fast`** installing **`blender-5.3`** (and `blender-5.3-thumbnailer`, `/data/data/com.termux/files/usr/share/blender/5.3`, etc.).
- Publish `.deb` + `SHA256SUMS` + build metadata directly to **GitHub Releases** on `andryan0001/termux-blender`, with a one-command Termux installer/updater script (`install.sh`) and updated `~/.local/bin/blender` wrapper routing (no `liblse_emu.so` needed for `blender-5.3`, keeping fast Termux:X11 defaults and `--hq`/`--replace`/`--multi` flags).
- Support **manual `workflow_dispatch`** (choose Blender tag, optional Mesa `-O3` build toggle, optional TUR harness commit override) and a **weekly scheduled upstream version check** that detects new `v5.*` tags on `projects.blender.org` and triggers/opens an update build.
- Provide an **optional `-O3` ARMv8.0-A Mesa (`llvmpipe`) job** (`build_mesa` input, `false` by default) in the same workflow for extra software-viewport speed without blocking Blender builds.

### Non-Goals
- **Hardware Mali-G72 GPU acceleration in Blender 5.x**: Mali-G72 MP3 only exposes OpenGL ES 3.2 and Vulkan 1.1.108 (missing desktop GL 4.3/4.5 SSBOs/`ARB_clip_control` and Vulkan 1.2 dynamic rendering). Viewport stays on `llvmpipe` and Cycles stays CPU-only.
- **Multi-architecture support** (`x86_64`, `arm`, `i686`): build `aarch64` only.
- **Cross-compiling from x86_64**: Blender's Termux recipe requires native ARM64 `termux-docker` execution.
- **Building all 45 Termux dependencies from source**: reuse prebuilt Termux/TUR `.deb` dependencies via `build-package.sh -I`.

### Anti-Goals
- Never compile Blender on the user's phone.
- Never publish a `.deb` that fails the ARMv8.0-A ISA verification check or fails a container smoke test (`blender-5.3 --version` and headless Python `bpy` check).
- Never break headless `run_in_blender.py` / `blender-*` skill compatibility.
- Never allow `pkg upgrade` to silently replace `blender5-fast` with TUR's `-Oz` ARMv8.2 `blender5`.

---

## Approaches Considered

### Approach 1: Standalone thin repo (`andryan0001/termux-blender`) bootstrapping TUR's `termux-docker` at CI runtime *(Selected)*
- **How it works:** Public repo containing only our custom recipes (`packages/blender5-fast/`, `packages/mesa-fast/`), CI workflows (`.github/workflows/build.yml`, `.github/workflows/check-upstream.yml`), ARMv8.0 ISA verifier (`scripts/verify-armv80.py`), and Termux installer (`scripts/install.sh`). During CI on `ubuntu-26.04-arm`, the workflow checks out `termux-user-repository/tur` at a pinned commit (`87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0`, overridable), runs TUR's `./setup-environment.sh`, `./common-files/build-termux-docker.sh`, and `./scripts/free-space.sh`, copies our custom package into `tur-on-device/blender5-fast`, compiles with `./build-package.sh -I blender5-fast`, runs ARMv8.0 ISA + headless smoke verification inside the container, and publishes `.deb` + checksums to GitHub Releases.
- **Trade-offs:** Relies on pinned TUR harness glue (easy to bump via a single input/variable), in exchange for a clean ~20-file repo, `aarch64`-only fast CI, permanent GitHub Release URLs, and clean separation from TUR's thousands of unrelated packages.

### Approach 2: Direct fork of `termux-user-repository/tur` *(Rejected)*
- **How it works:** Fork the entire TUR repo, edit `tur-on-device/blender5/build.sh`, and trigger TUR's `package_on_device.yml`.
- **Trade-offs:** Heavy repo with thousands of unrelated packages, multi-arch CI matrix, expiring CI artifacts instead of permanent GitHub Releases, and ongoing fork-rebase friction.

---

## Architecture & Concrete Design

### 1. Repository Layout (`andryan0001/termux-blender`, public)
```text
termux-blender/
├── README.md
├── docs/superpowers/specs/2026-12-02-termux-blender-design.md
├── packages/
│   ├── blender5-fast/
│   │   ├── build.sh                     # Slim Blender 5.3.0, -O3, ARMv8.0-A
│   │   ├── armv80-no-lse.patch          # Patch build_files/cmake/macros.cmake -> -march=armv8-a -mtune=cortex-a73
│   │   └── *.patch                      # Rebased TUR Android/Termux patches for 5.3.0
│   └── mesa-fast/
│       └── override-flags.sh            # Applies -O3 -march=armv8-a -mtune=cortex-a73 over termux-packages mesa recipe
├── scripts/
│   ├── verify-armv80.py                 # Scans ELF .text for LSE/CAS/RDMA/DOTPROD/FP16-arith; fails CI if > 0
│   └── install.sh                       # Phone-side helper: downloads latest GitHub Release .deb, installs via apt/dpkg, wires wrapper
└── .github/
    └── workflows/
        ├── build.yml                    # ARM64 build + verify + GitHub Release publish (Blender + optional Mesa)
        └── check-upstream.yml           # Weekly check for new v5.* tags on projects.blender.org -> dispatches build.yml
```

### 2. Blender `5.3.0` Recipe (`packages/blender5-fast/build.sh`)
- **Package identity:**
  - `TERMUX_PKG_NAME` (folder name): `blender5-fast`
  - `TERMUX_PKG_VERSION`: `5.3.0` (overridable via CI env `BLENDER_VERSION` for future `v5.x.y` builds)
  - Slotted binary/data paths (`BV=5.3`): `bin/blender-5.3`, `bin/blender-5.3-thumbnailer`, `share/blender/5.3`, `lib/blender/5.3`, `share/applications/blender-5.3.desktop`.
  - No `Conflicts`/`Replaces` with `blender5` (`5.2.2`), so both can coexist or the user can optionally `pkg uninstall blender5` after confirming `5.3.0` works.
- **Compiler & ISA flags (in `termux_step_pre_configure`):**
  - Strip `-Oz` from `CFLAGS` and `CXXFLAGS`, append **`-O3 -march=armv8-a -mtune=cortex-a73`** (leaving `-ffp-contract=off` and Blender's required safety flags intact).
  - Patch `build_files/cmake/macros.cmake` line 661 (`armv80-no-lse.patch`) so `WITH_CPU_SIMD` sets `-march=armv8-a -mtune=cortex-a73` instead of `-march=armv8.2-a+dotprod+fp16+lse`.
  - Keep `-DWITH_LINKER_MOLD=ON` (fast linking, low peak linker RAM) and `-DWITH_CYCLES_NATIVE_ONLY=OFF`.
- **Slimmed CMake options:**
  - Disabled (to cut binary size, startup time, RAM, and compile time):
    - `-DWITH_USD=OFF`, `-DWITH_HYDRA=OFF` (also drops `usd` dependency & eliminates `ArchWarn` on startup)
    - `-DWITH_ALEMBIC=OFF` (drops `alembic` dep)
    - `-DWITH_OPENVDB=OFF`, `-DWITH_NANOVDB=OFF` (drops `openvdb` / `libblosc` deps)
    - `-DWITH_OPENXR=OFF` (drops `openxr` dep)
    - `-DWITH_MOD_FLUID=OFF`, `-DWITH_MOD_OCEANSIM=OFF` (drops `fftw` dep if unused elsewhere)
    - `-DWITH_FREESTYLE=OFF`
    - `-DWITH_CYCLES_OSL=OFF` (drops `openshadinglanguage` dep)
    - Plus TUR's Termux flags: `-DWITH_PYTHON_INSTALL=OFF`, `-DWITH_INSTALL_PORTABLE=OFF`, `-DWITH_GHOST_WAYLAND=OFF`, `-DWITH_PIPEWIRE=OFF`, `-DWITH_JACK=OFF`, `-DWITH_TBB_MALLOC_PROXY=OFF`.
  - Retained (essential for modeling, PBR, rigging, animation, rendering, game export, and `blender-*` skills):
    - `CYCLES` (CPU + `embree` + `oidn` + `openpgl`), `BLENDER_EEVEE`, `BLENDER_WORKBENCH`, `OpenColorIO`, `OpenImageIO`, `OpenEXR`, `OpenSubdiv`, `Python`, `numpy`, `glTF/Draco`, `FBX`, `FFmpeg`, `Geometry Nodes`, `Vulkan`/`OpenGL`, `PulseAudio`/`OpenAL`, `libtbb`.
- **Patches for `5.3.0`:**
  - Start from TUR's `blender5` patches (`disable-malloc_stats`, `disable_no-pie`, `fix-timespec_get`, `no-error-float_conversion-double_promotion`, `prepend-prefix-share-fonts`, `prepend-prefix-to-tmp`, `sigaction`, `use_posix_ipc`, plus only the library patches still needed for retained deps like `ffmpeg-9`, `oiio-3.1`, `onetbb-const-sort`; drop `openvdb-14.patch` since `WITH_OPENVDB=OFF`).
  - Rebase any patch hunks that changed between `5.2.2` and `5.3.0` during the initial CI run until the build is green.

### 3. Optional `-O3` Mesa Job (`build_mesa` input)
- Runs only when `inputs.build_mesa == true` in `build.yml` (independent job so Blender releases are never blocked by Mesa).
- Uses the upstream `termux-packages` `packages/mesa/build.sh` recipe inside the same ARM64 `termux-docker` harness, overriding `CFLAGS`/`CXXFLAGS` from `-Oz` to `-O3 -march=armv8-a -mtune=cortex-a73` (with `gallium-drivers=llvmpipe,softpipe` and `vulkan-drivers=swrast` to keep compile fast, or full Termux defaults if drop-in compatibility is safer—left to builder to verify cleanest meson flags).
- Runs `verify-armv80.py` on `libgallium-*.so` / `libvulkan_lvp.so`, uploads `.deb` to the same GitHub Release with clear install/hold instructions (`apt-mark hold mesa`).

### 4. GitHub Actions Workflows
- **`.github/workflows/build.yml`**:
  - Triggers: `workflow_dispatch` with inputs:
    - `blender_version` (string, default `5.3.0`)
    - `build_mesa` (boolean, default `false`)
    - `tur_ref` (string, default pinned SHA `87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0`)
    - `publish_release` (boolean, default `true`)
  - Runner: `ubuntu-26.04-arm` (fallback `ubuntu-24.04-arm` if needed), `timeout-minutes: 300`, `permissions: { contents: write }`.
  - Steps:
    1. Checkout `andryan0001/termux-blender`.
    2. Shallow-clone `termux-user-repository/tur` at `tur_ref`, run `./setup-environment.sh`, load `termux/termux-docker:aarch64`, run `./scripts/free-space.sh` (ensuring plenty of disk for Blender source + LFS + build dir).
    3. Copy `packages/blender5-fast` into `tur/tur-on-device/blender5-fast` and patch `TERMUX_PKG_VERSION` to `inputs.blender_version`.
    4. Run `./common-files/build-termux-docker.sh login ./scripts/setup-termux.sh` then `./build-package.sh -I blender5-fast`.
    5. Extract the built `.deb` to a temp dir and run:
       - `python3 scripts/verify-armv80.py <extracted>/bin/blender-*` (fails build if ANY LSE/CAS/CASP/RDMA/DOTPROD/FP16-arith instruction is present!).
       - Smoke test inside `termux-docker`: install the `.deb` and run `blender-5.3 --version` + `blender-5.3 -b --factory-startup --python-expr "import bpy; assert bpy.app.version[:2] == (5, 3); print('SMOKE_OK', bpy.app.version_string)"` (confirming clean startup, zero `ArchWarn`, zero `SIGILL`, Python/Cycles/OCIO working).
    6. Generate `SHA256SUMS.txt` and publish/update GitHub Release tag `blender-v<version>` (uploading `.deb` + `SHA256SUMS.txt` + build flags summary).
- **`.github/workflows/check-upstream.yml`**:
  - Runs weekly (`schedule: cron`) + `workflow_dispatch`.
  - Queries `git ls-remote --tags --refs https://projects.blender.org/blender/blender.git 'refs/tags/v5.*'` to find the highest stable `v5.X.Y` tag.
  - Checks if GitHub Release `blender-v<latest>` already exists; if not, dispatches `build.yml` for that version (note: dispatching another workflow requires a PAT or calling a reusable workflow—**use a reusable workflow (`workflow_call`) on `build.yml`** so `GITHUB_TOKEN` works with zero extra secrets!).

### 5. Phone-Side Installation & Wrapper Integration
- `scripts/install.sh`:
  - Fetches the latest `.deb` + `SHA256SUMS.txt` from `andryan0001/termux-blender` GitHub Releases, verifies checksum, installs via `apt install ./blender5-fast_*.deb` (resolving any Termux runtime dependencies cleanly).
- Local `~/.local/bin/blender` wrapper update (once the first `blender-5.3` `.deb` is installed on the phone):
  - Auto-selects `/data/data/com.termux/files/usr/bin/blender-5.3` when present (without needing `LD_PRELOAD=liblse_emu.so`!) and falls back to `blender-5.2` + `liblse_emu.so` if `5.3` isn't installed.
  - Keeps all smart Termux:X11 CLI flags (`--hq`, `--replace`, `--multi`, `--backend`, `--threads`, headless passthrough) and copies tuned preferences to `~/.config/blender/5.3/config/userpref.blend`.

---

## Left to the Builder
- Exact rebase adjustments to TUR's patches against upstream Blender `v5.3.0` source (resolving any hunk mismatches or 5.3 CMake/API deltas in CI).
- Exact `TERMUX_PKG_DEPENDS` trimmed list matching the disabled subsystems (removing `usd`, `alembic`, `openvdb`, `openxr`, `openshadinglanguage`, `fftw` if not transitively needed).
- Whether to use `ThinLTO` (`-flto=thin`) or standard `-O3` depending on peak RAM/time inside the 16 GB GitHub ARM64 runner (prefer `-O3` first if LTO risks OOMing on the runner).
- Exact `mesa-fast` build script details (on-device vs `mesa_clc` handling in `termux-docker`) and verifying `mesa` drop-in compatibility.
- Exact `verify-armv80.py` instruction masks (reusing our proven masks + verifying zero false positives like `fcvt s0, h0`).
