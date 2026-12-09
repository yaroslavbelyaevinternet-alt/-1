# Gloamguise: False Facades — audit of v2.9.2 → fixes in v2.9.3

**Audited:** upload `Gloamguise_False_Facades_v2.9.2.md` (a ZIP holding `SuperBlock_BP` 2.9.2 and `SuperBlock_RP` 2.9.2)
**Reference data:** Mojang `bedrock-samples` **v1.26.60.5** — `mojang-items.json`, `mojang-blocks.json`,
`resource_pack/blocks.json`, `resource_pack/textures/terrain_texture.json`, `metadata/json_schemas`
**Target:** Bedrock **1.26.60**, `@minecraft/server` **2.11.0**

Everything below was produced by the scripts in `tools/`, so each claim can be re-run against the
pack instead of being taken on trust.

---

## 1. Verdict

The pack is in much better shape than a 2.9.2-experimental label suggests. The camo/skin encoding is
**complete and collision-free**, and every JSON file validates. Four real defects were found and fixed
(one of them user-visible and broad); five previously suspected defects turned out to be false
positives and were deliberately **not** "fixed".

| # | Finding | Severity | Status |
|---|---------|----------|--------|
| 1 | Door/trapdoor conversion recipes accept **only oak** | High (affects 12–13 recipes' worth of inputs) | **Fixed** |
| 2 | Manifest module descriptions contain 48 zero-width characters each | Low (cosmetic, mojibake) | **Fixed** |
| 3 | `respawn_anchor` / `suspicious_sand` / poplar leaves lose their `ambient_occlusion` exponent | Low (shading) | **Fixed** |
| 4 | Version metadata inconsistent (`2.9.2` in manifests/langs while shipping changes) | Housekeeping | **Fixed** (bumped to 2.9.3) |
| 5 | Snow-covered / icy grass disguises flatten to a single texture | Cosmetic, **intent unclear** | Reported, **not changed** |
| — | Collision-box object form rejected by the 1.26.60 JSON schema | — | **False positive** |
| — | `flattened_*` textures "undefined" | — | **False positive** |
| — | `minecraft:redstone_producer` inside a permutation | — | **False positive** |
| — | Missing leaf / grass PNGs | — | **False positive** |
| — | Skins allowed by `*SkinOk()` but with no art permutations | — | **Not reproducible** |

---

## 2. What is provably healthy

Run `python tools/validate_pack.py`, `tools/audit_parity.py`, `tools/audit_materials.py`.

* **0 errors, 0 warnings** in `validate_pack.py` after the fixes (was 4 warnings).
* All 8 block files and 7 item files parse; every block has `description` + valid states.
* **State space is legal.** Every block is far below the 65 536 permutation ceiling
  (`super_block` 10 752, `super_door` 40 960, `super_trapdoor` 5 120, `super_glass` 15 360, levers 10).
* **Every geometry identifier** referenced by a behaviour block exists in `models/`, and every
  `minecraft:block_culling_rules` identifier referenced by a permutation exists in `block_culling/`.
* **Every texture** referenced by any `material_instances` resolves to the pack atlas or the vanilla
  atlas (1 010 distinct names, 0 unresolved) — including the nine that looked missing because vanilla
  now ships them as `.tga` (`leaves_oak`, `grass_side`, …).
* **Every recipe** input/output is a real item or block; every loot table exists; every language key
  present in both `en_US` and `ru_RU` with no drift.
* **The camo encoding is complete.** Driving the pack's own `skin_table.js` through Node
  (`tools/js_bridge.mjs`), all 10 878 `(type, skin, axis)` triples produced by `camoIndexOf()` map to a
  permutation that actually exists in `super_door`, `super_trapdoor` and `super_glass` (0 gaps), and all
  459 skins permitted by `superSkinOk`/`doorSkinOk`/`trapdoorSkinOk`/`glassSkinOk` have art
  (0 "allowed but invisible" skins).
* `ORIENTED_CAMO` (635 pairs) is indexed identically in all three panel blocks, so the encoder and
  decoder cannot drift between blocks.

## 3. Fixes applied

### 3.1 Recipes rejected every door/trapdoor except oak — *fixed*

`super_door_from_door.json` and `super_trapdoor_from_trapdoor.json` were shapeless recipes whose only
wooden input was `minecraft:wooden_door` (oak) and `minecraft:trapdoor` (oak). Bedrock 1.26.60 has
**13 wooden doors** and **12 wooden trapdoors** (`spruce`, `birch`, `jungle`, `acacia`, `dark_oak`,
`mangrove`, `cherry`, `pale_oak`, `bamboo`, `crimson`, `warped`, `poplar`), so 12 of 13 doors and 11 of
12 trapdoors simply refused to convert.

Both recipes now list every wooden variant explicitly. Iron and copper doors are **deliberately
excluded** — the vanilla `minecraft:door` tag contains them, so a tag would have accepted the wrong
items. The ingredient arrays are explicit because Bedrock tags cannot be OR'd into a single slot.

### 3.2 Manifest mojibake — *fixed*

Both manifests carried 48 zero-width (`U+200B`/`U+200C`) characters in each module description, which
render as garbage in the pack list and in `manifest.json` diffs. Removed, with the descriptions collapsed
to single spaces.

### 3.3 Material shading parity — *fixed*

Compared against `resource_pack/blocks.json`, three disguises dropped vanilla's
`ambient_occlusion_exponent`: `respawn_anchor` (`2.0`), `suspicious_sand` (`0.55`) and the three poplar
leaves (`0.8`). The exponent is now set on both the flat and the per-axis art variants (53 slots).
`isotropic` coverage was already complete for all 16 vanilla blocks that declare it.

Twelve remaining `ambient_occlusion_exponent: 1.0` differences (`nether_brick`, `sandstone`, …,
`red_nether_brick`) were left alone: 1.0 is the engine default, so the value is a no-op and adding it
would only churn the files. `audit_materials.py` still lists them as informational.

### 3.4 Version bump — *fixed*

`2.9.2` → `2.9.3` in both manifests (header, modules, the RP dependency in the BP) and in all four
`.lang` files, so the installed pack matches the artifact name.

## 4. Reported but **not** changed

### 4.1 Snow-covered / icy grass disguises

`skin 562` (`gg_grass_winter_snow`) and `skin 563` (`gg_grass_winter_ice`) paint the same texture on
**all six faces** in `super_block` (dirt bottom and grass top are lost), and in `super_glass`
(per `describeBlock`, `minecraft:grass_block` with a snow layer above → `info.grassSnow` → camo `562`).

I did **not** "fix" this, because the pixel data says the author was deliberate: `gg_grass_winter_snow`
averages `(228, 237, 240)` **on every row** — it is a snow-covered *top/side* texture set, not the
vanilla `grass_side_snowed` look (which is white on the top rows and dirt below, exactly like the
pack's own `gg_grass_snow_side`).

Because a `minecraft:geometry.full_block` cube has **one UV per face**, a single material slot cannot
show a grass top *and* a snow cap *and* dirt sides; rendering it the vanilla way needs an extra
0.125-high cube. That is a modelling decision, not a bug fix, so it is left to the author. Two options:

* **A — vanilla-accurate:** `up` = `snow`, `*` = `gg_grass_snow_side`, `down` = `gg_dirt`, and add a
  snow-slab cube to the geometry.
* **B — flat (current):** leave as is; document that 562/563 are fully-snowy blocks.

The 18 biome grass variants (`412`–`429`) and `564`–`567` use `gg_grass_side_b1…b24` for every face,
which matches vanilla `grass` behaviour (top texture on `up`, side texture on the sides) — those are fine.

### 4.2 Suspected issues that are **not** bugs

* **Collision boxes.** The 1.26.60 schema (`Bounding Box Data.json`, min 32 768) only accepts an
  **array** of boxes, so `{"origin":…, "size":…}` objects "fail". But Mojang's own 1.26.50 vanilla
  definition `behavior_pack/blocks/shelf_mushroom_block.json` uses the identical object form, and the
  docs still describe `minecraft:collision_box` as *"Boolean / JSON Object"*. The schema is stale;
  rewriting 32 shapes would be churn with real regression risk. **Left as is.**
* **`flattened_*` / `gg_audit_*` textures** resolve against the *vanilla* atlas — they are valid.
* **`minecraft:redstone_producer` in a permutation.** Only `minecraft:redstone_consumer` is documented
  as unavailable in permutations.
* **Leaf/grass PNGs.** Vanilla 1.26 ships `.tga`, so the pack correctly defers to vanilla.

## 5. Repository layout

```
src/SuperBlock_BP/       behaviour pack (blocks, items, recipes, loot, scripts, texts)
src/SuperBlock_RP/       resource pack (models, culling, textures, texts, attachables)
tools/molang.py          parser/evaluator for the condition grammar used by the blocks
tools/gg_common.py       loaders, state packing, atlas helpers, JS bridge cache
tools/js_bridge.mjs      runs the pack's own skin_table.js so audits use the real encoder
tools/validate_pack.py    static validation (states, geometry, culling, textures, recipes, lang)
tools/audit_parity.py     oriented-camo art vs super-block art, face by face
tools/audit_materials.py  material flags vs vanilla blocks.json
tools/apply_fixes.py      the fixes in §3, idempotent
tools/package.py          builds release/Gloamguise_False_Facades_v2.9.3.mcaddon
release/                  the built .mcaddon and this report
```

Rebuild end-to-end:

```bash
python tools/apply_fixes.py      # idempotent
python tools/validate_pack.py    # expect: {'INFO': 24}
python tools/package.py
```

## 6. Known limitation of the audit

`tools/audit_parity.py` reports 608/608/635 "visual mismatches" between the panel blocks and
`gg:super_block`. **These are not defects.** `super_block` renders `minecraft:geometry.full_block`,
which maps the `up` UV 180° from the legacy convention the pack compensates for with its 101
pre-rotated `gg_rot_top_*` textures and `minecraft:transformation` rotations; the panel models bake
`[-16,-16]` `up` UVs directly. The two paths therefore reach the same pixels by different routes, which
a JSON-to-JSON comparison cannot reconcile. What *is* verified is that all three panel blocks agree with
each other on every one of the 635 `ORIENTED_CAMO` slots.

Anything that depends on real in-game rendering — pivot/UV sanity of the 12 crafter orientations, the 63
chiseled-bookshelf masks, the 8 vault states, and the `gg:axis` transformation chain — still needs a
visual pass in 1.26.60. The data-side checks say the wiring is right; only the engine can confirm the
result looks right.
