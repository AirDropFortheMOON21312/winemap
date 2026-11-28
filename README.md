# winemap

**Accurate, slide-ready wine-region maps from official boundaries, made with one command.**

Most wine maps online are hand-drawn approximations. `winemap` draws from the real legal boundaries instead:
all **1,177 EU wine PDOs** (AOC, DOC/DOCG, DO, ΠΟΠ…) in 25 countries and every **US AVA**. The base layer of
coastlines, rivers, lakes and cities comes from Natural Earth. Everything is bundled, so it works offline.

**[Try the online atlas →](https://airdropforthemoon21312.github.io/winemap/)** Browse all 35 maps and look up any of 1,453 appellations.

| | |
|---|---|
| ![Bordeaux](gallery/bordeaux.png) | ![Côte d'Or](gallery/cote-dor.png) |
| ![Napa & Sonoma](gallery/napa-sonoma.png) | ![Mosel, Rheingau & Pfalz](gallery/mosel-rhein.png) |
| ![Greece](gallery/greece.png) | ![Australia](gallery/australia.png) |

## Quickstart

```bash
pip install -r requirements.txt          # matplotlib (+ python-pptx, optional)
python winemap.py --preset bordeaux --out bordeaux.png
```

## What it does

```bash
python winemap.py --list                                 # 35 ready-made maps (Bordeaux → Chile & Argentina)
python winemap.py --preset rioja-navarra --out rioja.png
python winemap.py --preset rioja-navarra --out rioja.png --pptx deck.pptx   # also append a 16:9 slide
python winemap.py --all --outdir maps/ --pptx all.pptx  # every preset, one deck
python winemap.py --search chablis                       # exact appellation names + area in km²
python winemap.py --search valley --country US
python winemap.py --info Barolo                          # permitted grapes + max yields (EU specifications)
python winemap.py --spec my_map.json --out custom.png    # your own map
python winemap.py --style clean ...                      # straight lines instead of the hand-drawn look
```

Built-in cartography: a map fitted to 16:9, label collision avoidance with leader lines, river names along the
river, a scale bar, a north arrow, a locator inset, and a legend that shrinks to fit.

## Custom maps

A map is a small JSON spec:

```json
{
  "title": "Sancerre & Pouilly-Fumé",
  "subtitle": "Central Vineyards · Loire",
  "bbox": [2.3, 47.05, 3.15, 47.5],
  "countries": ["FR"],
  "focus_iso": ["FR"],
  "rivers": ["Loire"],
  "cities": [{"name": "Sancerre", "lon": 2.84, "lat": 47.33}],
  "alias": {"Pouilly-Fumé / Blanc Fumé de Pouilly": "Pouilly-Fumé"},
  "groups": [
    {"label": "Sancerre", "color": "white4", "regions": ["Sancerre"]},
    {"label": "Pouilly-Fumé", "color": "white2", "regions": ["Pouilly-Fumé / Blanc Fumé de Pouilly"]},
    {"label": "Menetou-Salon", "color": "white3", "regions": ["Menetou-Salon"]}
  ]
}
```

| Field | Meaning |
|---|---|
| `bbox` | `[west, south, east, north]` in degrees; padded automatically to 16:9 |
| `countries` | Where to look for appellations: `FR`, `IT`, `ES`, `PT`, `DE`, `AT`, `HU`, `GR`, `US`, … |
| `focus_iso` | Country to highlight (neighbours are greyed) and to show in the inset |
| `groups` | Coloured appellations + legend. `regions` are exact names from `--search`; a trailing `*` matches a prefix (`"Alsace grand cru*"`) |
| `background` | Appellations drawn in neutral beige (e.g. the regional umbrella AOC) |
| `points` | `{name, lon, lat, color}` dots for regions without open boundary data |
| `rivers` | List of names to label, `true` for all, `false` for none |
| `cities` | Names from the built-in gazetteer (pop. > 40k) or `{name, lon, lat}` |
| `texts`, `alias`, `hide_labels`, `inset`, `inset_note`, `legend_title` | Free annotations, label renames, hidden labels, inset on/off, inset caption, legend heading |

Colours are named by wine style so a map reads at a glance: `red1`…`red6`, `rose`, `white1`…`white6`,
`sweet`, `sweet2`, `spark`, `spark2`, `fort`, `fort2`, `lav`, `mint`, `sky`, `sand`, or any hex.

## Things worth knowing

- **PDO boundaries follow municipal borders**, as written in the regulations, not the vineyard plots. A Burgundy
  Grand Cru shows its commune, not its slope.
- **Same area = same land.** Some appellations cover the same ground exactly (Chablis / Petit Chablis,
  Jerez / Manzanilla, Champagne / Coteaux champenois). `--search` prints km², so these are easy to spot.
- Australia, New Zealand, South Africa, Chile and Argentina have no open boundary data, so they use dots at
  verified coordinates.

## Data sources & licences

- **EU wine PDOs** (boundaries, grape varieties, yields): Candiago, S., Tscholl, S., Bassani, L., Fraga, H.,
  Egarter Vigl, L. (2022). *A geospatial inventory of regulatory information for wine protected designations of
  origin in Europe.* Scientific Data 9, 394. https://doi.org/10.1038/s41597-022-01513-0 (CC BY 4.0;
  simplified and reprojected for this tool)
- **US AVAs**: UC Davis Library AVA Project, https://github.com/UCDavisLibrary/ava (CC0)
- **Base map**: Natural Earth, https://www.naturalearthdata.com (public domain)
- **Font**: Fira Sans (SIL Open Font License 1.1, see `fonts/OFL.txt`)
- **Code**: MIT, see `LICENSE`

Useful for wine students, sommeliers, educators and anyone who wants to know where a wine actually comes from.
Issues and new presets are welcome.
