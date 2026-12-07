# Texture overlays: `textures/<lang>/*.toml`

English is added to the game's textures as overlays (D-018). Overlay is the default; `replace` and `patch` are used only where an owner ruling made a surface English-only (D-018.3, D-021.2, D-022, D-024, D-027, D-028). Overlays are drawn at build time onto the texture from the user's own disc. `uv run boku4 textures` checks every spec, `--gallery` writes local before/after images, `--dump PREFIX` decodes textures and lists their sprites, `--only TEXT` limits the check and gallery to the textures whose spec file or path contains TEXT (page `gallery-TEXT.html`), and `build --lang` applies the specs.

```toml
[style.guide]                 # shared text settings; an asset or a text names one with `style`
font = "Dosis"
size = 12

[[texture]]
file = "system/submenu_fish.bin.gzx"   # path inside cdimg
child = [0]                            # OFS3 children down to the picture (leave out for a plain file)
height = 256                           # optional: a taller picture (at most 512)
width = 256                            # optional: a wider picture, a power of two
fold = true                            # optional: see "Brush strips"
maps = "SHOP"                          # optional: the picture repeats in every map of this map-menu surface

  [[texture.asset]]
  id = "fish-back"            # unique; names the gallery files
  mode = "overlay"            # default; "replace" and "skip" need a `reason` (D-018.3)
  sprite = 0                  # BUV sprite; leave out to draw on the whole picture
  move = [2, 64]              # optional: new place in the atlas; a grown sprite without it is packed into free room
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

Shorter forms for an asset:

| Key | Meaning |
|---|---|
| `beside = "Back"` | the sprite grows to the right and the text stands there (`gap`: distance, default 1) |
| `below = "Diary"` | the sprite grows downward (and wider if needed), the text centred under the drawing |
| `bubble = { rect, tail, line }` | our own speech bubble, drawn under the original (an ellipse in `rect` and the polygon `tail`) |
| `clip = { ink, box }` | with `bubble`: only the drawing in the colour `ink` (and its 1 px border) inside `box` stays |
| `clip = { oval, same }` | with `bubble`: the original's white and outline go and only the label stays. The outline lies outside the ellipse in the box `oval`; with `same` it is also what (all but one of) these sprites share, for labels that reach past the ellipse |
| `guide = { text, icon, plate, right }` | mode `replace` only: a button label. The columns `icon` of the original (the button, default `[0, 17]`) stay, the words are replaced. `plate = true`: the dark plate is rebuilt from one of its own clean columns and the group is centred on it; `right = true`: the icon stands after the words |
| `panel = { sprites, at, wipe }` | mode `replace` only: a choice panel on the background it shares with the same-sized `sprites` (found by comparing them). `at`: where a highlight strip sits on the panel; `wipe`: the rectangles to clear (default: all) |
| `patch = [x0, y0, x1, y1]` | mode `replace` only, and only on a surface a ruling made English-only (see the top of this file): this rectangle of the sprite (or each of a list of them) is repainted in the colour of its top-left pixel, then the texts are drawn; the rest of the sprite stays exactly |
| `label = { text, box }` | mode `replace` only: a speech bubble's words, English only (D-022). Broken into up to three rows (or at its own line breaks) and drawn as large as `box` (default: the whole sprite) and the style's `size` allow, centred; with `bubble` the bubble is redrawn under it |
| `strip = "MONK:031:000"` | a vertical brush strip (D-020.2): the sprite grows 22 px to the right and the English stands there, stacked capitals as large as the Japanese height allows (a taller sprite only below 11 px). The text is a row id, whose English is looked up, or plain words; a hyphen becomes a space |
| `cells = { texts, step, at }` | a row of equal cells (numerals): cell n moves to n * `step` whole and gets `texts[n]`, centred at `at` in its new cell |
| `keys = true`, `copy` | mode `replace` only: a name key sheet, drawn from the NENT key rows; `copy` takes cells from other cells of the original |

## Brush strips
`strips = "BASE:013:049"` with a `style` on a `[[texture]]` makes every sprite larger than 8x8 a strip: sprite n shows item 049 + n (a repeated item takes the English of the first row with the same Japanese). `fold = true` is for a 4 bpp picture with one palette that needs more than 512 rows: `height` may go to 1024, no sprite may cross row 512, and the build stores it as an 8 bpp picture whose nibbles are the two halves.

## Layouts
A `[[layout]]` entry moves a sprite on the screen, in a window-layout child next to the texture (research/textures.md "Window layouts"):

```toml
[[layout]]
file = "musi/favorite_data.bin"
child = [0]
sprite = [0, 1]            # texture number and sprite; its shadow twin moves along
at = [310, 251]            # where the game draws it
to = [270, 251]

[[layout]]
file = "system/medal.bin.gzx"
child = [4]
sprite = 100               # a sized record: its id; `size` gives the grown sprite's size
at = [212, 251]
size = [81, 16]

[[layout]]
file = "musi/msumo2tx_sys.bin.gzx"
child = [7, 1]
form = "prepare"           # the sumo screens' records: "prepare" (bug sumo) or "eraser" (kesidata.bin[2])
sprite = [1, 2]
at = [-52, -99]
to = [-72, -115]
```

The build stops when ink leaves its rectangle, when an enlarged sprite overlaps another one, or when any pixel outside the overlay would decode differently. Colours go into palette entries no other pixel uses, then to the nearest existing colours.

Fonts are SIL OFL 1.1; each has its licence file next to it. Knewave has no letters past Latin-1, so a language that needs them should name another brush font.
