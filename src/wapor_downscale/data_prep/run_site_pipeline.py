"""Multi-site data pipeline launcher.

For each config name, runs the data-prep steps in order:
    download_wapor_l3 -> L3 labels (skipped if --no-l3)
    download_wapor_l2 -> L2 predictors
    fetch_s2_gee      -> S2 GEE composites (tile=1x1 by default; bump if AOI is large)
    build_stack       -> per-dekad stack assembly (with --min-bands)

Run as:
    python -m wapor_downscale.data_prep.run_site_pipeline awa gez odn
    # or by path:
    python src/wapor_downscale/data_prep/run_site_pipeline.py awa gez odn
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[0]))
from common import REPO_ROOT

# Directory holding the sibling step modules.
HERE = Path(__file__).resolve().parent


def run_step(name: str, cmd: list[str], log_path: Path) -> int:
    print(f"\n[STEP {name}] {' '.join(str(c) for c in cmd)}")
    print(f"          log -> {log_path}")
    t0 = time.time()
    with log_path.open("w", encoding="utf-8") as logf:
        proc = subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, check=False)
    print(f"[STEP {name}] rc={proc.returncode}  ({time.time()-t0:.1f}s)")
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("configs", nargs="+", help="Config names without .yaml (e.g., awa gez odn)")
    ap.add_argument("--no-l3", action="store_true",
                    help="Skip the L3 labels step. Use for pure-inference setups.")
    ap.add_argument("--tile-cols", type=int, default=1)
    ap.add_argument("--tile-rows", type=int, default=1)
    args = ap.parse_args()

    py = sys.executable
    overall_t0 = time.time()

    for cfg_name in args.configs:
        site_dir = REPO_ROOT / "data" / cfg_name
        site_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n{'='*70}\n  SITE: {cfg_name}  ({REPO_ROOT / 'configs' / (cfg_name + '.yaml')})\n{'='*70}")

        if not args.no_l3:
            rc = run_step("l3", [py, str(HERE / "download_wapor_l3.py"), "--config", cfg_name],
                          site_dir / "l3.log")
            if rc != 0:
                print(f"[FATAL] L3 step failed for {cfg_name}; aborting this site")
                continue

        rc = run_step("l2", [py, str(HERE / "download_wapor_l2.py"), "--config", cfg_name],
                      site_dir / "l2.log")
        if rc != 0:
            print(f"[FATAL] L2 step failed for {cfg_name}; aborting this site")
            continue

        rc = run_step("s2",
                      [py, str(HERE / "fetch_s2_gee.py"), "--config", cfg_name,
                       "--tile-cols", str(args.tile_cols), "--tile-rows", str(args.tile_rows)],
                      site_dir / "s2.log")
        # rc!=0 (GEE quota timeouts) is recoverable — partial S2 still useful

        rc = run_step("stack",
                      [py, str(HERE / "build_stack.py"), "--config", cfg_name, "--min-bands"],
                      site_dir / "stack.log")
        if rc != 0:
            print(f"[WARN] stack step returned rc={rc} for {cfg_name}; check log")

    print(f"\n{'='*70}\n[ALL DONE] total {(time.time()-overall_t0)/60:.1f} min")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
