# Gloamguise: False Facades — audit v2.9.2 → fixes v2.9.3 → mask rework v2.9.4

**Audited:** upload `Gloamguise_False_Facades_v2.9.2.md`; mask layer reworked in v2.9.4 (section 7) (a ZIP holding `SuperBlock_BP` 2.9.2 and `SuperBlock_RP` 2.9.2)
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

---

## 7. Mask rework (v2.9.4)

The second pass asked one question of every block: *with this block's actual state, does the mask show
the texture the game would show on every face?* Answering it honestly required first dismantling four
wrong assumptions, each of which had been hiding defects behind false positives.

### 7.1 What the reference data actually says

| Question | What the data proved | Consequence |
|---|---|---|
| Which face does `blocks.json` put the front on? | It describes the **default state**. `minecraft:cardinal_direction` defaults to `south`, legacy `facing_direction` to 0 (`down`). So the art front really is on `south`, not `north`. | A turned state must be compared against `blocks.json` **rotated**, never as written. |
| What does `minecraft:transformation` rotate? | The **geometry** only ([Block Components](https://wiki.bedrock.dev/blocks/block-components#transformation)); `material_instances` keys stay absolute. | A skin may name its front on `north` and still show it on `south`. Comparing face names is meaningless. |
| Why `gg_rot_top_*`? | Those 101 keys are the vanilla top **rotated 180°** — a compensation for the engine spinning a `full_block` top, needed only at `axis 0`, the one axis with no transformation. | They are correct by design; a pixel check must accept a 180° turn on `up`/`down`. |
| Why do native geometries swap `east`/`west`? | A unit cube renders east/west **mirrored**; 25 of the pack's geometries swap the keys to cancel it. | Face-name audits on those geometries report the opposite of the truth. |

The measured answers to these questions are in `tools/verify_faces.py` (rotation + geometry model) and
`tools/build_state_values.py` (authoritative state value lists, from `metadata/vanilladata_modules/
mojang-blocks.json` — 161 states, 0 unresolved).

### 7.2 Defect found and fixed: turned masks kept their top glued to the sky

Masks are turned by `minecraft:transformation`, but materials are absolute, so **138 skins with a
distinct top** (logs, pillars, barrels, soil, deepslate, nylium, sandstone) showed the wrong faces as
soon as the block was not upright: turn a log and its rings stayed horizontal, turn a barrel and the
lid stayed on top.

Root cause: for every skin one art permutation served the horizontal axes and **one served all ten
vertical axes** — so those ten orientations were forced to share a single face layout.

Fix (`tools/fix_axis_rotation.py`): each vertical orientation that needs its own layout gets its own
permutation, derived by carrying the axis-0 layout through that axis's own rotation.

* 97 permutations added, array 1053 → 1150.
* The permutation **space** (`gg:s0 × gg:s1 × gg:s2 × gg:axis` = 10 752) is untouched, so there is no
  state-budget impact — only the array grew.
* Compensations preserved by construction: `gg_rot_top_*`, `gg_full_ax`/`gg_full_az` routing, and the
  east/west mirror cancellation.
* Only **surfaces of revolution** are touched. Skins whose texture set changes per axis (bookshelf
  fronts, the vault shell) are directional by design and are skipped, which is why the tool reports
  `needing a distinct layout: 97` and then `: 0` on the next run.

Verified: `vertical (skin,axis) already correct: 3200, needing a distinct layout: 0`.

### 7.3 Defect found and fixed: states the mask could not express

24 vanilla visual states had no representation at all, so a disguised block always looked like its
default. Each is now a variant skin in a free slot, reusing its parent layout with the textures the
game shows for that state (`tools/add_state_variants.py`):

| Block | State | Textures |
|---|---|---|
| `barrel` | `open_bit` | `barrel_top_open` |
| `frosted_ice` | `age` 1 / 2 / ≥3 | `frosted_ice_1/2/3` |
| `suspicious_sand`, `suspicious_gravel` | `brushed_progress` 1–3 | `suspicious_*_1..3` |
| `sculk_catalyst` | `bloom` | `*_bloom` top and side |
| `creaking_heart` | `dormant` / `active` / `inactive` | per-state top and side |
| `structure_block` | `save` / `load` / `corner` / `data` / `export` | per-mode texture |
| `trial_spawner` | `active` / `inactive` / `ejecting_reward`, × `ominous` | per-state top and side |
| `command_block` | `conditional_bit` | `command_block_conditional` |

Wiring: `variantSkinOf()` in `main.js` maps the live state to the variant slot; `SKIN_VARIANT` in
`skin_table.js` records each variant's parent. One material permutation per axis was added to
`super_block` (+336, array 1150 → 1486) and the same skin at axis 0 to door / trapdoor / glass, so a
door or pane disguised as one of these blocks shows the state too.

### 7.4 Two audit bugs worth recording

Both produced confident, wrong output and are now fixed in `tools/masklib.py`:

1. `ImageChops.difference(a, b).getbbox()` — Pillow ignores pixels whose **alpha is 0**, and the RGB-only
   difference of two opaque RGBA textures is exactly that. Every comparison therefore reported
   "identical". Replaced with a byte comparison.
2. Comparing artwork by **texture name** treats `gg_rot_top_*` and `gg_audit_*` aliases as different
   pictures, producing ~1300 phantom mismatches. Comparisons are pixel-based, with aliases collapsed.

### 7.5 Scope decision

Slabs, stairs, fences, walls, panels, doors and trapdoors are disguised as **full cubes**: the mask is
always `geometry.full_block` and only the texture is borrowed. That is a deliberate product decision,
not a defect, and it was left alone. Shape, `minecraft:vertical_half`, `weirdo_direction`,
`upside_down_bit` and `minecraft:corner` therefore do not affect a disguise's geometry.

### 7.6 Verification

| Check | Result |
|---|---|
| `validate_pack.py` | 0 ERROR, 0 WARN, 30 INFO |
| `verify_faces.py` (state → art, per face) | 5 846 states checked |
| Art fidelity (textures vs the block's own face set) | 15 246 uses verified |
| Turned top/bottom | 97 → 0 skins needing a fix |
| Inexpressible visual states, provable from shipped art | 3 → 0 |
| `package.py` | 447 files, 770.9 KiB, byte-identical to `src`, zip OK |

A visual pass in 1.26.60 is still the only way to confirm rendering: the data-side checks say the
wiring is right, but only the engine shows the pixels.
