# Termux Slim Blender 5.3.0 (`andryan0001/termux-blender`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and ship a public GitHub Actions ARM64 pipeline (`andryan0001/termux-blender`) that compiles Slim Blender `5.3.0` (`-O3 -march=armv8-a -mtune=cortex-a73`, zero ARMv8.1+ instructions) plus an optional `-O3` Mesa `llvmpipe` `.deb`, verifies the binary before publishing to GitHub Releases, and installs cleanly on Termux.

**Architecture:** A thin standalone repo (`/data/data/com.termux/files/home/projects/termux-blender` → `andryan0001/termux-blender`) holds only our custom `blender5-fast` recipe/patches, `mesa-fast` `-O3` override, ARMv8.0-A ELF ISA verifier, phone installer, and two GitHub Actions workflows (`build.yml` supporting both `workflow_dispatch` and `workflow_call`, plus weekly `check-upstream.yml`). At CI time on `ubuntu-26.04-arm`, `build.yml` checks out pinned TUR (`87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0`), runs TUR's `termux-docker` harness with `./build-package.sh -I`, verifies ARMv8.0-A compliance and headless `bpy` execution inside the container, and publishes `.deb` + `SHA256SUMS.txt` to GitHub Releases.

**Tech Stack:** Bash, Python 3 (stdlib + `numpy`/`pyyaml` optional, pure stdlib for CI scripts), CMake, Termux `build-package.sh` + `termux-docker` (`aarch64`), GitHub Actions (`ubuntu-26.04-arm`), `gh` CLI.

