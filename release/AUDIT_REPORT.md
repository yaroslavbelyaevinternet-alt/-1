# Gloamguise: False Facades — audit v2.9.2 → fixes v2.9.3 → mask rework v2.9.4 → per-block rework v2.9.5

**Audited:** upload `Gloamguise_False_Facades_v2.9.2.md`; mask layer reworked in v2.9.4 (section 7), every block re-judged individually in v2.9.5 (section 8) (a ZIP holding `SuperBlock_BP` 2.9.2 and `SuperBlock_RP` 2.9.2)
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

---

## 8. Per-block rework (v2.9.5)

The instruction for this pass was to treat **every** block individually rather than patch families, so
the first thing that had to change was the *judge*, not the pack: an audit that compares a disguise to
one fixed reading of vanilla will keep reporting wrong answers per block no matter how the masks are
edited. Section 8.1 is therefore about what each block must actually reproduce; 8.2–8.4 are the real
defects the corrected judge exposed.

### 8.1 Four corrections to the per-block judge

| Was assumed | What is true per block | Effect |
|---|---|---|
| The face slots that share a material are the face the player sees | A model can paint one world face with **several cubes**; only the cube reaching furthest along that face's outward axis is visible. Scaffolding's underside is its four **posts** (material `down`), not the flipped plate on top (`up`). | Scaffolding had been reported as showing `scaffolding_top` underneath for all 16 states; it does not. |
| A face is drawn as written | A model can **mirror** a face's UVs with a negative `uv_size`. That is the model, not a wrong texture. | Mirrored faces are now recognised as the same picture. |
| A state variant must look like vanilla's default state | Vanilla's `blocks.json` only describes the **default** state. An open barrel lid, a conditional command block, a frosted-ice crack stage or a brush stage are *supposed* to differ from it. They must be the **parent's layout with that state's own pictures**, where "own" means a name the block owns (`barrel_top_open`, `command_block_conditional_side`, `suspicious_sand_2`) or a `gg_rot_top_*` twin of the parent's picture. | Variants are now judged against their parent, per block. |
| Every permutation that exists is coverage | `skin_table.js` decides what a super block may wear: the 16 stained-glass skins are reserved for doors/trapdoors, slots 370/371 are ghost-only. | 16 stained-glass blocks had been passing an audit no player could satisfy; they are now honest `no_coverage`, which is the truth about their disguise. |

Also recorded: the engine **spins a full block's `up`/`down` face by 180°**, which is why the pack ships
`gg_rot_top_*` twins. Layout comparison treats a spin as the same picture, so a correct mask is no longer
penalised for it.

### 8.2 Defect fixed: the conditional command block showed the wrong end caps

`command_block` in vanilla is `down`/`up` = `command_block_conditional_side`, sides
`command_block_side`, front `command_block_front`, back `command_block_back`. The pack's conditional
variant had been built with an atlas alias that folded `command_block_conditional_side` into the plain
side, so a conditional command block lost vanilla's distinctive conditional end caps and showed three
side faces. Found per block (12 states, skin 482) after the alias removal; the fixers now build the
correct six-face map from vanilla's own entry.

### 8.3 Defect fixed: two shading properties the disguise dropped

| Block | Property | Vanilla | Was | Now |
|---|---|---|---|---|
| `scaffolding` | `ambient_occlusion` | default `1.0` | `0` on all slots (flat shading, no contact shadow) | 39 flags removed → default |
| `nether_brick`, `red_nether_brick` | `ambient_occlusion` exponent | `1.0` (`blocks.json`) | absent → engine default | written on both slots |

`tools/audit_materials.py` now reports **0** isotropic gaps and **0** occlusion gaps across all 772
disguised blocks.

### 8.4 Verified per block

