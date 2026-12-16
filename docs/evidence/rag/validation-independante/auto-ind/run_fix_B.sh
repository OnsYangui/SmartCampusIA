#!/bin/sh
# ONE targeted B-only fill pass (seed namespace 6000), then revalidation. No benchmark.
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
python generate.py B --fill --offset 6000 > log-B-fill6000.txt 2>&1
python validate.py > validate.log 2>&1
echo ALL-DONE-FIXB $?
