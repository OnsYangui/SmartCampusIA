#!/bin/sh
# ONE B-only fill pass (seed namespace 7000, 9 slots), then audit + validation. No benchmark.
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
python generate.py B --fill --offset 7000 > log-B-fill7000.txt 2>&1
python audit_cross.py > audit.log 2>&1
python validate.py > validate.log 2>&1
echo ALL-DONE-FIXB2 $?
