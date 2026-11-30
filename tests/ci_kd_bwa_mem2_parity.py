#!/usr/bin/env python3
"""Differential SAM alignment parity suite for kd-bwa-mem2 0.1.0rc1 (DobermanMap)."""

from __future__ import annotations

import argparse
import gzip
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def revcomp(seq: str) -> str:
    return seq.translate(str.maketrans("ACGTNacgtn", "TGCANtgcan"))[::-1]


def mutate_seq(rng: random.Random, seq: str, sub_rate: float = 0.015, indel_rate: float = 0.004) -> str:
    bases = "ACGT"
    out: list[str] = []
    for c in seq:
        r = rng.random()
        if r < indel_rate:
            continue
        if r < 2 * indel_rate:
            out.append(c)
            out.append(rng.choice(bases))
        elif r < 2 * indel_rate + sub_rate:
            out.append(rng.choice([b for b in bases if b != c]))
        else:
            out.append(c)
    return "".join(out)


def generate_synthetic_dataset(tmp: Path, seed: int = 2026) -> tuple[Path, Path, Path]:
    """Generate a 2-contig 160 kbp reference and 2,000 paired reads (SNVs, indels, splits, unmapped)."""
    rng = random.Random(seed)
    bases = "ACGT"
    chr1 = "".join(rng.choice(bases) for _ in range(100000))
    chr2 = "".join(rng.choice(bases) for _ in range(60000))
    # Embed a duplicated repeat block to exercise secondary/XA/mate-rescue paths
    repeat = chr1[20000:22000]
    chr2 = chr2[:15000] + repeat + chr2[17000:]
    contigs = [("chr1", chr1), ("chr2", chr2)]

    ref_fa = tmp / "ref.fa"
    with ref_fa.open("w", encoding="ascii") as fh:
        for name, seq in contigs:
            fh.write(f">{name}\n")
            for i in range(0, len(seq), 80):
                fh.write(seq[i : i + 80] + "\n")

    r1_fq = tmp / "reads_r1.fastq.gz"
    r2_fq = tmp / "reads_r2.fastq.gz"
    with gzip.open(r1_fq, "wt", encoding="ascii") as f1, gzip.open(r2_fq, "wt", encoding="ascii") as f2:
        for i in range(2000):
            mode = i % 20
            cname, seq = contigs[i % 2]
            if mode == 0:
                # Chimeric / split read across chr1 and chr2
                s1 = chr1[5000 + (i % 500) : 5075 + (i % 500)] + chr2[5000 + (i % 500) : 5075 + (i % 500)]
                s2 = revcomp(chr1[5300 + (i % 500) : 5450 + (i % 500)])
            elif mode == 1:
                # Unmapped random read + mapped mate (mate rescue stress)
                pos = rng.randint(500, len(seq) - 800)
                s1 = "".join(rng.choice(bases) for _ in range(150))
                s2 = mutate_seq(rng, revcomp(seq[pos : pos + 150]), 0.01, 0.0)[:150]
            elif mode == 2:
                # High-error read with indels
                pos = rng.randint(500, len(seq) - 800)
                frag = seq[pos : pos + 380]
                s1 = mutate_seq(rng, frag[:165], 0.03, 0.01)[:150]
                s2 = mutate_seq(rng, revcomp(frag[-165:]), 0.03, 0.01)[:150]
            else:
                pos = rng.randint(500, len(seq) - 800)
                frag_len = rng.randint(280, 480)
                frag = seq[pos : pos + frag_len]
                s1 = mutate_seq(rng, frag[:160], 0.012, 0.004)[:150]
                s2 = mutate_seq(rng, revcomp(frag[-160:]), 0.012, 0.004)[:150]
            q1 = "I" * len(s1)
            q2 = "I" * len(s2)
            f1.write(f"@pair_{i:05d}\n{s1}\n+\n{q1}\n")
            f2.write(f"@pair_{i:05d}\n{s2}\n+\n{q2}\n")

    return ref_fa, r1_fq, r2_fq


def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (rc={proc.returncode}): {' '.join(cmd)}\n"
            f"STDERR:\n{proc.stderr[:2000]}"
        )
    return proc


def normalize_sam(text: str, strip_bwa0718_tags: bool = False) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        if line.startswith("@PG"):
            continue
        if strip_bwa0718_tags and line.startswith("@HD"):
            continue
        if strip_bwa0718_tags and not line.startswith("@"):
            cols = line.split("\t")
            # bwa 0.7.18+ added MQ:i:<mapq> optional tag; bwa-mem2 targets bwa 0.7.17 (-DV17=1)
            cols = [c for c in cols if not c.startswith("MQ:i:")]
            line = "\t".join(cols)
        out.append(line)
    return out


