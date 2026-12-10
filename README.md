# Gloamguise: False Facades — 3.0.0 (Bedrock 1.26.70)

Пак переведён на **1.26.70** и `@minecraft/server` **2.12.0**; трава и верх стекла переработаны.
Эталон данных — Mojang `bedrock-samples` **v1.26.70.3**.

* **`release/CHANGELOG_3.0.0.md`** — что именно было сломано в траве и в верхе стекла, как исправлено
  и чем проверено (по-русски, с числами).
* **`release/AUDIT_REPORT.md`** — исходный аудит: что проверялось и что сознательно не трогалось.
* **`release/BLOCK_DOSSIER.md`** — по записи на блок: состояния, грани, звук, свойства материалов,
  слот скина, оси, геометрия, вердикт.
* **`release/Gloamguise_False_Facades_v3.0.0.mcaddon`** — установочный аддон (BP + RP).
* `src/` — исходники пака, `tools/` — все аудиты и сборка, чтобы любую цифру из отчёта можно было
  пересчитать.

## Сборка травы и стекла

```bash
python tools/grass_palette.py       # 18 цветов / 90 биомов из клиентского колормапа
python tools/build_grass_art.py     # текстуры: бок и верх на каждый цвет
python tools/fix_grass_skin.py      # один источник тонирования на грань
python tools/fix_glass_geo.py       # верх/низ/бока в геометриях стекла
python tools/fix_glass_top.py       # top/bottom из маски супер-блока
python tools/bump_version.py        # 1.26.70 / 2.12.0 / format_version блоков
```

The mask layer is rebuilt by a chain of per-block fixers, each of which leaves the file
unchanged on a second run:

```bash
for f in fix_render_methods fix_named_faces fix_missing_faces fix_face_layouts \
         fix_shulker_boxes fix_face_art fix_face_override; do python tools/$f.py; done
python tools/audit_face_textures.py   # 0 faults over 754 covered blocks
python tools/audit_materials.py       # 0 isotropic / occlusion gaps
python tools/build_block_dossier.py   # release/BLOCK_DOSSIER.md, one record per block
```

```bash
python tools/apply_fixes.py      # apply the audited fixes (idempotent)
python tools/fix_culling.py      # derive every culling rule from the geometry (idempotent)
python tools/audit_cull.py       # every rule must cull exactly the flush faces, nothing else
python tools/validate_pack.py    # static validation; expect 0 ERROR, 0 WARN, 1 INFO
python tools/package.py          # rebuild release/Gloamguise_False_Facades_v3.0.0.mcaddon
```

The audit needs the vanilla data checkout at `/tmp/bedrock-samples` (tag `v1.26.70.3`) and a Python venv
with `jsonschema`; Node is used to run the pack's own `skin_table.js` so the checks exercise the real
encoder rather than a re-implementation.
