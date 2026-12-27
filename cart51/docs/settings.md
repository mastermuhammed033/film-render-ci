# Numbers used in the render (final pass)

Everything below is what the scene actually sets (`scripts/cart_build.py`, constants
at the top) and what the last run measured.

## Render

| item | spec | used |
| --- | --- | --- |
| Resolution | 1440x810, 24 fps scene | 1440x810 |
| Samples | 24 | 24, adaptive threshold 0.02 |
| Denoiser | OpenImageDenoise + Albedo/Normal | OIDN, RGB_ALBEDO_NORMAL, prefilter ACCURATE |
| Indirect clamp | 5.0-10.0 | 7.0 |
| Bounces | - | total 8, diffuse 3, glossy 3, transmission 2, volume 1 |
| Frame time (runner, 4 cores, CPU) | - | **109.5 s** still, 99.1 s for the 3x crop |
| Geometry | - | 1,516,642 triangles (city 1,240,680), 129 objects, 117 lights |
| Peak memory | - | 2405 MB |

## World and night light

| item | spec | used |
| --- | --- | --- |
| World colour | `#0B1224` / `#101A33` | `#101A33` |
| World strength | 0.08-0.25 | 0.25 |
| Haze | Principled Volume 0.001-0.003, optional | bounded box 2400x2400x400 m, density 0.00015, colour (0.88,0.92,1.0), anisotropy 0.35 |
| Moon (Sun) | blue, elevation 15-25 deg, strength 0.15-0.4, angle 5-10 deg | elevation 18 deg, azimuth 312 deg, strength 0.38, angle 7 deg, colour (0.55,0.68,1.0) |
| City skyglow (Sun) | - | strength 0.70, angle 35 deg, colour (0.86,0.90,1.0) |
| Street lamps | Point/Spot down, 2200-2800 K, radius 0.3-0.8 m | Spot 2800 K, 14 kW x (0.75-1.25), 112 deg cone, blend 0.70, radius 0.28 m, 6.3 m pole + 1.55 m arm, 117 real lights of 223 fixtures |
| Lit windows | 2700-3500 K, strength 1.5-4.0, 70-85 % off | 2700-3500 K, strength 1.5-4.0, 22 % lit |

## Colour management

| item | spec | used |
| --- | --- | --- |
| View transform | AgX | AgX |
| Look | AgX Medium High Contrast (or Base) | AgX - Medium High Contrast |
| Exposure | -0.5 - +0.5 | +0.50 |
| Gamma | 1.0 | 1.0 |

## Compositor

| node | spec | used |
| --- | --- | --- |
| Glare | Fog Glow, threshold 1.5-3.0, mix -0.6 - -0.8, size 7-8 | FOG_GLOW, threshold 2.0, mix -0.62, size 8, quality HIGH |
| Color Balance | Offset/Power/Slope, cool offset, warm slope | offset (-0.0010, 0.0, 0.0040), power (0.965, 0.965, 0.972), slope (1.020, 1.0, 0.990) |
| Lens Distortion | dispersion 0.003-0.008 | distortion -0.004, dispersion 0.005 |
| Vignette | Ellipse mask + blur, multiply 0.15-0.25 | ellipse 0.92x0.92, gauss 220 px, multiply 0.20 |
| Defocus | light DOF | Z-based, f/2.5, blur max 1.6 px (a 42 mm lens at 434 m has no real DOF) |

## Measured tone (card_v1_1440x810.png)

| metric | target | measured |
| --- | --- | --- |
| mean | 33-37 | 38.7 |
| p5 | ~9 | 11.0 |
| p50 | 32-36 | 33.1 |
| p95 | 80-85 | 84.8 |
| p99 | ~127 | 183 |

## City

| item | value |
| --- | --- |
| OSM extract | 900 m around 37.788793, -122.456972 (committed in `data/`) |
| Local origin | 37.78650086917873, -122.45621732472587, x east, y north, metres |
| Intersection (ring) | (-24.69, -11.29) m |
| Buildings | 2697 built of 2841 (2 dropped for sitting on a carriageway) |
| Roofs | gabled/hipped/flat from `roof:shape`, default gabled, footprint > 420 m2 -> flat |
| Walls | 8 finishes (wood siding / stucco / plaster / brick) with normal maps, box projection, 2-3 m repeat |
| Windows | 90,402: glass recessed 13 cm, four reveals, 6 cm sill |
| Roads | 462 ways with the class width table, 1.7 m sidewalks |
| Terrain | terrarium z15 (~4.8 m/px), 8 m grid |
| Parks | 106 grass polygons |
| Trees | 2307 |
| Cars | 14 parked 1969 sedans |

## Camera

| item | value |
| --- | --- |
| Vertical FOV | 32 deg (24 mm sensor -> 41.85 mm lens) |
| Horizontal distance to the ring | 305.8 m |
| Height above the ring | 308.0 m |
| Tilt | 45.21 deg |
| Camera position | (-24.69, -317.09, 379.83) m |
| Shift | x -0.03704, y 0.00864 |
| Ring pixel | (750.0, 412.0), measured by projecting the ring centre |

## Typography

| item | value |
| --- | --- |
| Font | Cairo (SIL OFL), Arabic shaped by Pillow + Raqm |
| Scale bar | 100 m = 326 px at the ring (0.3072 m/px) |
| Compositing | overlay PNG alpha-composited after the render, no resampling |

## Aerial imagery

| item | value |
| --- | --- |
| Source | NAIP via USGS The National Map (`imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage`) |
| Licence | public domain (USDA NAIP, US Government work) |
| Extent | bbox -122.4672, 37.7807 to -122.4468, 37.7969 (1.9 x 1.9 km), Web Mercator, 3000 x 3000 px (~0.63 m/px) |
| Use | planar world-XY projection: ground, roads, sidewalks, parks and every roof sample their real pixels |
| Night grade | multiply (0.52, 0.55, 0.64) + HSV saturation 0.50 / value 0.60 ground; (0.58, 0.58, 0.66) + 0.42 / 0.64 roofs |
| Caveat | current-decade NAIP, not a 1969 frame: individual roofs and parked cars are modern |
