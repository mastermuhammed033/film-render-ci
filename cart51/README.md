# cart51 - Washington & Cherry, 11 Oct 1969, 21:55

Blender 4.2.3 / Cycles card of the Washington St x Cherry St intersection in
Presidio Heights, San Francisco, built from OpenStreetMap and a terrarium DEM.
No Blosm: the importer in `scripts/cart_osm.py` + `scripts/cart_build.py` builds
buildings with real roof shapes, streets with their class widths, sidewalks,
terrain, trees, lamps and cars directly from the OSM tags.

Everything is rendered by GitHub Actions on CPU and committed back here.

## Layout

| path | what |
| --- | --- |
| `scripts/cart_osm.py` | OSM parse, local metric projection, terrarium DEM sampler |
| `scripts/cart_build.py` | scene build: materials, geometry, light, camera, grade, Cycles |
| `scripts/render_still.py` | 1440x810 still + 3x crop of the intersection, with timing |
| `scripts/fetch_assets.py` | CC0 textures from Poly Haven into `data/tex` |
| `data/osm_900m.json` | cached Overpass extract (900 m around Presidio Heights) |
| `data/dem/*.png` | terrarium elevation tiles z15 |
| `data/tex/*.jpg` | Poly Haven textures (base colour sRGB, roughness/normal Non-Color) |
| `renders/` | the delivered still and crop |
| `docs/settings.md` | every number used in the render |

## Run

```
blender -b --python cart51/scripts/cart_build.py -- \
  --osm cart51/data/osm_900m.json --dem cart51/data/dem --tex cart51/data/tex \
  --out /tmp/cart51.blend --radius 900
blender -b /tmp/cart51.blend --python cart51/scripts/render_still.py -- \
  --out cart51/renders --tag v1 --samples 64
```

Credits: (c) OpenStreetMap contributors, ODbL. Elevation: Mapzen terrarium
tiles. Textures: Poly Haven, CC0.
