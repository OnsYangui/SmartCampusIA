#!/bin/sh
# Generates draw A then draw B (B checks A for duplicates/same facts). Local qwen3.5:4b only; no benchmark.
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
python generate.py A > log-A.txt 2>&1
python generate.py B > log-B.txt 2>&1
echo ALL-DONE-GEN
