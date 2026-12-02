#!/bin/zsh
# Monthly CDS refresh PROPOSAL (launchd com.candor.cdsrefresh, 1st of Dec/Jan/Feb 10am).
# Finds + reads + verifies every school's newest CDS, tiers the changes, saves them to
# scripts/cds_runs/<date>/, and texts Jasper the counts. Applies NOTHING: every data
# change moves Candor's odds, so applying needs Jasper's own APPROVE code.
# Cost: ~$14/run on the ANTHROPIC_KEY (Max plan's monthly API credit), haiku finder.
set -u
cd ~/college-tool
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"
set -a; source ~/.candor_autopilot.env; set +a
D=$(date +%Y-%m-%d)
OUT=scripts/cds_runs/$D
mkdir -p "$OUT" /tmp/cds
LOG="$OUT/run.log"
{
  echo "== $(date) monthly CDS refresh"
  rm -f /tmp/cds/out*.json /tmp/cds/proposal.json
  /usr/bin/python3 scripts/cds_find_api.py --all --workers 8
  /usr/bin/python3 scripts/cds_find_api.py --retry-none
  /usr/bin/python3 scripts/cds_verify_merge.py
  cp /tmp/cds/report.txt "$OUT/report.txt" 2>/dev/null
  cp /tmp/cds/out_api.json "$OUT/out_api.json" 2>/dev/null
  /usr/bin/python3 scripts/cds_tiers.py "$OUT"
  /usr/bin/python3 scripts/cds_apply.py --dry > "$OUT/apply_dry.txt" 2>&1
} >> "$LOG" 2>&1

CODE="APPROVE-CDS$(date +%m)"
/usr/bin/python3 - "$OUT" "$CODE" <<'EOF' >> "$LOG" 2>&1
import json, sys, os
sys.path.insert(0, os.path.expanduser("~/college-tool/auto_content"))
import instinct_handoff as h
out, code = sys.argv[1], sys.argv[2]
try:
    t = json.load(open(os.path.join(out, "tiers.json")))["tiers"]
    cost = [l for l in open(os.path.join(out, "run.log")) if "done:" in l and "~$" in l]
    msg = (f"Claude: Monthly Candor school-data check is done. {len(t['CLEAN'])} clean changes, "
           f"{len(t['CHECK'])} that need a look, {len(t['OLD'])} from older editions "
           f"({len(t['UNCHANGED'])} schools unchanged). Nothing is live. Full list: ~/college-tool/{out}/summary.md. "
           f"Jasper, text {code} to apply just the clean ones."
           + (f" Finder cost {cost[-1].split('~')[-1].strip()}." if cost else ""))
except Exception as e:
    msg = f"Claude: Monthly Candor school-data check failed ({type(e).__name__}). Log: ~/college-tool/{out}/run.log"
h.text_instinct(msg)
print("texted:", msg)
EOF
