#!/usr/bin/env python3
"""identity_ok must pass acronym-named schools and keep rejecting wrong-school CDSs.
Run: python3 scripts/test_cds_identity.py   (exits 1 on any failure)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.cds_verify_merge import identity_ok

PASS = [("nyu", "New York University"), ("usc", "University of Southern California"),
        ("byu", "Brigham Young University"), ("lsu", "Louisiana State University and Agricultural & Mechanical College"),
        ("smu", "Southern Methodist University"), ("vcu", "Virginia Commonwealth University"),
        ("belmont", "Belmont University"), ("oxy", "Occidental College"),
        ("mit", "Massachusetts Institute of Technology"), ("ucla", "University of California, Los Angeles"),
        ("gatech", "Georgia Institute of Technology"), ("pomona", "Pomona College"),
        ("brown", "Brown University"), ("wesleyan", "Wesleyan University"),
        ("davidson", "Davidson College"), ("harvard", "Harvard University"),
        ("umich", "University of Michigan-Ann Arbor"),
        ("calpoly-pomona", "California State Polytechnic University, Pomona"),
        ("calpoly-slo", "California Polytechnic State University, San Luis Obispo"),
        ("belmont", "BelmontUniversity"), ("hawaii", "University of Hawaiʻi at Mānoa")]
REJECT = [("pomona", "California State Polytechnic University, Pomona"),
          ("brown", "California Institute of Technology"),
          ("wesleyan", "Illinois Wesleyan University"),
          ("gatech", "Georgia Gwinnett College"),
          ("davidson", "University of California, Davis"),
          ("usc", "University of South Carolina"),
          ("ucla", "University of California, Santa Barbara"),
          ("byu", "Brigham Young University-Idaho"),
          ("nyu", "State University of New York at Buffalo")]
bad = 0
for slug, name in PASS:
    ok, why = identity_ok(slug, {"institution": name})
    if not ok: bad += 1; print("FALSE REJECT", slug, "|", name, "|", why)
for slug, name in REJECT:
    ok, why = identity_ok(slug, {"institution": name})
    if ok: bad += 1; print("FALSE PASS  ", slug, "|", name)
print(f"{len(PASS)+len(REJECT)-bad}/{len(PASS)+len(REJECT)} ok")
sys.exit(1 if bad else 0)
