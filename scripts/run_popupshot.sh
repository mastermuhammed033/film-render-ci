#!/usr/bin/env bash
# Render one chunk of the popupshot scene and post-process it.
# Usage: run_popupshot.sh <start> <end> <outdir> [bands]
# The scene package is expected already unpacked in /tmp/scene by the workflow.
set -euo pipefail

START="${1:?start}"; END="${2:?end}"; OUT="${3:?out}"; BANDS="${4:-2}"
WORK=/workspace/zodiac

sudo mkdir -p "$WORK"
sudo chown "$USER" "$WORK"
mkdir -p "$OUT"
cp -r /tmp/scene/. "$WORK"/
cp "$WORK/popupshot.blend" "$WORK/wide-approved.blend"
cd "$WORK"

python3 -m pip install --quiet numpy pillow scipy

mkdir -p anim/batch1
for f in $(seq "$START" "$END"); do
  for b in $(seq 0 $((BANDS - 1))); do
    /usr/bin/time -v -o "/tmp/ram_${f}_${b}.txt" \
      blender -b -noaudio --python popupshot.py -- \
        --frames="$f" --res=1440x810 --band="$b" --bands="$BANDS" \
        --samples=4 --bounces=3 --out=anim/batch1 > "/tmp/render_${f}_${b}.log" 2>&1 \
      || { echo "render failed frame=$f band=$b" >&2; tail -c 3000 "/tmp/render_${f}_${b}.log" >&2; exit 1; }
    echo "done frame=$f band=$b"
  done
done

python3 stitch.py anim/batch1
python3 gradebatch1.py
cp anim/batch1_graded/*.png "$OUT"/ 2>/dev/null || true
echo "frames in output: $(ls "$OUT" | wc -l)"
grep -h -i "maximum resident" /tmp/ram_*.txt >> "${GITHUB_STEP_SUMMARY:-/dev/null}" || true
