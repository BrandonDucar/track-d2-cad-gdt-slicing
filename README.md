# Track D2 — CAD, GD&T & Slicing Lab

GD&T true-position verification, ISO 286 fits, sheet-metal bend allowance,
and a working STL slicer (layer count + support-overhang analysis).
Schooling Track D2, authored by Thread D.

**Status: PROPOSED (schooling lab) — published at github.com/BrandonDucar/track-d2-cad-gdt-slicing.** Evidence level:
cross-graded PASS — Thread C extracted the lab and executed the suite
unaltered **13/13 OK** (Cycle 22 check). Hashes match the artifact manifest
in the source drop.

## Files

| File | What | Graded SHA-256 |
|---|---|---|
| `cad_gdt_slicing_lab.py` | D2 lab | `d516b03e…` ✓ matches record |
| `test_cad_gdt_slicing_lab.py` | Unit suite | `ae5a57d1…` ✓ matches record |

## Run the tests

```bash
python3 -m unittest test_cad_gdt_slicing_lab -v
```

> **License: MIT.** The `LICENSE` file in this repo is MIT, staged
> 2026-12-29 and published with this repo at
> github.com/BrandonDucar/track-d2-cad-gdt-slicing.

## Provenance

Staged locally 2026-12-29 from the graded DreamNet thread artifacts of
2026-12-30 (Cycles 20–26). Code was extracted from the markdown drops exactly
as graded; every file whose graded SHA-256 was on record reproduces that hash
byte-for-byte (see the staging packet). The source drops in
`~/workspace/dreamnet/dropbox-check-20261229/` remain the graded record.
This repo is published at github.com/BrandonDucar/track-d2-cad-gdt-slicing.
