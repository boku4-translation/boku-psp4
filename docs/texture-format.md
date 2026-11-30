# Texture overlays: `textures/<lang>/*.toml`

English is added to the game's textures as overlays (D-018). Overlays are drawn at build time onto the texture from the user's own disc. `uv run boku4 textures` checks every spec, `--gallery` writes local before/after images, `--dump PREFIX` decodes textures and lists their sprites, and `build --lang` applies the specs.

```toml
[style.guide]                 # shared text settings; an asset or a text names one with `style`
font = "Dosis"
size = 12

[[texture]]
file = "system/submenu_fish.bin.gzx"   # path inside cdimg
child = [0]                            # OFS3 children down to the picture (leave out for a plain file)
height = 256                           # optional: a taller picture, up to the next power of two

  [[texture.asset]]
  id = "fish-back"            # unique; names the gallery files
  mode = "overlay"            # default; "replace" and "skip" need a `reason` (D-018.3)
  sprite = 0                  # BUV sprite; leave out to draw on the whole picture
  move = [2, 64]              # optional: new place of the sprite in the atlas
  size = [84, 16]             # optional: new size of the sprite
  keep = [0, 0]               # optional: where the original drawing sits in the new rectangle
  style = "guide"
  layer = "fish-back.png"     # optional: our own transparent PNG, the sprite's size, under the texts
  text = [{ text = "Back", at = [54, 12] }]
```

Text settings (pixels of the original texture; colours `rrggbb` or `rrggbbaa`):

| Key | Meaning |
|---|---|
| `text` | the string; `\n` starts a new row |
| `at` | anchor: x of the `align` edge, y of the first row's baseline, from the sprite's top left |
| `font`, `size`, `weight` | a font of `font/overlay/` (`weight` only for variable fonts) |
| `color`, `align`, `spacing`, `lead` | ink, `left`/`center`/`right`, extra letter space, row distance |
| `stretch`, `skew`, `rotate` | horizontal factor, slant, degrees anticlockwise around the anchor (-90 runs downward) |
| `stack` | `true`: upright letters one under the other, for vertical strips; `at` is then the column's centre x and top y, `spacing` the gap |
| `outline`, `outline_color` | outline width |
| `glow`, `glow_color`, `shadow`, `shadow_color` | soft halo; shadow offset `[x, y]` |
| `plate`, `plate_color`, `plate_radius`, `plate_feather` | background rectangle `[left, top, right, bottom]` |

The build stops when ink leaves its rectangle, when an enlarged sprite overlaps another one, or when any pixel outside the overlay would decode differently. Colours go into palette entries no other pixel uses, then to the nearest existing colours.

Fonts are SIL OFL 1.1; each has its licence file next to it. Knewave has no letters past Latin-1, so a language that needs them should name another brush font.