def assert_zero_sam_diffs(label: str, ref_sam: str, cand_sam: str, strip_bwa0718_tags: bool = False) -> None:
    a = normalize_sam(ref_sam, strip_bwa0718_tags=strip_bwa0718_tags)
    b = normalize_sam(cand_sam, strip_bwa0718_tags=strip_bwa0718_tags)
    if a != b:
        diffs = sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
        first = ""
        for idx, (x, y) in enumerate(zip(a, b)):
            if x != y:
                first = f"\n  first diff line {idx}:\n    REF : {x[:240]}\n    CAND: {y[:240]}"
                break
        raise AssertionError(
            f"[{label}] SAM mismatch: {diffs} diff(s) (ref={len(a)} lines, cand={len(b)} lines){first}"
        )
    n_aln = sum(1 for l in b if not l.startswith("@"))
    print(f"PASS [{label}]: {n_aln} SAM alignment records, 0 diffs")


def main() -> int:
    parser = argparse.ArgumentParser(description="Differential SAM parity suite for kd-bwa-mem2")
    parser.add_argument("--kd-bwa-mem2", type=Path, required=True, help="Path to kd-bwa-mem2 binary")
    parser.add_argument("--stock-bwamem2", type=Path, default=None, help="Optional stock bwa-mem2 v2.3 binary (x86-64 CI)")
    parser.add_argument("--bwa", type=str, default=None, help="Optional bwa binary for cross-arch reference parity")
    parser.add_argument("--fixture-dir", type=Path, default=None, help="Optional Canidae fixture dir")
    args = parser.parse_args()

    kd = args.kd_bwa_mem2.resolve()
    stock = args.stock_bwamem2.resolve() if args.stock_bwamem2 else None
    bwa_bin = shutil.which(args.bwa) if args.bwa else None
    if args.bwa and bwa_bin is None:
        raise FileNotFoundError(f"Requested --bwa binary not found: {args.bwa}")

    passed = 0

    # 1. Identity & doctor
    ver = run_cmd([str(kd), "--version"]).stdout.strip()
    assert ver.startswith("kd-bwa-mem2 0.1.0rc1 (bwa-mem2 2.3)"), f"Unexpected version: {ver!r}"
    print(f"PASS [version]: {ver}")
    passed += 1

    doc = run_cmd([str(kd), "--doctor"]).stdout
    assert "simd_backend:" in doc and "simd_width8:" in doc and "memory_budget_mode: advisory" in doc
    print(f"PASS [doctor]: {' | '.join(doc.strip().splitlines())}")
    passed += 1

    # 2. Invalid --memory-budget rejection
    for bad in ["0", "-4G", "32M", "not_a_size", "100ZB"]:
        p = run_cmd([str(kd), "mem", "--memory-budget", bad, "ref.fa", "r1.fq"], check=False)
        assert p.returncode != 0, f"Invalid budget {bad!r} unexpectedly succeeded"
    print("PASS [invalid_memory_budget]: all 5 rejected with non-zero exit")
    passed += 1

    with tempfile.TemporaryDirectory(prefix="kd_bwamem2_parity_") as td:
        tmp = Path(td)
        ref_fa, r1_fq, r2_fq = generate_synthetic_dataset(tmp)

        # Build kd-bwa-mem2 index
        run_cmd([str(kd), "index", str(ref_fa)])
        print("PASS [kd_index]: built FM-index cleanly")
        passed += 1

        if bwa_bin:
            run_cmd([bwa_bin, "index", str(ref_fa)])

        # Run kd-bwa-mem2 SE and PE (t=1 and t=4 with fixed -K)
        kd_se_t1 = run_cmd([str(kd), "mem", "-t", "1", "-K", "1000000", str(ref_fa), str(r1_fq)])
        assert "@PG\tID:kd-bwa-mem2\tPN:kd-bwa-mem2\tVN:0.1.0rc1" in kd_se_t1.stdout
        kd_se_t4 = run_cmd([str(kd), "mem", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq)])
        assert_zero_sam_diffs("se_mt_determinism_t1_vs_t4", kd_se_t1.stdout, kd_se_t4.stdout)
        passed += 1

        kd_pe_t1 = run_cmd([str(kd), "mem", "-t", "1", "-K", "1000000", str(ref_fa), str(r1_fq), str(r2_fq)])
        kd_pe_t4 = run_cmd([str(kd), "mem", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq), str(r2_fq)])
        assert_zero_sam_diffs("pe_mt_determinism_t1_vs_t4", kd_pe_t1.stdout, kd_pe_t4.stdout)
        passed += 1

        # Advisory --memory-budget 256M (auto -K = 1000000 for headroom < 256M -> exact parity with -K 1000000!)
        kd_pe_b256 = run_cmd([str(kd), "mem", "--memory-budget", "256M", "-t", "4", str(ref_fa), str(r1_fq), str(r2_fq)])
        assert "[M::kd_bwa_mem2_budget] mode=advisory budget=256M" in kd_pe_b256.stderr
        assert "threads=4 (user)" in kd_pe_b256.stderr
        assert "chunk_K=1000000 (auto)" in kd_pe_b256.stderr
        assert_zero_sam_diffs("pe_memory_budget_256M_vs_K1M", kd_pe_t4.stdout, kd_pe_b256.stdout)
        passed += 1

        # Advisory --memory-budget with explicit -K override preserved
        kd_se_b512_k = run_cmd([str(kd), "mem", "--memory-budget=512M", "-K", "1000000", str(ref_fa), str(r1_fq)])
        assert "chunk_K=1000000 (user)" in kd_se_b512_k.stderr
        assert_zero_sam_diffs("se_memory_budget_512M_user_K", kd_se_t1.stdout, kd_se_b512_k.stdout)
        passed += 1

        # Cross-check against stock bwa-mem2 v2.3 (exact 0 SAM diffs, all tags!) on x86-64 CI
        if stock is not None:
            stock_ref = tmp / "stock_ref.fa"
            shutil.copy2(ref_fa, stock_ref)
            run_cmd([str(stock), "index", str(stock_ref)])
            st_se = run_cmd([str(stock), "mem", "-t", "4", "-K", "1000000", str(stock_ref), str(r1_fq)])
            assert_zero_sam_diffs("se_vs_stock_bwamem2_v2.3", st_se.stdout, kd_se_t4.stdout, strip_bwa0718_tags=False)
            passed += 1

            st_pe = run_cmd([str(stock), "mem", "-t", "4", "-K", "1000000", str(stock_ref), str(r1_fq), str(r2_fq)])
            assert_zero_sam_diffs("pe_vs_stock_bwamem2_v2.3", st_pe.stdout, kd_pe_t4.stdout, strip_bwa0718_tags=False)
            passed += 1

            # Also verify secondary/softclip flags (-Y -M)
            st_pe_ym = run_cmd([str(stock), "mem", "-Y", "-M", "-t", "4", "-K", "1000000", str(stock_ref), str(r1_fq), str(r2_fq)])
            kd_pe_ym = run_cmd([str(kd), "mem", "-Y", "-M", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq), str(r2_fq)])
            assert_zero_sam_diffs("pe_YM_vs_stock_bwamem2_v2.3", st_pe_ym.stdout, kd_pe_ym.stdout, strip_bwa0718_tags=False)
            passed += 1

        # Cross-check against stock bwa (0.7.17-0.7.19) on ARM64 & x86-64
        if bwa_bin is not None:
            bwa_se = run_cmd([bwa_bin, "mem", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq)])
            assert_zero_sam_diffs("se_vs_bwa_reference", bwa_se.stdout, kd_se_t4.stdout, strip_bwa0718_tags=True)
            passed += 1

            bwa_pe = run_cmd([bwa_bin, "mem", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq), str(r2_fq)])
            assert_zero_sam_diffs("pe_vs_bwa_reference", bwa_pe.stdout, kd_pe_t4.stdout, strip_bwa0718_tags=True)
            passed += 1

            bwa_pe_ym = run_cmd([bwa_bin, "mem", "-Y", "-M", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq), str(r2_fq)])
            kd_pe_ym = run_cmd([str(kd), "mem", "-Y", "-M", "-t", "4", "-K", "1000000", str(ref_fa), str(r1_fq), str(r2_fq)])
            assert_zero_sam_diffs("pe_YM_vs_bwa_reference", bwa_pe_ym.stdout, kd_pe_ym.stdout, strip_bwa0718_tags=True)
            passed += 1

        # Optional local Canidae 20 Mbp genome + 250k short reads parity + index RAM warning check
        if args.fixture_dir is not None:
            g4c = args.fixture_dir / "genome_4c.fa"
            rs = args.fixture_dir / "reads_short.fastq.gz"
            if g4c.exists() and rs.exists():
                idx_ref = tmp / "genome_4c.fa"
                shutil.copy2(g4c, idx_ref)
                run_cmd([str(kd), "index", str(idx_ref)])
                kd_g4c = run_cmd([str(kd), "mem", "-t", "4", "-K", "10000000", str(idx_ref), str(rs)])
                # Also verify index-exceeds-budget warning (20 Mbp index is ~80 MiB > 64M budget!)
                kd_g4c_warn = run_cmd([str(kd), "mem", "--memory-budget", "64M", "-K", "10000000", "-t", "4", str(idx_ref), str(rs)])
                assert "[W::kd_bwa_mem2_budget] warning: resident FM-index" in kd_g4c_warn.stderr, (
                    f"Expected index RAM warning on 64M budget, got:\n{kd_g4c_warn.stderr}"
                )
                assert_zero_sam_diffs("fixture_250k_budget_64M_warn", kd_g4c.stdout, kd_g4c_warn.stdout)
                passed += 1
                if bwa_bin is not None:
                    run_cmd([bwa_bin, "index", str(idx_ref)])
                    bwa_g4c = run_cmd([bwa_bin, "mem", "-t", "4", "-K", "10000000", str(idx_ref), str(rs)])
                    assert_zero_sam_diffs("fixture_250k_vs_bwa", bwa_g4c.stdout, kd_g4c.stdout, strip_bwa0718_tags=True)
                    passed += 1

    print(f"\nALL {passed} kd-bwa-mem2 differential SAM parity checks PASSED with 0 diffs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
