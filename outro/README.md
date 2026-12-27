# outro — the CLOSED FILES book (shot 28)

149 frames at 24 fps, 1440x810. The last thing the film shows.

Sequence: the case-file book lies open with the composite drawing on the right
page, the camera pulls back, pushes into the drawing, the cover swings shut, the
channel name bleeds through the leather, and the credit block comes up under it.

## Build

    python3 outro/scripts/make_pages.py          # paper, drawing, name textures
    blender -b --python outro/scripts/build_book.py -- --out /tmp/outro.blend

## Render

    blender -b /tmp/outro.blend --python outro/scripts/render_frames.py -- \
      --out /tmp/frames --start 1 --end 149 --samples 48
    python3 outro/scripts/credits.py --frames /tmp/frames --out /tmp/graded

CI: `.github/workflows/outro.yml` builds the scene, renders 15 shards, grades,
encodes H.264 CRF 16 and commits the result under `outro/renders/`.

## Assets

- `data/leather/*` — ambientCG Leather035D colour, Leather014 normal/roughness (CC0)
- `data/leather4k/*` — ambientCG Leather014 colour, normal (GL), roughness and displacement, 2K (CC0)
- `data/wood/*` — ambientCG wood planks (CC0)
- `data/zodiac/sketch.jpg` — SFPD composite drawing, the same asset the film uses
- `fonts/Amiri-*.ttf` — OFL