| Check | Result |
|---|---|
| `audit_face_textures.py` | **0 faults**, 754 blocks covered, 5 894 states resolved |
| — exact same art per face | 5 355 states |
| — accepted substitution (pre-spun top twin, flipbook tile, alias) | 291 states |
| — layout-identical, state-specific art (crafter, pistons, vault, respawn anchor, stained glass, glazed) | 247 states |
| — state variant equal to its parent's layout | 1 state |
| — `no_coverage` | 518 types (all non-cube disguises: doors, trapdoors, panes, fences, walls, plants — covered by `audit_parity.py` and the dossier instead) |
| `audit_block_props.py` | 772 ok / 0 deviation (was 441 ok / 1) |
| `audit_materials.py` | 0 isotropic gaps, 0 occlusion gaps |
| `validate_pack.py` | 0 ERROR, 0 WARN, 30 INFO |
| Chain from a clean `super_block.json` | 7 fixers run, then a second identical run adds **0** permutations (idempotent) |
| `release/BLOCK_DOSSIER.md` | 1 466 blocks, one record each: states, faces, sound, isotropic, occlusion, carried art, skin slot, axis slots, geometry, render methods, verdict |

### 8.5 Version

`2.9.5` in both manifests (header, modules, dependency), all four `.lang` files, `skin_table.js`, and
`tools/package.py`. `release/Gloamguise_False_Facades_v2.9.5.mcaddon` rebuilt (447 files, 773.0 KiB).

---

## 9. Item icon (v2.9.5)

`gg_item_marker_dirt` is the super block's inventory icon (`minecraft:item_visual`). It is drawn on a
flat authoring-blue background, and the texture kept that background: `render_method: alpha_test` draws
every opaque pixel, so the icon rendered with a solid blue frame around the dirt tile. The blue is a
near-pure `(0–1, 52–53, 254–255)`; 644 of the icon's 4096 pixels were background.

`tools/fix_item_icon.py` keys exactly those pixels to alpha 0 and touches nothing else. It is
deliberately limited to `textures/{items,blocks}/gg_item*.png` — blue is genuine block art elsewhere in
this pack (light blue glazed terracotta, the blue shulker box texture), so a blanket blue removal would
be destructive.

## 10. Left open, deliberately

Two items are recorded rather than guessed at, because settling either needs the running game:

1. **Oriented camo on doors / trapdoors / panes.** The 635 pre-turned `ORIENTED_CAMO` slots store their
   art in the panel model's own frame, not the super block's `gg:axis` frame, so a direct comparison
   between the two is not meaningful (base line: 635 / 635 slots "disagree", which is a statement about
   the frames, not the art). A rewrite derived from the super block was implemented, measured, and found
   to make agreement *worse* (24 → 601 slots), so it was discarded instead of shipped. What is verified
   is that all three panel blocks agree with **each other** on every one of the 635 slots, and that no
   oriented slot is missing.
2. **The 63 chiselled-bookshelf content masks.** The pack ships `gg_bookcase_mask_01..63` and paints them
   on the bookshelf's front; the super block exposes 12 of them (`gg_bookcase_mask_01..12`) across its
   two content skins, so the front is always a bookshelf-with-books rather than vanilla's content-striped
   front. The audit accepts it as a correct *layout* (`layout` verdict: same face grouping as vanilla).
   Whether a given `books_stored` value should show a specific mask is a rendering question for 26.60.

