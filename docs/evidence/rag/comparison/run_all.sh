#!/bin/sh
# Full development run. Order: B0 twice (noise), then the three non-LLM arms, then A, then the sensitivity run.
cd "$(dirname "$0")/../../../../apps/backend" || exit 1
B="../../docs/evidence/rag/comparison/hierarchy_bench.py"
OUT="../../docs/evidence/rag/comparison/results"
export PYTHONIOENCODING=utf-8
py=.venv/Scripts/python.exe
$py $B run B0 --tag r1 --out $OUT
$py $B run B0 --tag r2 --out $OUT
$py $B run HSA HSB H --out $OUT
$py $B run A --out $OUT
$py $B run HSA --statuses confirme,probable --tag probable --out $OUT
echo ALL-DONE
