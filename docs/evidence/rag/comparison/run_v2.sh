#!/bin/sh
# Replay of the three H+S variants with the v2 resolver (RESOLVEUR-V2.md). v1 results are kept untouched.
cd "$(dirname "$0")/../../../../apps/backend" || exit 1
B="../../docs/evidence/rag/comparison/hierarchy_bench.py"
OUT="../../docs/evidence/rag/comparison/results"
export PYTHONIOENCODING=utf-8
py=.venv/Scripts/python.exe
$py $B run HSA --resolver v2 --tag v2 --out $OUT
$py $B run HSB --resolver v2 --tag v2 --out $OUT
$py $B run HSA --resolver v2 --statuses confirme,probable --tag probable-v2 --out $OUT
echo ALL-DONE-V2
