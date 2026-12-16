#!/bin/sh
# ONE AUTO-IND benchmark campaign, 8 runs sequential (A then B), authorised once. Stops on any failure (set -e).
set -e
cd "$(dirname "$0")/../../../../../apps/backend"
export PYTHONIOENCODING=utf-8
P=.venv/Scripts/python.exe
AI=../../docs/evidence/rag/validation-independante/auto-ind
VI=../../docs/evidence/rag/validation-independante
$P $VI/freeze_v2.py --check
$P $AI/freeze_auto_ind.py --check
(cd $AI && sha256sum -c A-FROZEN.sha256 && sha256sum -c ANALYSE-SHA256.txt)
echo PREFLIGHT-OK
chk() { $P -c "
import json,sys
m=json.load(open('$AI/results/$1.json',encoding='utf-8'));r=m['rows']
assert len(r)==220 and not m['meta'].get('stopped_low_ram') and all(x['status'] for x in r),'INVALID $1'
print('RUN-OK $1',m['meta']['p50'],m['meta'].get('gpu_peak_mib'))"; }
for D in A B; do
  $P $AI/auto_ind_bench.py run B0  --draw $D --tag r1 --out $AI/results; chk B0-$D-r1
  $P $AI/auto_ind_bench.py run B0  --draw $D --tag r2 --out $AI/results; chk B0-$D-r2
  $P $AI/auto_ind_bench.py run HSA --draw $D --resolver v2 --statuses confirme,probable --tag prob --out $AI/results; chk HSA-$D-prob
  $P $AI/auto_ind_bench.py run HSA --draw $D --resolver v2 --statuses confirme --tag strict --out $AI/results; chk HSA-$D-strict
done
$P $AI/auto_ind_analysis.py --results $AI/results
$P $VI/freeze_v2.py --check
$P $AI/freeze_auto_ind.py --check
echo CAMPAIGN-DONE