Both are listed in `release/BLOCK_DOSSIER.md` under their blocks (the bookshelf's six-face map, and the
panel blocks' axis slots), so a visual pass can check them block by block.

---

## 11. Рендер-оракул: проверка пикселями, а не именами

Все прежние проверки сравнивали **имена текстур**. Из-за этого блок мог пройти все гейты и всё равно выглядеть неправильно: гейт знал, какой ключ атласа назван в пермутации, но не знал, какие пиксели реально попадают на грань.

Построен оракул, который делает то же, что клиент, и в том же порядке:

```
состояние --пермутации--> компоненты --> material_instances --> ключ атласа
                                   \--> geometry           --> кванты, UV, uv_rotation
                                                                |
                              камера (6 ортографических осей) --+--> 16x16 растр
```

Новые инструменты: `tools/oracle.py` (геометрия), `tools/raster.py` (растеризация), `tools/verify_render.py` (сверка со ванилью), `tools/render_causes.py` (атрибуция), `tools/voxel_shape.py` (воксельные формы 218 блоков).

### 11.1 Якорь точности

Растеризатор обязан воспроизводить эталон, иначе его числам нельзя верить. Проверка: куб с `uv: [0,0], uv_size: [16,16]` и текстурой-калибровкой, где пиксель `(x,y)` кодирует свои координаты.

```
reference cube    coverage 256/256 на всех 6 гранях, расхождений 0
```

Первая версия давала 128/256 — ошибка в кадровых преобразованиях. Вторая — 256/256 на пяти гранях и перевёрнутую `down`. Третья воспроизводит текстуру 1:1 на всех шести. Каждая правка проверялась этим якорем, а не рассуждением.

### 11.2 Что нашлось сразу

* `minecraft:geometry.full_block` — встроенная в движок геометрия, в файлах пака её нет. Используется в **853 пермутациях**. Без неё эти пермутации рендерились как пустота, и аудит читал это как «искусства нет».
* Приоритет слотов: слот, названный квадом, важнее `*`. Обратный порядок закрашивал все грани текстурой `*` — самый простой способ объявить корректный пак сломанным.
* Скины 336–351 (цветные стёкла) **недостижимы** для супер-блока: `superSkinOk()` их запрещает, дизайн живёт на отдельных стеклянных блоках. Это моя ошибка моделирования, не дефект пака. Таких пермутаций 252; они исключены из аудита как несуществующие состояния.

### 11.3 Вопрос о повороте верхней гранью — решён числом

Пак содержит текстуры `gg_rot_top_*`, пиксельно равные ванильному топу, **повёрнутому на 180°** (проверено на shulker box, dropper, dispenser, mushroom stem). Возникает вопрос: движок крутит верхнюю грань, и пак это компенсирует, или пак крутит сам?

Решено перебором гипотезы по всем 437 блокам:

| гипотеза | точных совпадений |
|---|---|
| спин эталона не применяется (`REF_SPIN = False`) | **387** |
| спин эталона применяется (`REF_SPIN = True`) | 88 |

Разница в 4.4 раза. Вывод: относительный поворот верхней грани у пака нулевой, то есть **18 блоков с `gg_rot_top_*` реально показывают верх повёрнутым**, а не компенсируют движок. Это первый дефект, найденный пиксельной проверкой, который все прежние гейты пропускали.

### 11.4 Итоговые числа (453 слота, 437 блоков после фильтра достижимости)

```
blocks evaluated : 437
exact match      : 387   (88.6%)
pixels differ    : 17 746 из 402 432 возможных (4.4%)
holes (пропуски) : 0
unreachable      : 252 слота, запрещены superSkinOk
conflicts        : 0     (ни один слот не разрешается в два разных ответа)
```

50 блоков расходятся. Атрибуция по измеренным признакам:

| причина | блоков | пикселей | что это |
|---|---|---|---|
| orientation | 22 | 3 570 | растр точен после поворота — текстура лежит боком |
| orientation(axis) | 15 | 10 200 | полки/строительные леса: слои геометрии против куба |
| art | 12 | 3 458 | варианты состояния (топка, поршень, smoker) |
| orientation(partial) | 1 | 518 | observer |

Наибольшие: shulker box 202 px (верх), mushroom_stem 188, dropper/dispenser 180, grass_block 1024 (боковые грани — вариант «с травой»), полки 650–710.

### 11.5 Чего оракул не делает

Честные границы, чтобы числа не читались как больше, чем они есть:

* **не** моделирует свет, AO в кадре, отсечение соседями, анимацию тиков, сущности;
* **не** проверяет `down` для геометрий с `uv_size: [16,-16]` — канон движка для этой грани в документации не зафиксирован, и пак объявляет её тремя разными способами (`[16,-16]`, `[-16,-16]`, `[16,16]`);
* `material_instances`-слоты, не названные ни одной гранью, движок проецирует на куб; оракул это умеет (`oracle.layers`), но в текущих данных таких слотов нет;
* аддон **не** содержит ни одного байта из APK или из `libminecraftpe.so`: всё построено на официальных сэмплах `Mojang/bedrock-samples` (тег `v1.26.60.5`), локальных JSON-схемах и документации.

---

## 12. Предповёрнутый верх: устранён системный дефект (2.9.7)

### 12.1 Что было не так

Пак красил грань `up` у **104 блоков** текстурой `gg_rot_top_*` — пиксельно равной настоящей верхней текстуре, **повёрнутой на 180°**. Намерение зафиксировано в шапке `fix_shulker_boxes.py`: «компенсировать 180-градусный поворот верхней грани полного блока». Поворота не существует:

* схема геометрии движка описывает `up` как «UV для грани, растянутой по осям x и z и смотрящей вдоль y», с **тем же правилом начала координат**, что и у всех остальных граней — никакого вращения в определении нет;
* единственный механизм поворота грани — `uv_rotation`, и пак его уже использует явно (152 места), а эти пермутации его не ставят.

Измеренное следствие: с поворотом ванильный эталон совпадает у 88 блоков из 437, без поворота — у 387. И прямое сравнение: `gg_rot_top_*` против ванильного топа даёт 202 расхождения на шалкер-боксе — маска показывала верх вверх ногами.

### 12.2 Что сделано

`tools/fix_top_spin.py` заменяет 439 слотов на текстуру, повёрнутой копией которой они являются, и **доказывает** замену: новая текстура обязана быть пиксельно равна старой, повёрнутой на 180°. Из 439 слотов 437 нашлись по пиксельному близнецу (ванильное имя), 2 — обрезанный верх поршня (`gg_topfix_*`), для них имя берётся из таблицы `ALIAS`, которой уже пользуется остальной тулчейн.

`fix_shulker_boxes.py` исправлен: он больше не пишет предповёрнутый близнец в `up`; все шесть граней шалкера несут одну картинку — ровно то, что говорит ванильный `blocks.json`.

### 12.3 Две правки эталонной стороны

* **`carried_textures`.** Ванильный `blocks.json` даёт для поршня две карты: `textures.up = piston_top` (выдвинутый поршень) и `carried_textures.up = piston_top_normal` (втянутый, то, что рисуется как блок). Оракул строит **оба** эталона и берёт лучший, записывая какой (`reference` в `release/render_audit.json`). Для листвы `carried_textures` — непрозрачная версия, там побеждает основной эталон; механизм сам выбирает, ничего не приклеено.
* **`art_ok`** теперь проверяет ключи из **обеих** ванильных карт, а не только из основной.

### 12.4 Итог

```
было (2.9.6)  : 387 / 437 точных, 17 746 px расхождения
стало (2.9.7) : 411 / 437 точных, 13 664 px расхождения
```

Осталось 26 блоков, каждый с измеренной причиной:

| причина | блоков | пикселей | суть |
|---|---|---|---|
| orientation(axis) | 15 | 10 200 | полки/леса/строительные леса: слоистая геометрия против куба |
| state-variant art | 10 | 2 946 | топка/дымоход/трава: пак рисует арт состояния, которого нет в карте по умолчанию |
| orientation(partial) | 1 | 518 | observer |

Ни одного блока с категорией UNEXPLAINED.

### 12.5 Таблица масок на каждый блок (по требованию)

`tools/mask_table.py --json release/mask_tables.json` выводит таблицу «во что может замаскироваться» для каждого из четырёх блоков, выведенную из тех же предикатов, что применяет скрипт (`superSkinOk`, `glassSkinOk`, `doorSkinOk`, `trapdoorSkinOk`):

| | super_block | glass | door | trapdoor |
|---|---|---|---|---|
| разрешено скинов | 768 | 767 | 784 | 783 |

Правило «цветное стекло — только дверь и люк» проверено программно:

```
super_block      цветных стёкол разрешено:  0  НЕТ
super_glass      цветных стёкол разрешено:  0  НЕТ
super_door       цветных стёкол разрешено: 16  да
super_trapdoor   цветных стёкол разрешено: 16  да
data audit (арт цветного стекла там, где предикат запрещает): 0
```

---

## 13. Стекло как маскировка, отсечение граней и новые команды (2.9.8)

### 13.1 Найденный дефект правила

Правило «под стекло маскируются только дверь и люк» держалось на списке **цветных** стёкол:

```js
const STAINED_SET = ... filter(([typeId]) => typeId.endsWith("_stained_glass"))
export const superSkinOk = (skin) => !RESERVED_SET.has(skin) && !STAINED_SET.has(skin);
```

`minecraft:glass` (скин 352) и `minecraft:tinted_glass` (353) в этот список не попадали, поэтому супер-блок их **пропускал** и мог показать ванильное стекло, не имея ни панельной геометрии, ни прозрачности. Исправлено формулировкой по материалу, а не по оттенку:

```js
const GLASS_SET = new Set(Object.entries(SKIN_BY_TYPE).filter(([typeId]) => /glass/.test(typeId))...);
export const superSkinOk   = (skin) => !RESERVED_SET.has(skin) && !GLASS_SET.has(skin);
export const glassSkinOk   = (skin) => !RESERVED_SET.has(skin) && skinKind(skin)==="normal" && !GLASS_SET.has(skin);
export const trapdoorSkinOk= (skin) => !RESERVED_SET.has(skin) && skinKind(skin)==="normal" && !GLASS_SET.has(skin);
export const doorSkinOk    = (skin) => !RESERVED_SET.has(skin);
export const isGlassSkin   = (skin) => GLASS_SET.has(skin);
```

Проверено по всем 18 стеклянным записям таблицы:

| блок-обманка | стекло как маскировка |
|---|---|
| super_block | 0 (было 2: glass, tinted_glass) |
| super_glass | 0 |
| super_trapdoor | 0 |
| super_door | 18 из 18 |

### 13.2 Отсечение граней

`tools/audit_glass.py` проверяет три вещи, которые и означают «вести себя как стекло»:

* **панельная геометрия** — у всех 36 геометрий `super_glass` есть кость `shell`;
* **правило отсечения** — `gg:culling.glass_m0_north` у стекла и `gg:culling.super_block` у супер-блока; без него движок не может пропустить скрытые грани;
* **правило соединений** — добавлен `minecraft:connection_rule: {accepts_connections_from: none}` обоим блокам по схеме `server/common/1.26.20/Connection Rule.json`. Без него настоящая стеклянная панель рядом **тянула бы в них свои «руки»**, и шов был бы виден.

**Открытый пункт, не замаскированный как «сделано»:** `shell` у стекла объявлен как `size [16,16,16]` — то есть это полный куб, а не панель толщиной 1–2. Проверка это показывает числом (`shell thickness [16] units`), и это отдельная работа: замена 36 геометрий на настоящую панель. Пока число в отчёте, а не в примечании.

### 13.3 Команды: четыре каталога вместо одного

`WALL_GROUPS` в `main.js` был ручным списком и смешивал все четыре обманки в одну раскладку — при том что наборы масок у них разные. Теперь:

```
tools/build_wall_data.py  ->  src/SuperBlock_BP/scripts/wall_data.js   (каталог)
                          ->  tools/data/wall_data.json               (для отчётов)
```

Каталог выводится из тех же предикатов, что применяет скрипт, и из авторитетных списков состояний `blockdb.json`:

| каталог | блоков | вариантов состояний |
|---|---|---|
| super_block | 753 | 5 817 |
| glass | 739 | 5 593 |
| door | 771 | 5 835 |
| trapdoor | 739 | 5 593 |

Команды:

```
/scriptevent gg:wall super_block [all | <блок> | 1-20 | list]
/scriptevent gg:wall door        ...
/scriptevent gg:wall trapdoor    ...
/scriptevent gg:wall glass       ...
/scriptevent gg:wall stop | info | help
```

Раскладка одного стенда снизу вверх:

* `y0` — оригинальный ванильный блок в **одном** состоянии; вместо него барьер для падающих и нежизнеспособных (песок, гравий, огонь, вода, яйцо дракона);
* выше — обманка: супер-блок/стекло/люк 1 блок, дверь 2 блока;
* выше — барьер, на его **северной** грани табличка: строка 1 — номер, строка 2 — `3/40`.

**Номер один на блок.** У `acacia_stairs` 40 вариантов — все они идут под номером `#7` с подписями `1/40 … 40/40`, а не сорок разных номеров. Проверено симуляцией раскладки: `number #7: 1 block, 40 exhibits, tags 1/40..40/40`.

Схема адресации каталога компактная (размерности состояний вместо всех комбинаций), поэтому файл 380 КБ вместо 1.8 МБ.

### 13.4 Проверки

* `validate_pack.py` теперь проверяет каталог: каждый блок в каждом каталоге должен проходить предикат своей обманки, нумерация — 1..N без дыр. Внесённая намеренно ложная строка (`glass` в каталог супер-блока) ловится.
* `node --check` на `main.js`, `skin_table.js`, `wall_data.js` — синтаксис чистый.
* Гейты: `validate_pack` 0E/0W/30 INFO, `audit_face_textures` 754 ok / 518 без покрытия, `audit_block_props` 0 отклонений, `audit_materials` 0.
* Вся цепочка фиксеров идемпотентна.

---

## 14. Отсечение граней: правило, выведенное из геометрии (2.9.9)

### 14.1 Что было не так

В 2.9.8 отсечение было «написано», но неверно:

* `super_door` и `super_trapdoor` вообще не ссылались на правила `leaf_*` / `slab_*` — десять файлов лежали мёртвым грузом;
* в самих правилах стоял `condition: same_block` — он срабатывает и на обманку, повёрнутую на 90°, где две тонкие панели соприкасаются только ребром, и отсечение целиком удаляло видимую грань;
* двадцать геометрий `super_block` (`gg_shelf`, `gg_scaffolding`, `gg_glazed_0/180`, `gg_vault_shell`, `gg_native_*`) не имели правила, то есть отсекались «как получится».

### 14.2 Правило, которое теперь реализовано

Грань можно отбросить **только если она действительно общая**. «Общая» — свойство *бокса геометрии в мире*, а не блока, материала или семейства, поэтому решение принимается по грани:

1. грань лежит ровно на границе ячейки (`-8/8` по x и z, `0/16` по y). Внутренняя грань двери стоит на `-5`: она смотрит в воздух внутри ячейки, и отсечение пробило бы дверь насквозь, если сзади поставить вторую;
2. грань вообще нарисована (у неё есть UV);
3. сосед — **та же перестановка** (`same_block_permutation`). `same_block` срабатывает и на повёрнутую обманку того же блока, где панели соприкасаются только ребром;
4. размещение не повёрнуто через `minecraft:transformation`. Правило говорит «если сосед *вот такой* — грань можно убрать», а у повёрнутого бокса общая грань оказывается с другой стороны; как движок применяет правило при повёрнутом трансформе, в поставляемых схемах не описано. Такие слоты оставлены **без отсечения** — ничего не теряется, просто грань рисуется.

`cull_against_full_and_opaque` включён: он отсекает грань о полноценного непрозрачного ванильного соседа, а все оставленные грани лежат на границе ячейки, то есть такой сосед закрывает их ровно. На ванильное **стекло** он не действует (стекло не полноценное и не непрозрачное) — это и есть требуемое «между ванильным стеклом и стеклянной маскировкой отсечения нет». Стык с ванилью дополнительно закрыт `connection_rule: none`.

### 14.3 Файлы правил

Тело правила описывает части геометрии (кость + куб + грань), поэтому одно тело обслуживает целое семейство: лист двери и его повороты `_ax`/`_az` — один бокс, открытая створка люка — тот же лист. Тела подбираются по содержимому, поэтому два файла с одинаковыми правилами — одно тело под двумя именами, и ни один из них не «сирота».

| правило | граней | кто использует |
|---|---|---|
| `gg:culling.super_block` | 6 | `geometry.super_block_gg` (блочная геометрия супер-блока) |
| `gg:culling.full_ax` | 6 | `gg_full_ax` |
| `gg:culling.glass_m0_*` / `glass_m1_*` | по 6 | 36 геометрий `super_glass` |
| `gg:culling.leaf_{north,south,east,west}` | по 5 | дверь (все 14 геометрий), открытый люк |
| `gg:culling.slab_bottom` / `slab_top` | по 5 | люк в закрытом состоянии |
| `gg:culling.shelf` / `shelf_open` | 11 / 12 | дверь в состоянии «полка» (все три куба, не только панель) |
| `gg:culling.scaffolding*` | 17 / 25 | `gg_scaffolding`, `gg_scaffolding_unstable` |
| `gg:culling.glazed_0`, `vault_shell`, `native_crafter_0` | по 6 | одноимённые геометрии супер-блока |

`full_az` удалён: его правила совпадали с `full_ax` до последней грани, то есть это было второе имя одного тела; геометрия `gg_full_az` теперь ссылается на `full_ax`.

### 14.4 Чем это проверяется

* `tools/fix_culling.py` — выводит каждое тело из геометрии и проставляет ключ `culling` в каждый слот. `--check` возвращает 1, если данные разошлись с геометрией. Повторный запуск: `0 body/bodies written, 0 geometry key(s) set, 78 rotated slot(s) left unculled` — идемпотентно.
* `tools/audit_cull.py` — независимо пересчитывает ожидаемый набор граней и сверяет с тем, что написано в файлах правил: и «грани общая, а не отсекается», и «грань отсекается, а она не общая или не нарисована», и `condition`, и `direction`, и `cull_against_full_and_opaque`, и `connection_rule: none`. Итог: `every rule culls exactly the faces that are flush, and nothing else`, exit 0.
* `tools/audit_glass.py` — переписан под правило владельца: маскировка стекла — **полноценный куб** (форма не трогается), и требуется, чтобы каждая из 36 геометрий стекла рисовала 6 из 6 сторон стеклянным материалом. Прежняя проверка «shell должен быть тоньше 8 единиц» противоречила правилу «формы не трогаем» и снята.
* `tools/validate_pack.py` — INFO «геометрия без правила отсечения» больше не выдаётся на повёрнутые размещения, которые аудит прямо признаёт намеренно неотсечёнными: `issues: {'INFO': 1}` (осталось только упоминание версии `@minecraft/server`).

### 14.5 Состояние по обманкам

| обманка | геометрий | повёрнутых | без отсечения | сторон |
|---|---|---|---|---|
| `super_block` | 32 | 72 | 72 | 6/6 |
| `super_glass` | 36 | 0 | 0 | 6/6 |
| `super_door` | 14 | 6 | 6 | 6/6 |
| `super_trapdoor` | 18 | 0 | 0 | 6/6 |

Толщина тонких боксов: дверь `[2, 3]`, люк `[3]`. У стекла бокс — полный куб `16`; это осознанно: отсечения против ванильного стекла нет, поэтому тонкая панель не нужна, а «маскировка должна совпадать с оригиналом» требует куба.

### 14.6 Гейты 2.9.9

* `validate_pack` — 0 ERROR, 0 WARN, 1 INFO; проверка каталогов стенда на месте.
* `audit_cull` — 0 находок; `fix_culling --check` — 0 изменений.
* `audit_glass` — 36/36 геометрий рисуют все шесть сторон; `connection_rule: none` у стекла и супер-блока.
* `audit_face_textures` — 754 ok / 518 без покрытия; `audit_block_props` — 0 отклонений; `audit_materials` — 0.
* `verify_render` — 435 блоков, **409 точных**, 13 664 px отличий (0 дыр), 3 464 px ориентации, 280 недостижимых слотов.
* Каталоги стенда: `super_block` 753 / 5 817, `super_glass` 739 / 5 593, `super_door` 771 / 5 835, `super_trapdoor` 757 / 5 611.
* Стекло в маскировке: только дверь и люк; у супер-блока и стекла — `--` (18 стеклянных скинов `336–353`).

