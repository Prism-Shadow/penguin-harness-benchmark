#!/usr/bin/env python3
"""Verify or rebuild byte-content-identical DGM state artifacts under experiments/dgm-gdpevo-essential-3scenarios/."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATE = "20261214"
SCENARIOS = ("coverage-review", "service-ticket-resolution", "financial-control")
HYGIENE_RE = re.compile(
    r"(/home/" + "yichen" + r"|1786[345]|172\.17\.0\.1|100\.64\.|sk-[A-Za-z0-9]{20,}|wb-[A-Za-z0-9]{16,})"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_tar_members(tar_path: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    with tarfile.open(tar_path, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile():
                out[m.name] = tf.extractfile(m).read()
    return out


def verify() -> None:
    for s in SCENARIOS:
        init_dir = ROOT / f"gdpevo-essential-{s}-dgm-initial-wuddy-deepseek-flash-1017-{DATE}"
        evo_dir = ROOT / f"gdpevo-essential-{s}-dgm-evolved-wuddy-deepseek-flash-1017-{DATE}"

        # 1. Verify SHA256SUMS and package directory parity
        for exp_dir, pkg_name in ((init_dir, "h0-package"), (evo_dir, "frozen-package")):
            sums_file = exp_dir / "states" / "SHA256SUMS"
            assert sums_file.is_file(), f"Missing {sums_file}"
            for line in sums_file.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                digest, fname = line.split()
                tpath = exp_dir / "states" / fname
                assert sha256_bytes(tpath.read_bytes()) == digest, f"Checksum mismatch: {tpath}"

            target_tar = exp_dir / "states" / ("h0-state.tar.gz" if pkg_name == "h0-package" else "frozen-state.tar.gz")
            tar_members = read_tar_members(target_tar)
            pkg_dir = exp_dir / "states" / pkg_name
            disk_members = {
                p.relative_to(pkg_dir).as_posix(): p.read_bytes()
                for p in sorted(pkg_dir.rglob("*"))
                if p.is_file()
            }
            assert tar_members == disk_members, f"Package vs tar mismatch in {exp_dir}"

        # 2. Verify parity flags
        h0_sha = sha256_bytes((init_dir / "states" / "h0-state.tar.gz").read_bytes())
        fr_sha = sha256_bytes((evo_dir / "states" / "frozen-state.tar.gz").read_bytes())
        if s == "coverage-review":
            assert h0_sha != fr_sha, "coverage-review frozen must differ from H_0"
        else:
            assert h0_sha == fr_sha, f"{s} selected v1 (H_0), so frozen must match H_0"

        # 3. Verify Test harness read traces (15/15 per arm)
        for exp_dir in (init_dir, evo_dir):
            tpath = exp_dir / "traces" / "test-harness-reads.jsonl"
            rows = [json.loads(l) for l in tpath.read_text(encoding="utf-8").splitlines() if l.strip()]
            assert len(rows) == 15, f"{tpath}: expected 15 rows, got {len(rows)}"
            assert all(r["harness_read_count"] >= 1 for r in rows), f"{tpath}: missing harness read"

        # 4. Verify DGM evolution trace
        evo_trace = evo_dir / "traces" / "dgm-evolution-trace.jsonl"
        evo_events = [json.loads(l) for l in evo_trace.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert any(e["event"] == "dgm_freeze" for e in evo_events), f"Missing freeze event in {evo_trace}"

    # 5. Hygiene check across all staged files & tarballs
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        if p.name.endswith(".tar.gz"):
            for mname, data in read_tar_members(p).items():
                txt = data.decode("utf-8", errors="replace")
                m = HYGIENE_RE.search(txt)
                assert not m, f"Hygiene leak in {p}:{mname}: {m.group(0)}"
        else:
            txt = p.read_text(encoding="utf-8", errors="replace")
            m = HYGIENE_RE.search(txt)
            assert not m, f"Hygiene leak in {p}: {m.group(0)}"

    print("BUILD_STATES VERIFY OK: 6 experiments, all SHA256SUMS, 90/90 test reads, evolution traces, 0 hygiene hits")


def build_roundtrip() -> None:
    for s in SCENARIOS:
        evo_dir = ROOT / f"gdpevo-essential-{s}-dgm-evolved-wuddy-deepseek-flash-1017-{DATE}"
        pkg_dir = evo_dir / "states" / "frozen-package"
        orig_members = read_tar_members(evo_dir / "states" / "frozen-state.tar.gz")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for p in sorted(pkg_dir.rglob("*")):
                arcname = p.relative_to(pkg_dir).as_posix()
                tf.add(p, arcname=arcname, recursive=False)
        rebuilt_members: dict[str, bytes] = {}
        buf.seek(0)
        with tarfile.open(fileobj=buf, mode="r:gz") as tf:
            for m in tf.getmembers():
                if m.isfile():
                    rebuilt_members[m.name] = tf.extractfile(m).read()
        assert orig_members == rebuilt_members, f"Build roundtrip mismatch in {s}"
    print("BUILD_STATES BUILD ROUNDTRIP OK: 100% identical member contents")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=("verify", "build"))
    args = ap.parse_args()
    if args.action == "verify":
        verify()
    else:
        build_roundtrip()


if __name__ == "__main__":
    main()
