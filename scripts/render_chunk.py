#!/usr/bin/env python3
"""Run one chunk of a render command and report timing.

The command comes from the workflow input as a template with placeholders:
  {start} {end} {out}   e.g. blender -b scene.blend -o {out}/frame_#### -s {start} -e {end} -a
Nothing about the scene is hard-coded here.
"""
import argparse
import os
import subprocess
import sys
import time


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cmd", required=True, help="renderer command template")
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--end", type=int, required=True)
    p.add_argument("--out", required=True, help="output directory")
    p.add_argument("--log", default="/tmp/render.log")
    a = p.parse_args()

    os.makedirs(a.out, exist_ok=True)
    cmd = a.cmd.replace("{start}", str(a.start)).replace("{end}", str(a.end)).replace("{out}", a.out)
    frames = a.end - a.start + 1

    t0 = time.time()
    with open(a.log, "w") as log:
        rc = subprocess.run(cmd, shell=True, stdout=log, stderr=subprocess.STDOUT).returncode
    wall = time.time() - t0

    if rc != 0:
        sys.stderr.write("renderer exited non-zero\n")
        with open(a.log, "r", errors="replace") as log:
            sys.stderr.write(log.read()[-4000:])
        return rc

    written = len([f for f in os.listdir(a.out) if not f.startswith(".")])
    print(f"TIMING frames={frames} wall_s={wall:.2f} sec_per_frame={wall / frames:.2f} files={written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
