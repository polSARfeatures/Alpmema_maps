# Portal tweaks — short design

Date: 2026-11-30 · Builds on `2026-11-27-alpmema-portal-design.md`

## Why

Paul tried the live portal. He wants more control over how fields look on the basemaps (some colours blend into satellite or street-map backgrounds), activity instead of Pred_class, count legends that fit each site, and values readable without clicking.

## Changes

1. **Opacity slider.** A range input from 0 to 100 in the controls box, default 80. It sets `fill-opacity` on the fields only. Outlines and the click highlight stay visible at 0, so fields can still be found and clicked.
2. **Activity replaces Pred_class.** The colour-by option, the legend and the colours all switch to activity. It is ordinal (No activity < Diffuse management < Intense management), so it is coloured as three steps of the selected colour map, in that order, with a legend. Pred_class is dropped from the GeoJSON (it is still used to filter out "Insufficient data").
3. **Count legend per site.** Categories run from 0 to the site's highest count (Armenia mostly 2; AUT_1–3 3–4; AUT_4 5). The max always gets the strongest colour. It is computed in the browser from the loaded GeoJSON.
4. **Hover label.** A small label follows the mouse over a field and shows `<pol_id> · <attribute> <value>` for the current colour-by attribute: integral to 1 decimal, bio_ratio to 4, count and activity as they are, and "no data" for missing values.
5. **Colour-map selector.** A new "Colour map" dropdown in the controls box offers every cmcrameri *sequential* map (acton, bamako, batlow, batlowK, batlowW, bilbao, buda, davos, devon, glasgow, grayC, hawaii, imola, lajolla, lapaz, lipari, navia, naviaW, nuuk, oslo, tokyo, turku). Diverging and cyclic maps are left out because they suggest a midpoint or wrap-around that the data doesn't have. The choice applies to count, integral, activity and bio_ratio (bio_ratio still reversed). Default: lipari. It is kept when changing site or colour-by.

## Approaches

One sensible way. Every change extends the existing `app.js` / `prepare_data.py` pattern. The colour maps are pre-sampled in Python into `colormaps.js` (11 stops each, about 2 KB per map), so the site still needs no extra libraries. Interpolating colour maps in JavaScript was rejected: it duplicates what cmcrameri already gives us.

## Calls made by Claude

- Each map is sampled over [0.05, 0.95], so near-black and near-white ends (which vanish on one background or the other) are trimmed. This replaces the navia-only [0.1, 1.0] trim.
- Category colours (count, activity) are picked from the 11 stops spread evenly from first to last.
- The opacity slider sits in the controls box, under Background.
- Regenerating the data is needed for change 2 (activity colours, Pred_class dropped) and change 5 (`colormaps.js`).

## Non-goals

Saving the choices between visits; custom colour maps; changing the chart colours.
