# Numbers used in the render

Values are the ones the scene actually sets (`scripts/cart_build.py`, constants at
the top of the file). Ranges are Mohamed's spec; the value in the right column is
what was used.

## World and night light

| item | spec | used |
| --- | --- | --- |
| World colour | `#0B1224` / `#101A33` | `#0B1224` (sRGB, converted to linear) |
| World strength | 0.08 - 0.25 | 0.25 |
| World volume | Principled Volume 0.001 - 0.003 | 0.0015, colour (0.72, 0.80, 1.0), anisotropy 0.35 |
| Moon (Sun lamp) | blue, elevation 15-25 deg, strength 0.15-0.4, angle 5-10 deg | elevation 18 deg, azimuth 312 deg (NW), strength 0.38, angle 7 deg, colour (0.55, 0.68, 1.0) |
| Street lamps | Point/Spot down, Blackbody 2200-2800 K, radius 0.3-0.8 m | Spot, 2400 K, 3000 W, spot size 105 deg, blend 0.55, radius 0.45 m, 6.3 m pole with a 1.55 m arm over the carriageway, 55 real lights of 223 fixtures |
| Lit windows | 2700-3500 K, emission strength 1.5-4.0, 70-85 % off | 2700-3500 K, strength 1.5-4.0, 22 % lit (78 % off) |

## Colour management

| item | spec | used |
| --- | --- | --- |
| View transform | AgX | AgX |
| Look | AgX Medium High Contrast (or Base) | AgX - Medium High Contrast |
| Exposure | -0.5 - +0.5 | +0.30 |
| Gamma | 1.0 | 1.0 |

## Compositor

| node | spec | used |
| --- | --- | --- |
| Glare | Fog Glow, threshold 1.5-3.0, mix -0.6 - -0.8, size 7-8 | FOG_GLOW, threshold 2.0, mix -0.70, size 8, quality HIGH |
| Color Balance | Offset/Power/Slope, cool lift, warm gain | offset (-0.0035, 0.0, 0.0090), power (1,1,1), slope (1.045, 1.0, 0.965) |
| Lens Distortion | dispersion 0.003-0.008 | distortion -0.004, dispersion 0.005 |
| Vignette | Ellipse mask + large blur, multiply 0.15-0.25 | ellipse 0.92 x 0.92, gauss blur 220 px, multiply 0.20 |

## Cycles

| item | spec | used |
| --- | --- | --- |
| Engine | Cycles CPU | Cycles, device CPU |
| Samples | 24 | 24, adaptive threshold 0.02 |
| Denoiser | OpenImageDenoise + Albedo/Normal | OIDN, input passes RGB_ALBEDO_NORMAL, prefilter ACCURATE |
| Indirect clamp | 5.0-10.0 | 7.0 |
| Bounces | - | total 8, diffuse 3, glossy 3, transmission 2, volume 1 |
| Resolution | 1440x810 | 1440x810, 24 fps scene |
| Colour space | base colour sRGB, normal/roughness Non-Color | same; box projection on every textured material |

## City

| item | value |
| --- | --- |
| OSM extract | 900 m around 37.788793, -122.456972 |
| Local origin | 37.78650086917873, -122.45621732472587, x east, y north, metres |
| Intersection (ring) | (-24.69, -11.29) m from the origin |
| Buildings | 2697 built of 2841 in the extract (2 dropped for sitting on a carriageway) |
| Roofs | `roof:shape` gabled/hipped/flat; default gabled; footprint > 420 m2 -> flat; `roof:height` or 0.28 x height |
| Windows | 90 402 window quads, 20 050 lit (22 %) |
| Roads | 462 ways, widths from the OSM class table, 1.7 m sidewalks |
| Terrain | Mapzen terrarium z15 (~4.8 m/px), 8 m grid |
| Trees | 1971 (OSM nodes + wood polygon fill) |
| Cars | 14 parked 1969 sedans |

## Camera

| item | value |
| --- | --- |
| Vertical FOV | 32 deg (sensor 24 mm vertical -> 41.85 mm lens) |
| Horizontal distance to the ring | 305.8 m |
| Height above the ring | 308.0 m |
| Tilt | 45.21 deg |
| Camera position | (-24.69, -317.09, 379.83) m |
| Shift | x -0.03704, y 0.00864 (solved numerically) |
| Ring pixel | (750.0, 412.0) in 1440x810, measured by projecting the ring centre |
