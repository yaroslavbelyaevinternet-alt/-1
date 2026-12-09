# Gloamguise: False Facades — 1.26.60 audit & build

Audit of the uploaded **v2.9.2** add-on against Mojang `bedrock-samples` **v1.26.60.5**, plus a rebuilt
**v2.9.3** with the defects fixed.

* **`release/AUDIT_REPORT.md`** — what was checked, what was fixed, and what was deliberately left alone.
* **`release/Gloamguise_False_Facades_v2.9.3.mcaddon`** — installable add-on (behaviour + resource pack).
* `src/` — the pack sources (behaviour pack `SuperBlock_BP`, resource pack `SuperBlock_RP`).
* `tools/` — the audit and build scripts, so every claim in the report is reproducible.

```bash
python tools/apply_fixes.py      # apply the audited fixes (idempotent)
python tools/validate_pack.py    # static validation; expect {'INFO': 24}, no errors/warnings
python tools/package.py          # rebuild release/Gloamguise_False_Facades_v2.9.3.mcaddon
```

The audit needs the vanilla data checkout at `/tmp/bedrock-samples` (tag `v1.26.60.5`) and a Python venv
with `jsonschema`; Node is used to run the pack's own `skin_table.js` so the checks exercise the real
encoder rather than a re-implementation.
