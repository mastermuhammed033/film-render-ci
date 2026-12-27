#!/usr/bin/env python3
"""Split a frame range into matrix chunks and emit a GitHub Actions matrix."""
import argparse
import json
import os


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--end", type=int, required=True)
    p.add_argument("--chunk", type=int, required=True)
    p.add_argument("--max-jobs", type=int, default=20)
    a = p.parse_args()

    if a.end < a.start:
        raise SystemExit("end_frame must be >= start_frame")
    if a.chunk < 1:
        raise SystemExit("chunk_size must be >= 1")

    frames = list(range(a.start, a.end + 1))
    chunks = [frames[i:i + a.chunk] for i in range(0, len(frames), a.chunk)]
    if len(chunks) > a.max_jobs:
        raise SystemExit(f"{len(chunks)} jobs exceeds max-jobs {a.max_jobs}")

    include = [
        {"index": i + 1, "start": c[0], "end": c[-1], "count": len(c)}
        for i, c in enumerate(chunks)
    ]
    matrix = {"include": include}
    print(f"jobs={len(include)} frames={len(frames)} chunk={a.chunk}")
    line = f"matrix={json.dumps(matrix, separators=(',', ':'))}"
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    else:
        print(line)


if __name__ == "__main__":
    main()
