#!/usr/bin/env python3
"""Run one chunk of a render command and report timing.

The command comes from the workflow input as a template with placeholders:
  {start} {end} {out} {frame}

If {frame} appears in the template the chunk is rendered frame by frame, one
invocation per frame, which suits renderers that take a single frame per run.
Otherwise the command runs once for the whole chunk.
Nothing about the scene is hard-coded here.
"""
import argparse
import os
import subprocess
import sys
import time


def run_once(cmd: str, log_path: str) -> float:
    t0 = time.time()
    with open(log_path, "w") as log:
        rc = subprocess.run(cmd, shell=True, stdout=log, stderr=subprocess.STDOUT).returncode
    wall = time.time() - t0
    if rc != 0:
        sys.stderr.write("renderer exited non-zero\n")
        with open(log_path, "r", errors="replace") as log:
            sys.stderr.write(log.read()[-4000:])
        raise SystemExit(rc)
    return wall


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cmd", required=True, help="renderer command template")
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--end", type=int, required=True)
    p.add_argument("--out", required=True, help="output directory")
    p.add_argument("--log", default="/tmp/render.log")
    a = p.parse_args()

    os.makedirs(a.out, exist_ok=True)
    frames = a.end - a.start + 1
    base = a.cmd.replace("{out}", a.out)

    if "{frame}" in base:
        per_frame = []
        for f in range(a.start, a.end + 1):
            cmd = base.replace("{frame}", str(f)).replace("{start}", str(a.start)).replace("{end}", str(a.end))
            wall = run_once(cmd, a.log)
            per_frame.append(wall)
            print(f"FRAME {f} {wall:.2f}s", flush=True)
        total = sum(per_frame)
        print(f"TIMING frames={frames} wall_s={total:.2f} sec_per_frame={total / frames:.2f} "
              f"min={min(per_frame):.2f} max={max(per_frame):.2f}")
    else:
        cmd = base.replace("{start}", str(a.start)).replace("{end}", str(a.end))
        wall = run_once(cmd, a.log)
        print(f"TIMING frames={frames} wall_s={wall:.2f} sec_per_frame={wall / frames:.2f}")

    written = len([f for f in os.listdir(a.out) if not f.startswith(".")])
    print(f"files={written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
