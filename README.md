# Gloamguise: False Facades — 1.26.60 audit & build

Audit of the uploaded **v2.9.2** add-on against Mojang `bedrock-samples` **v1.26.60.5**, plus a rebuilt
**v2.9.9** with the defects fixed — every block re-judged and re-verified on its own.

* **`release/AUDIT_REPORT.md`** — what was checked, what was fixed, and what was deliberately left alone.
* **`release/BLOCK_DOSSIER.md`** — one record per block: states, faces, sound, material properties, skin slot, axes, geometry, verdict.
* **`release/Gloamguise_False_Facades_v2.9.9.mcaddon`** — installable add-on (behaviour + resource pack).
* `src/` — the pack sources (behaviour pack `SuperBlock_BP`, resource pack `SuperBlock_RP`).
* `tools/` — the audit and build scripts, so every claim in the report is reproducible.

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
python tools/package.py          # rebuild release/Gloamguise_False_Facades_v2.9.9.mcaddon
```

The audit needs the vanilla data checkout at `/tmp/bedrock-samples` (tag `v1.26.60.5`) and a Python venv
with `jsonschema`; Node is used to run the pack's own `skin_table.js` so the checks exercise the real
encoder rather than a re-implementation.
