#!/bin/sh
# Waits for the running B process to finish naturally, then: fill A, fill B, diagnostic D, validation. No benchmark.
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
until grep -q ALL-DONE-GEN run_generation.log 2>/dev/null; do sleep 30; done
python generate.py A --fill > log-A-fill.txt 2>&1
python generate.py B --fill > log-B-fill.txt 2>&1
python generate.py D > log-D.txt 2>&1
python validate.py > validate.log 2>&1
echo ALL-DONE-CHAIN $? 
