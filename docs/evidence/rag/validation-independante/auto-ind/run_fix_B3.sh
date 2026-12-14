#!/bin/sh
# FINAL authorised B-only fill (3 answerable slots, seed namespace 8000), then audit, sensitivity list and validation. No benchmark.
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
python generate.py B --fill --offset 8000 > log-B-fill8000.txt 2>&1
python audit_cross.py > audit.log 2>&1
python sensitivity.py > sensitivity.log 2>&1
python validate.py > validate.log 2>&1
echo ALL-DONE-FIXB3 $?
