#!/usr/bin/env python3
"""Split a CDS proposal into tiers for Jasper's sign-off. Changes nothing live.

  CLEAN  2025-26 edition, moves that look like a normal year-over-year change
  CHECK  big swings or anything odd — eyeball the source doc before applying
  OLD    not the 2025-26 edition: applying could overwrite fresher data

Reads /tmp/cds/proposal.json (from cds_verify_merge.py). Writes, into OUTDIR:
  proposal.json        full proposal (copy)
  proposal_clean.json  CLEAN tier only, in the same shape cds_apply.py reads
  tiers.json           {tier: [slug, ...]} + per-slug change lists
  summary.md           human-readable list: school: field old -> new (source year)

Usage: python3 scripts/cds_tiers.py OUTDIR
To apply the CLEAN tier after Jasper's yes:
  cp OUTDIR/proposal_clean.json /tmp/cds/proposal.json && python3 scripts/cds_apply.py --dry
  (then without --dry, run smoke, commit, push)
"""
import json, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import candor_data as cd

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
PROP = json.load(open("/tmp/cds/proposal.json"))
CUR = {c["slug"]: c for c in cd.COLLEGES}
FIELDS = ("accept", "sat_25", "sat_75", "act_25", "act_75")


def current(slug, k):
    v = (cd.CDS_VERIFIED.get(slug) or {}).get(k)
    return v if v is not None else CUR.get(slug, {}).get(k)


def changes(slug, p):
    out = []
    for k in FIELDS:
        new, old = p.get(k), current(slug, k)
        tol = 0.001 if k == "accept" else 1e-9           # 11.23% vs 11.2% is rounding, not news
        if new is None or (old is not None and abs(float(new) - float(old)) < tol):
            continue
        out.append((k, old, new))
    c7_new, c7_old = p.get("c7") or {}, (getattr(cd, "C7_FACTORS", {}) or {}).get(slug) or {}
    c7_diff = [(f, c7_old.get(f), v) for f, v in c7_new.items() if c7_old.get(f) != v]
    return out, c7_diff, bool(c7_old)


def check_reasons(slug, ch, c7d, had_c7=True):
    why = []
    for k, old, new in ch:
        if old is None:
            continue
        if k == "accept":
            pp = (new - old) * 100
            rel = abs(new - old) / max(old, 1e-6)
            if abs(pp) > 5 or rel > 0.35:
                why.append(f"admit rate {old:.1%} -> {new:.1%} ({pp:+.1f}pp)")
        elif k.startswith("sat") and abs(new - old) > 60:
            why.append(f"{k} {old} -> {new}")
        elif k.startswith("act") and abs(new - old) > 3:
            why.append(f"{k} {old} -> {new}")
    if had_c7 and len(c7d) >= 6:     # a first-ever C7 grid is an addition, not a swing
        why.append(f"{len(c7d)}/18 C7 factors change (column-swap misread risk)")
    if any(f in ("gpa", "rigor_of_record", "test_scores") and v == "not_considered" for f, _, v in c7d):
        why.append("C7 sets a core academic factor to not_considered (zeroes it in the engine)")
    return why


tiers = {"CLEAN": [], "CHECK": [], "OLD": [], "UNCHANGED": []}
detail = {}
for slug, p in sorted(PROP.items()):
    ch, c7d, had_c7 = changes(slug, p)
    if not ch and not c7d:
        tiers["UNCHANGED"].append(slug); continue
    yr = str(p.get("cds_year") or "?")
    why = check_reasons(slug, ch, c7d, had_c7)
    start = yr.split("-")[0]
    if start.isdigit() and int(start) > 2025:
        why.append(f"edition labelled {yr}, which isn't out yet (mislabelled read)")
        tier = "CHECK"
    else:
        tier = "OLD" if start != "2025" else ("CHECK" if why else "CLEAN")
    tiers[tier].append(slug)
    detail[slug] = {"tier": tier, "year": yr, "source_url": p.get("source_url"), "why": why,
                    "changes": [[k, o, n] for k, o, n in ch], "c7_changes": len(c7d)}

shutil.copy("/tmp/cds/proposal.json", os.path.join(OUT, "proposal.json"))
json.dump({s: PROP[s] for s in tiers["CLEAN"]}, open(os.path.join(OUT, "proposal_clean.json"), "w"),
          indent=1, sort_keys=True)
json.dump({"tiers": tiers, "detail": detail}, open(os.path.join(OUT, "tiers.json"), "w"), indent=1)


def fmt(v, k):
    if v is None:
        return "none"
    return f"{v:.1%}" if k == "accept" else str(v)


lines = [f"# CDS refresh proposal ({os.path.basename(OUT.rstrip('/'))})", "",
         "Nothing here is live. Every change moves Candor's odds, so each tier needs Jasper's yes.", "",
         f"- CLEAN: {len(tiers['CLEAN'])}  (2025-26 edition, normal-looking moves)",
         f"- CHECK: {len(tiers['CHECK'])}  (big swings or suspicious; verify against the source)",
         f"- OLD: {len(tiers['OLD'])}  (older edition, could overwrite fresher data)",
         f"- unchanged: {len(tiers['UNCHANGED'])}", ""]
for t in ("CLEAN", "CHECK", "OLD"):
    lines += [f"## {t}", ""]
    for s in tiers[t]:
        d = detail[s]
        ch = "; ".join(f"{k} {fmt(o, k)} -> {fmt(n, k)}" for k, o, n in d["changes"]) or "no score changes"
        c7 = f"; C7 {d['c7_changes']} factor(s)" if d["c7_changes"] else ""
        why = f"  **why check:** {', '.join(d['why'])}" if d["why"] else ""
        lines.append(f"- **{s}** ({d['year']}): {ch}{c7}{why}  [source]({d['source_url']})")
    lines.append("")
open(os.path.join(OUT, "summary.md"), "w").write("\n".join(lines))
print(json.dumps({t: len(v) for t, v in tiers.items()}))
