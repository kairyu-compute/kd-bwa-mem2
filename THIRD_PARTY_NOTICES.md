# Third-Party Notices for kd-bwa-mem2 (DobermanMap)

`kd-bwa-mem2` (`DobermanMap 0.1.0rc1`) is a derivative of upstream `bwa-mem2/bwa-mem2` (`v2.3`, commit `7aa5ff6c3330490e5629ab9b7327683d2dce02d6`), licensed under the MIT License.

## Upstream Project

- **Project**: `bwa-mem2/bwa-mem2` (`https://github.com/bwa-mem2/bwa-mem2`)
- **Pinned release**: `v2.3` (`7aa5ff6c3330490e5629ab9b7327683d2dce02d6`)
- **License**: MIT License (preserved verbatim in `LICENSE`)
- **Copyright**: `Copyright (C) 2019 Intel Corporation, Heng Li` (with upstream components derived from BWA, `Copyright (C) 2008 Genome Research Ltd`, `Copyright (C) 2011 Broad Institute`, and `klib`/`ksw`, `Copyright (c) Attractive Chaos`).

## Bundled Third-Party Components

- **`ext/safestringlib`** (vendored from upstream submodule `https://github.com/intel/safestringlib`, commit `245c4b8cff1d2e7338b7f3a82828fc8e72b29549`):
  - **License**: MIT License (`ext/safestringlib/LICENSE` and `ext/safestringlib/LICENSE&COPYING.txt` preserved verbatim).
  - **Copyright**: `Copyright (c) 2014-2018 Intel Corporation` and `Copyright (C) 2012, 2013 Cisco Systems`.
  - **Local portability change**: Updated `ext/safestringlib/makefile` to pass `-DSTDC_HEADERS` for C99/C11 `<stdlib.h>` conformance on Apple Clang and guard GNU `ld` `-z` flags to Linux only.
- **`src/sais.h`** (Yuta Mori's SA-IS suffix array construction header, bundled in upstream `bwa-mem2 v2.3`): MIT License (`Copyright (c) 2008-2010 Yuta Mori`).
- **`src/kseq.h`, `src/khash.h`, `src/ksort.h`, `src/kbtree.h`, `src/kvec.h`, `src/kstring.{h,cpp}`, `src/ksw.{h,cpp}`** (`klib`, bundled in upstream `bwa-mem2 v2.3`): MIT License.

## Build-Time and Linked Libraries

- **`SIMDe` (`simd-everywhere/simde`)** (ARM64 builds only, header-only compile-time dependency, zero runtime shared library linkage): MIT License (`https://github.com/simd-everywhere/simde`, Homebrew `0.8.2` on macOS / `libsimde-dev` on Ubuntu 24.04 ARM64). Used to lower SSE2/SSSE3/SSE4.1 intrinsics in `bandedSWA`, `ksw`, and `kswv` directly to native ARM64 NEON instructions.
- **`zlib`**: zlib License (`https://zlib.net/`). Used for gzipped FASTQ/FASTA reading via `kseq.h`.
- **System C/C++ runtime, math, and POSIX threads (`libSystem` / `libc++` / `libstdc++` / `libm` / `pthread`)**: Platform system libraries.