**Spec:** [design.md](file:///data/data/com.termux/files/home/.gemini/antigravity-cli/brain/fca804af-7d7c-4b7b-a2eb-b10a191157b5/design.md) (committed into `docs/superpowers/specs/2026-12-02-termux-blender-design.md` in Task 1).

## Global Constraints

- Target CPU ISA: **strictly ARMv8.0-A** (`-O3 -march=armv8-a -mtune=cortex-a73`), zero `-Oz`, zero ARMv8.1+ (`LSE`, `CAS`, `CASP`, `RCPC`, `RDMA`, `DOTPROD`, `FP16` arithmetic) instructions in `.text`.
- Target Blender version: **`5.3.0`** (overridable via `BLENDER_VERSION`), slotted as `blender-5.3` / `blender-5.3-thumbnailer` under package name **`blender5-fast`** (must not conflict with or be overwritten by TUR `blender5` on `pkg upgrade`).
- Slimmed subsystems disabled: `WITH_USD=OFF`, `WITH_HYDRA=OFF`, `WITH_ALEMBIC=OFF`, `WITH_OPENVDB=OFF`, `WITH_NANOVDB=OFF`, `WITH_OPENXR=OFF`, `WITH_MOD_FLUID=OFF`, `WITH_MOD_OCEANSIM=OFF`, `WITH_FREESTYLE=OFF`, `WITH_CYCLES_OSL=OFF`.
- Retained capabilities: `CYCLES` (CPU + `embree` + `oidn` + `openpgl`), `BLENDER_EEVEE`, `BLENDER_WORKBENCH`, `OpenColorIO`, `OpenImageIO`, `OpenEXR`, `OpenSubdiv`, `Python`, `numpy`, `glTF/Draco`, `FBX`, `FFmpeg`, `Geometry Nodes`, `Vulkan`/`OpenGL`, `PulseAudio`/`OpenAL`, `libtbb`.
- Never compile Blender on the phone; all builds run in GitHub Actions on a **public** repo (`andryan0001/termux-blender`) using `ubuntu-26.04-arm` and pinned TUR commit `87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0`.
- Never publish a `.deb` that fails `verify-armv80.py` or the in-container headless `bpy` smoke test.
- Never break `run_in_blender.py` or headless `-b` CLI compatibility.

## Review Focus

1. **ARMv8.0 `fcvt s0, h0` (`0x1ee24000`) false positive**: standard ARMv8.0 half-precision conversion shares high bits with ARMv8.2 FP16 scalar arithmetic (`0x1ec00000`..`0x1effffff`); `verify-armv80.py` must allow `fcvt` while catching real FP16 arithmetic (`fadd h0, h1, h2`, `fmul h0, h1, h2`, etc.) — pinned in Task 1 tests.
2. **Non-ELF / truncated / wrong-arch inputs to `verify-armv80.py`**: must exit `2` with a clear error rather than returning `0` (silent false pass) — pinned in Task 1 tests.
3. **TUR `5.2.2` patch drift against Blender `5.3.0`**: every patch in `packages/blender5-fast/*.patch` must dry-run cleanly against the real upstream `v5.3.0` source files before pushing to CI — pinned in Task 2 verification.
4. **Semver and pre-release tag sorting in `check-upstream.yml`**: tags like `v5.3.0-rc1`, `v5.4.0-alpha`, or `v5.10.0` vs `v5.9.0` must be filtered to stable `v5.<minor>.<patch>` and sorted numerically, not lexically — pinned in Task 4 tests.
5. **Checksum failure in `scripts/install.sh` and pre-install fallback in `~/.local/bin/blender`**: `install.sh` must abort before `apt`/`dpkg` if `sha256sum -c` fails, and `~/.local/bin/blender` must fall back cleanly to `blender-5.2` + `liblse_emu.so` when `blender-5.3` is absent and omit `LD_PRELOAD` when `blender-5.3` is present — pinned in Task 5 tests.

---

### File Structure

```text
/data/data/com.termux/files/home/projects/termux-blender/
├── README.md
├── docs/superpowers/
│   ├── specs/2026-12-02-termux-blender-design.md
│   └── plans/2026-12-02-termux-blender.md
├── packages/
│   ├── blender5-fast/
│   │   ├── build.sh                     # Slim Blender 5.3.0 recipe (-O3, ARMv8.0-A, slotted 5.3)
│   │   ├── armv80-no-lse.patch          # macros.cmake -> -march=armv8-a -mtune=cortex-a73
│   │   └── *.patch                      # 11 verified TUR Android/Termux patches for v5.3.0
│   └── mesa-fast/
│       └── apply-mesa-o3.sh             # Patches termux-packages mesa/build.sh to -O3 ARMv8.0-A
├── scripts/
│   ├── verify-armv80.py                 # Pure-stdlib ELF .text AArch64 ARMv8.0-A ISA checker
│   ├── pick-latest-tag.py               # Parses `git ls-remote` output -> highest stable v5.X.Y
│   └── install.sh                       # Phone-side GitHub Release downloader + SHA256 verifier + installer
├── tests/
│   ├── test_verify_armv80.py            # Unit + real-binary tests for verify-armv80.py
│   ├── test_mesa_override.py            # Tests apply-mesa-o3.sh against real Termux mesa/build.sh
│   ├── test_pick_latest_tag.py          # Semver + pre-release filtering tests
│   └── test_install_and_wrapper.py      # Dry-run, bad-checksum abort, and wrapper 5.3/5.2 routing tests
└── .github/workflows/
    ├── build.yml                        # workflow_dispatch + workflow_call: build, verify, release
    └── check-upstream.yml               # Weekly upstream v5.* check -> calls build.yml
```

Local modification (phone side, Task 5):
- Modify: `/data/data/com.termux/files/home/.local/bin/blender-5.2` (plus symlink `~/.local/bin/blender`) to auto-prefer native `blender-5.3` without `liblse_emu.so` when installed, falling back to `blender-5.2` + `liblse_emu.so`.

---

### Task 1: Repo Bootstrap & ARMv8.0-A ELF ISA Verifier

**Files:**
- Create: `docs/superpowers/specs/2026-12-02-termux-blender-design.md` (copy of approved `design.md`)
- Create: `docs/superpowers/plans/2026-12-02-termux-blender.md` (copy of this plan)
- Create: `scripts/verify-armv80.py`
- Test: `tests/test_verify_armv80.py`

**Interfaces:**
- Consumes: none (pure Python 3 stdlib: `struct`, `argparse`, `json`, `sys`, `pathlib`).
- Produces:
  - `scripts/verify-armv80.py` importable functions:
    - `classify_instructions(words: bytes) -> dict[str, int]` returning counts for keys `("lse_atomic", "lse_cas", "lse_casp", "rcpc_ldapr", "rdma", "dotprod", "fp16_arith")`
    - `scan_elf_text(path: str) -> dict` returning `{"path": str, "insns": int, "violations": dict[str, int], "total_violations": int}` (raises `ValueError` for non-ELF, non-AArch64, missing `.text`, or truncated ELF)
  - CLI: `python3 scripts/verify-armv80.py [--json] <elf_path> [<elf_path> ...]` — exits `0` if all binaries have `total_violations == 0`, `1` if any violation > 0, `2` on invalid ELF / I/O error.

- [ ] **Step 1: Initialize local git repo and copy spec + plan**
  Create `/data/data/com.termux/files/home/projects/termux-blender`, run `git init`, copy `design.md` and `implementation_plan.md` into `docs/superpowers/{specs,plans}/`, and verify `git status`.

- [ ] **Step 2: Write failing tests in `tests/test_verify_armv80.py`**
  Use `unittest` with synthetic little-endian 32-bit instruction buffers plus real device binaries:
  - `test_allows_armv80_and_fcvt_h_to_s`: `0xd503201f` (`nop`), `0x1ee24000` (`fcvt s0, h0`), `0x1e634000` (`fcvt h0, s0`) → `total_violations == 0`.
  - `test_catches_lse_cas_casp_rcpc_rdma_dotprod_fp16`:
    - `0xf8290108` (`ldadd x9, x8, [x8]`) → `lse_atomic == 1`
    - `0xc8e8fe6a` (`casal x8, x10, [x19]`) → `lse_cas == 1`
    - `0x48207c40` (`casp x0, x1, x0, x1, [x2]`) → `lse_casp == 1`
    - `0xf8bfc040` (`ldapr x0, [x2]`) → `rcpc_ldapr == 1`
    - `0x2e418400` (`sqrdmlah v0.4h, v0.4h, v1.4h`) → `rdma == 1`
    - `0x4e819400` (`sdot v0.4s, v0.16b, v1.16b`) → `dotprod == 1`
    - `0x1ee22820` (`fadd h0, h1, h2`) → `fp16_arith == 1`
  - `test_invalid_and_truncated_files_exit_2`: plain text file and truncated 32-byte `\x7fELF` file exit `2` via CLI.
  - `test_real_device_binaries`: CLI returns `1` on `/data/data/com.termux/files/usr/bin/blender-5.2` (if present, asserting `lse_atomic > 20000` and `lse_cas > 1000`) and `0` on `/data/data/com.termux/files/home/.local/lib/liblse_emu.so` (if present).

- [ ] **Step 3: Run tests to verify failure**
  Run: `python3 -m unittest tests/test_verify_armv80.py -v`
  Expected: FAIL (`ModuleNotFoundError` / missing `scripts/verify-armv80.py`).

- [ ] **Step 4: Implement `scripts/verify-armv80.py`**
  Pure-stdlib ELF64 little-endian AArch64 (`e_machine == 183`) parser locating `.text` section header directly (no external `readelf` or `numpy` dependency so it runs on minimal CI containers too; optionally uses `numpy` if installed for fast scanning of 50+ MB binaries, falling back to `array('I')`!).
  Important FP16 mask precision: exclude ARMv8.0 mandatory scalar `fcvt` (`(w & 0x7f3f0000) == 0x1e220000` / `op2=0001xx` conversion encodings) and only flag ARMv8.2 FP16 data-processing instructions (`type == 11` in scalar FP 1/2/3-source/compare/csel and FP16 vector arithmetic).

- [ ] **Step 5: Run tests to verify pass**
  Run: `python3 -m unittest tests/test_verify_armv80.py -v`
  Expected: ALL PASS (exit `0`).

- [ ] **Step 6: Commit**
  `git add docs/ scripts/verify-armv80.py tests/test_verify_armv80.py && git commit -m "feat: bootstrap repo and add ARMv8.0-A ELF ISA verifier"`

---

### Task 2: Slim Blender `5.3.0` Recipe & Verified Patches (`packages/blender5-fast/`)

**Files:**
- Create: `packages/blender5-fast/build.sh`
- Create: `packages/blender5-fast/armv80-no-lse.patch`
- Create: `packages/blender5-fast/*.patch` (rebased TUR Android/Termux patches for `v5.3.0`)
- Create: `scripts/check-patches.sh` (fetches only the ~12 upstream files touched by `packages/blender5-fast/*.patch` at a given Blender tag and dry-run tests every patch with `patch --dry-run -p1`)

**Interfaces:**
- Consumes: upstream TUR `blender5` patches at commit `87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0` as base; upstream Blender tag `v5.3.0`.
- Produces:
  - Self-contained Termux package directory `packages/blender5-fast/` ready to copy directly into `tur/tur-on-device/blender5-fast` and build via `./build-package.sh -I blender5-fast`.
  - Environment override contract: if `BLENDER_VERSION` is exported (or `TERMUX_PKG_VERSION` updated by `build.yml`), `BV="${TERMUX_PKG_VERSION%.*}"` dynamically slots binaries/data to `blender-${BV}` (e.g. `blender-5.3`).
  - `scripts/check-patches.sh [v5.3.0]` — exits `0` iff all `.patch` files apply cleanly against upstream tag `v5.3.0` with zero rejects.

- [ ] **Step 1: Fetch TUR's 11 non-OpenVDB patches into `packages/blender5-fast/` and write `armv80-no-lse.patch`**
  Download the 11 patches from TUR commit `87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0` (skipping `openvdb-14.patch` since `WITH_OPENVDB=OFF` and `WITH_HYDRA=OFF`). Write `armv80-no-lse.patch` replacing `set(${_simd_flags} "-march=armv8.2-a+dotprod+fp16+lse" PARENT_SCOPE)` in `build_files/cmake/macros.cmake` with `set(${_simd_flags} "-march=armv8-a -mtune=cortex-a73" PARENT_SCOPE)`.

- [ ] **Step 2: Write `scripts/check-patches.sh` and run it against `v5.3.0`**
  Parse target file paths from `+++ ` headers across `packages/blender5-fast/*.patch`, fetch each file from `https://raw.githubusercontent.com/blender/blender/<tag>/<path>` into a temp dir, and run `patch --dry-run --fuzz=0 -p1` (fallback inspect hunk offsets).
  Run: `bash scripts/check-patches.sh v5.3.0`
  Expected: reveals any patches that drifted between `5.2.2` and `5.3.0` (or already fixed upstream in `5.3.0`).

- [ ] **Step 3: Rebase or drop any drifted patches for `v5.3.0` and re-run `check-patches.sh`**
  Inspect each failing/already-applied patch against the fetched `v5.3.0` file, update the patch cleanly (or remove if upstream fixed it in `5.3.0`), and re-run `bash scripts/check-patches.sh v5.3.0`.
  Expected: ALL patches apply cleanly with exit `0` and zero rejects.

- [ ] **Step 4: Write `packages/blender5-fast/build.sh`**
  Pin exact values from spec:
  - `TERMUX_PKG_VERSION="5.3.0"`, `TERMUX_PKG_REVISION=0`, `TERMUX_PKG_SRCURL=git+https://projects.blender.org/blender/blender`, `TERMUX_PKG_EXCLUDED_ARCHES="arm, i686"`.
  - Trimmed `TERMUX_PKG_DEPENDS` (omitting `alembic`, `fftw`, `libblosc`, `openshadinglanguage`, `openvdb`, `openxr`, `usd`; retaining `boost`, `brotli`, `desktop-file-utils`, `draco`, `embree`, `ffmpeg`, `freetype`, `glew`, `hicolor-icon-theme`, `imath`, `libandroid-execinfo`, `libandroid-posix-semaphore`, `libc++`, `libceres-solver`, `libepoxy`, `libharu`, `libpng`, `libpugixml`, `libraw`, `libsndfile`, `libspnav`, `libtbb`, `libtiff`, `libwebp`, `libx11`, `libxfixes`, `libxi`, `libxkbcommon`, `libyaml-cpp`, `oidn`, `openal-soft`, `opencolorio`, `openexr`, `openimageio`, `openjpeg`, `openpgl`, `opensubdiv (>= 3.8.0)`, `potrace`, `ptex`, `python`, `python-numpy`, `python-pip`, `shaderc`, `shared-mime-info`, `zlib`, `zstd`).
  - `TERMUX_PKG_EXTRA_CONFIGURE_ARGS`: all Global Constraints slim flags (`-DWITH_USD=OFF`, `-DWITH_HYDRA=OFF`, `-DWITH_ALEMBIC=OFF`, `-DWITH_OPENVDB=OFF`, `-DWITH_NANOVDB=OFF`, `-DWITH_OPENXR=OFF`, `-DWITH_MOD_FLUID=OFF`, `-DWITH_MOD_OCEANSIM=OFF`, `-DWITH_FREESTYLE=OFF`, `-DWITH_CYCLES_OSL=OFF`, `-DWITH_CYCLES_NATIVE_ONLY=OFF`, `-DWITH_PYTHON_INSTALL=OFF`, `-DWITH_INSTALL_PORTABLE=OFF`, `-DWITH_GHOST_WAYLAND=OFF`, `-DWITH_PIPEWIRE=OFF`, `-DWITH_JACK=OFF`, `-DWITH_LINKER_MOLD=ON`, `-DWITH_TBB_MALLOC_PROXY=OFF`, plus Python prefix paths).
  - In `termux_step_pre_configure()`: strip `-Oz`/`-Os` from `CFLAGS` and `CXXFLAGS` (`CFLAGS="${CFLAGS//-Oz/}"`), append `-O3 -march=armv8-a -mtune=cortex-a73`, keep `-landroid-execinfo -landroid-posix-semaphore -Wl,--undefined-version`, and perform Gentoo-style `BV=${TERMUX_PKG_VERSION%.*}` slotting (`blender-${BV}`).
  - In `termux_step_post_make_install()`: precompile `.pyc` files under `${TERMUX_PREFIX}/share/blender/${BV}` (matching TUR).

- [ ] **Step 5: Verify `build.sh` syntax and flag-stripping logic**
  Run:
  ```bash
  bash -n packages/blender5-fast/build.sh
  bash -c 'CFLAGS="-fstack-protector-strong -Oz -isystem/foo"; CFLAGS="${CFLAGS//-Oz/} -O3 -march=armv8-a -mtune=cortex-a73"; echo "$CFLAGS"'
  bash scripts/check-patches.sh v5.3.0
  ```
  Expected: exit `0`, `-Oz` gone, `-O3 -march=armv8-a -mtune=cortex-a73` present, all patches clean.

- [ ] **Step 6: Commit**
  `git add packages/blender5-fast/ scripts/check-patches.sh && git commit -m "feat: add Slim Blender 5.3.0 -O3 ARMv8.0-A recipe and verified patches"`

---

### Task 3: Optional `-O3` Mesa Override (`packages/mesa-fast/apply-mesa-o3.sh`)

**Files:**
- Create: `packages/mesa-fast/apply-mesa-o3.sh`
- Test: `tests/test_mesa_override.py`

**Interfaces:**
- Consumes: path to a checked-out `termux-packages/packages/mesa/build.sh`.
- Produces: `bash packages/mesa-fast/apply-mesa-o3.sh <path/to/mesa/build.sh>` — idempotently injects a `termux_step_pre_configure` override (or appends inside the existing `termux_step_pre_configure`) that strips `-Oz`/`-Os` from `CFLAGS`/`CXXFLAGS` and appends `-O3 -march=armv8-a -mtune=cortex-a73`, plus sets `TERMUX_PKG_EXTRA_CONFIGURE_ARGS` `-Doptimization=3` (Meson defaults to `-Doptimization=2` or `plain` when overridden; ensuring `-O3` reaches `llvmpipe` C/C++ files!).

- [ ] **Step 1: Write failing test in `tests/test_mesa_override.py`**
  Test against a temporary copy of real `termux-packages/packages/mesa/build.sh` (fetched or embedded minimal fixture matching its exact `termux_step_pre_configure()` structure):
  - `test_injects_o3_armv80_and_is_idempotent`: running `apply-mesa-o3.sh` twice produces valid bash (`bash -n`), contains `-O3 -march=armv8-a -mtune=cortex-a73`, removes `-Oz` inside `termux_step_pre_configure`, and does not duplicate the injected block on second run.
  - `test_missing_file_exits_nonzero`: nonexistent path exits non-zero.

- [ ] **Step 2: Run test to verify failure**
  Run: `python3 -m unittest tests/test_mesa_override.py -v`
  Expected: FAIL (missing `apply-mesa-o3.sh`).

- [ ] **Step 3: Implement `packages/mesa-fast/apply-mesa-o3.sh`**
  Check real `termux-packages/packages/mesa/build.sh` for existing `termux_step_pre_configure()` definition; insert a guarded `# BEGIN MESA_FAST_O3` ... `# END MESA_FAST_O3` block stripping `-Oz`/`-Os` from `CFLAGS`/`CXXFLAGS` and appending `-O3 -march=armv8-a -mtune=cortex-a73` (and ensuring `-Doptimization=3` if Meson doesn't already get `-O3`).

- [ ] **Step 4: Run test to verify pass**
  Run: `python3 -m unittest tests/test_mesa_override.py -v`
  Expected: ALL PASS.

- [ ] **Step 5: Commit**
  `git add packages/mesa-fast/ tests/test_mesa_override.py && git commit -m "feat: add idempotent -O3 ARMv8.0-A Mesa override script"`

---

### Task 4: Upstream Version Resolver & GitHub Actions Workflows

**Files:**
- Create: `scripts/pick-latest-tag.py`
- Test: `tests/test_pick_latest_tag.py`
- Create: `.github/workflows/build.yml`
- Create: `.github/workflows/check-upstream.yml`

**Interfaces:**
- Consumes:
  - `scripts/verify-armv80.py` (Task 1)
  - `packages/blender5-fast/` (Task 2)
  - `packages/mesa-fast/apply-mesa-o3.sh` (Task 3)
- Produces:
  - `scripts/pick-latest-tag.py`: `pick_latest_v5(ls_remote_output: str) -> str | None` and CLI reading stdin → prints e.g. `5.3.0` (without leading `v`) or exits `1` if none found.
  - `.github/workflows/build.yml`: callable via `workflow_dispatch` AND `workflow_call` with inputs `blender_version` (default `"5.3.0"`), `build_mesa` (default `false`), `tur_ref` (default `"87f31dc2f445afdb93f3f5d7344697b6c2e3ddb0"`), `publish_release` (default `true`).
  - `.github/workflows/check-upstream.yml`: weekly cron + `workflow_dispatch`, uses `scripts/pick-latest-tag.py`, checks GitHub Releases for `blender-v<ver>`, calls `build.yml` via `uses: ./.github/workflows/build.yml` if missing.

- [ ] **Step 1: Write failing tests in `tests/test_pick_latest_tag.py`**
  - `test_numeric_semver_ordering`: `v5.10.0` beats `v5.9.2` and `v5.3.0`.
  - `test_ignores_prereleases_and_peeled_tags`: skips `v5.4.0-rc1`, `v5.4.0-alpha`, `v5.4.0-beta`, `v5.3.0^{}`, `v4.5.14`.
  - `test_empty_returns_none`: empty input returns `None` and CLI exits `1`.

- [ ] **Step 2: Run test to verify failure**
  Run: `python3 -m unittest tests/test_pick_latest_tag.py -v`
  Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `scripts/pick-latest-tag.py`**
  Match `r"refs/tags/v(5)\.(\d+)\.(\d+)$"` strictly, sort by `(major, minor, patch)` integer tuple, output `f"{maj}.{min_}.{pat}"`.

- [ ] **Step 4: Run test to verify pass**
  Run: `python3 -m unittest tests/test_pick_latest_tag.py -v`
  Expected: ALL PASS.

- [ ] **Step 5: Write `.github/workflows/build.yml` and `.github/workflows/check-upstream.yml`**
  Key `build.yml` details:
  - `build-blender` job on `ubuntu-26.04-arm`, `timeout-minutes: 300`:
    1. Checkout repo; shallow-clone `termux-user-repository/tur` at `tur_ref`; run `./setup-environment.sh`.
    2. Load `termux/termux-docker:aarch64` (`ARCH=aarch64 ./common-files/build-termux-docker.sh true`) and free disk space (`./scripts/free-space.sh`).
    3. Copy `packages/blender5-fast` into `tur/tur-on-device/blender5-fast`, update `TERMUX_PKG_VERSION="${BLENDER_VERSION}"` in `build.sh`.
    4. Run `./common-files/build-termux-docker.sh login ./scripts/setup-termux.sh`, `sudo chown -R 1000:1000 tur`, then `./common-files/build-termux-docker.sh login ./build-package.sh -I blender5-fast`.
    5. Extract built `output/blender5-fast_*.deb` via `dpkg-deb -x`, run `python3 scripts/verify-armv80.py <dir>/data/data/com.termux/files/usr/bin/blender-*` (HARD CI GATE — fail on any non-zero exit!).
    6. In-container smoke test: install the built `.deb` inside `termux-docker` (`apt-get install -y` / `dpkg -i`) and run `blender-${BV} --version` + `blender-${BV} -b --factory-startup --python-expr "import bpy; assert bpy.app.version[:2] == (${MAJ}, ${MIN}); print('SMOKE_OK', bpy.app.version_string)"` (also assert no `ArchWarn` / `SIGILL`!).
    7. Compute `SHA256SUMS.txt`, upload workflow artifact (`always()`), and if `publish_release == true`, create/update GitHub Release `blender-v${BLENDER_VERSION}` via `gh release` (`--clobber`) with release notes summarizing build flags, binary size, and install command.
  - Independent `build-mesa` job (`if: inputs.build_mesa == true`) on `ubuntu-26.04-arm`:
    1. Same `termux-docker` setup, runs `bash packages/mesa-fast/apply-mesa-o3.sh tur/packages/mesa/build.sh`, builds `./build-package.sh -I mesa`, verifies `libgallium-*.so` and `libvulkan_lvp.so` with `verify-armv80.py`, uploads artifact & attaches `.deb` + checksum to release `blender-v${BLENDER_VERSION}` if `publish_release == true`.
  - `check-upstream.yml`:
    - `schedule: [{ cron: '0 6 * * 1' }]` + `workflow_dispatch`.
    - Job `detect`: runs `git ls-remote --tags --refs https://projects.blender.org/blender/blender.git 'refs/tags/v5.*' | python3 scripts/pick-latest-tag.py`, checks `gh release view "blender-v$VER"`, outputs `should_build=true|false` and `version`.
    - Job `trigger` (`needs: detect`, `if: needs.detect.outputs.should_build == 'true'`): `uses: ./.github/workflows/build.yml` with `blender_version: ${{ needs.detect.outputs.version }}`, `publish_release: true`, `permissions: { contents: write }`.

- [ ] **Step 6: Validate workflow YAML syntax and structure**
  Run:
  ```bash
  python3 -c "import yaml, glob; [yaml.safe_load(open(f)) for f in glob.glob('.github/workflows/*.yml')]; print('YAML_OK')"
  ```
  (Use `python3` stdlib fallback if PyYAML isn't installed, or install/check via `python3 -c` — verify `PyYAML` is installed since Blender uses `libyaml-cpp` or check cleanly).
  Expected: `YAML_OK`.

- [ ] **Step 7: Commit**
  `git add scripts/pick-latest-tag.py tests/test_pick_latest_tag.py .github/workflows/ && git commit -m "feat: add GitHub Actions ARM64 build pipeline and weekly upstream checker"`

---

### Task 5: Phone Installer (`scripts/install.sh`), README, and Local Wrapper Upgrade

**Files:**
- Create: `scripts/install.sh`
- Create: `README.md`
- Modify: `/data/data/com.termux/files/home/.local/bin/blender-5.2` (and keep symlink `~/.local/bin/blender -> blender-5.2`, or rename launcher to `~/.local/bin/blender` + symlink `~/.local/bin/blender-5.2 -> blender` — keep BOTH working cleanly!)
- Test: `tests/test_install_and_wrapper.py`

**Interfaces:**
- Consumes: GitHub Release assets (`blender5-fast_*.deb`, optional `mesa_*.deb`, `SHA256SUMS.txt`) from `andryan0001/termux-blender`.
- Produces:
  - `scripts/install.sh [--version <5.3.0|latest>] [--mesa] [--dry-run] [--repo <owner/name>] [--local-dir <dir>]`
    - Downloads release assets (or reads from `--local-dir` for offline/unit testing), verifies `sha256sum -c` strictly BEFORE touching `apt`/`dpkg`, installs via `apt install -y`, prints `apt-mark hold mesa` reminder when `--mesa` is used, and copies tuned `userpref.blend` to `~/.config/blender/<BV>/config/` if absent.
  - Updated `~/.local/bin/blender` wrapper:
    - Auto-detects newest installed native `/data/data/com.termux/files/usr/bin/blender-5.3` (runs **without** `LD_PRELOAD=liblse_emu.so`!) and falls back to `/data/data/com.termux/files/usr/bin/blender-5.2` + `liblse_emu.so` when `blender-5.3` is not installed (or when invoked explicitly as `blender-5.2` or with `--blender-bin <path>`!).
    - Preserves 100% of existing flags (`--hq`, `--replace`, `--multi`, `--backend`, `--threads`, `--lse-stats`, `--cli-help`, and untouched headless `-b` passthrough for `run_in_blender.py`).

- [ ] **Step 1: Write failing tests in `tests/test_install_and_wrapper.py`**
  - `test_install_aborts_on_bad_sha256`: create a temp `--local-dir` with dummy `.deb` and mismatched `SHA256SUMS.txt` → `bash scripts/install.sh --local-dir <dir> --dry-run` MUST exit non-zero and print checksum failure.
  - `test_install_passes_valid_sha256_dry_run`: matching `SHA256SUMS.txt` + `--dry-run` exits `0` and prints planned `apt install` command without executing `apt`.
  - `test_wrapper_selects_native_53_without_lse_and_falls_back_to_52_with_lse`: test the wrapper's binary-selection + `LD_PRELOAD` logic via `--print-cmd` / dry-run env var `BLENDER_WRAPPER_DRY_RUN=1`:
    - With fake `blender-5.3` present → selects `blender-5.3` and does NOT add `liblse_emu.so` to `LD_PRELOAD`.
    - Without `blender-5.3` → selects `/data/data/com.termux/files/usr/bin/blender-5.2` and DOES preload `liblse_emu.so`.
    - Explicit invocation as `blender-5.2` → always runs `blender-5.2` + `liblse_emu.so`.

- [ ] **Step 2: Run tests to verify failure**
  Run: `python3 -m unittest tests/test_install_and_wrapper.py -v`
  Expected: FAIL (missing `scripts/install.sh` and wrapper dry-run support).

- [ ] **Step 3: Implement `scripts/install.sh`, `README.md`, and update `~/.local/bin/blender-5.2`**
  Ensure `bash -n` passes on both scripts, keep `~/.local/bin/blender` symlinked cleanly, and verify existing `blender --version` and `run_in_blender.py --which` still work identically right now before `5.3` is installed.

- [ ] **Step 4: Run tests and live local regression check**
  Run:
  ```bash
  python3 -m unittest discover -s tests -v
  blender --version
  python3 "$HOME/.gemini/config/skills/blender-core/scripts/run_in_blender.py" --which
  ```
  Expected: ALL unit tests PASS, `blender --version` outputs `Blender 5.2.2 LTS`, `run_in_blender.py --which` outputs `/data/data/com.termux/files/home/.local/bin/blender`.

- [ ] **Step 5: Commit**
  `git add scripts/install.sh README.md tests/test_install_and_wrapper.py && git commit -m "feat: add phone installer, docs, and wrapper tests"`

---

### Task 6: Create Public GitHub Repo, Run Live ARM64 CI Build (`5.3.0`), and Verify Release

**Files:**
- Remote: `https://github.com/andryan0001/termux-blender` (public repo)
- Modify (only if CI surfaces a `5.3.0` build/link delta): `packages/blender5-fast/build.sh` or `packages/blender5-fast/*.patch`

**Interfaces:**
- Consumes: All files committed in Tasks 1–5; authenticated `gh` CLI (`andryan0001`).
- Produces:
  - Live public repo `andryan0001/termux-blender`
  - Green GitHub Actions `build.yml` run for `5.3.0` (passing ARMv8.0-A ISA verification + in-container `bpy` smoke test)
  - Published GitHub Release `blender-v5.3.0` containing `blender5-fast_5.3.0_aarch64.deb` + `SHA256SUMS.txt`.

- [ ] **Step 1: Create public GitHub repo and push `master`**
  Run: `gh repo create andryan0001/termux-blender --public --source=. --remote=origin --push`
  Expected: repo created and `master` pushed cleanly.

- [ ] **Step 2: Trigger ARM64 build for Blender `5.3.0`**
  Run: `gh workflow run build.yml -f blender_version=5.3.0 -f build_mesa=false -f publish_release=true`
  Wait for workflow run to appear (`gh run list -L 3`) and monitor progress.

- [ ] **Step 3: Inspect CI logs and fix any `5.3.0` upstream compile/patch issues if needed**
  If the first CI run fails on a CMake/C++ delta in `5.3.0` (e.g. a changed header/library version or missing transitive dep), inspect the exact error via `gh run view <id> --log-failed`, commit a targeted fix, re-run `scripts/check-patches.sh v5.3.0` + `unittest`, push, and re-trigger `build.yml` until green.

- [ ] **Step 4: Verify published GitHub Release and install/benchmark on phone (with user confirmation if desired, or verify `install.sh --dry-run` against live release)**
  Run:
  ```bash
  gh release view blender-v5.3.0
  bash scripts/install.sh --version 5.3.0 --dry-run
  ```
  Expected: Release `blender-v5.3.0` contains `.deb` + `SHA256SUMS.txt`, and `install.sh --dry-run` resolves and verifies the live release assets cleanly.
