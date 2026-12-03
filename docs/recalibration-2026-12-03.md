# Odds recalibration (2026-12-03). APPROVED by Jasper ("ok fix it all") and shipped in app.py

## Verified test-required list (official admissions pages, 2026-27)
- MIT: https://mitadmissions.org/apply/firstyear/tests-scores/
- Caltech: https://www.admissions.caltech.edu/apply/first-year-applicants/standardized-tests
- Caltech courses (calculus, physics, chemistry): https://www.admissions.caltech.edu/apply/first-year-applicants/academic-requirements-for-first-year-applicants
- Harvard: https://college.harvard.edu/resources/faq/which-standardized-tests-does-harvard-require
- Yale: https://admissions.yale.edu/standardized-testing (requirement restored May 2026; https://news.yale.edu/2026/05/27/undergraduate-admissions-updates-testing-policy)
- Penn: https://admissions.upenn.edu/how-to-apply/first-year-applicants/application-requirements
- Brown: https://admission.brown.edu/first-year/standardized-tests
- Dartmouth: https://admissions.dartmouth.edu/apply/testing-policy
- Cornell: https://admissions.cornell.edu/policies/standardized-testing-policy
- Stanford: https://admission.stanford.edu/apply/first-year/testing.html
- JHU: https://apply.jhu.edu/how-to-apply/application-deadlines-requirements/standardized-testing/
- Georgetown: https://uadmissions.georgetown.edu/applying/first-year/
- Georgia Tech: https://admission.gatech.edu/first-year/standardized-tests
- UT Austin: https://admissions.utexas.edu/apply/freshman/

Integrated result: all 48 cells in the before/after tables below match the patch exactly.
odds_regress re-baselined on purpose for the two change-C entries.

---

# Original proposal

Nothing here is live. `app.py` is untouched. The changes sit in a monkeypatch module,
`scripts/recal_20261203/recal.py`, and `scripts/recal_20261203/measure.py` produces the tables below.

## What went wrong on the Caltech page

Jasper's profile (3.67 GPA trending up, no test score, CA) got **6–9% overall at Caltech,
which admits 3.8%.** The round rows inherit that number: RD is the overall midpoint, and
REA is RD times the school's round multiplier.

The root cause is **not** the round split. It is the exceptional-EC cap blend inside
`estimate_odds`:

```
c_exc = min(base*1.7 + 0.18, 0.70)        # for schools under 7% acceptance
center = c_std + (c_exc - c_std) * exc
```

The `+0.18` is an absolute lift that ignores academics. A strong-EC rating
(`exc` ≈ 0.3 at ec_rating 740) adds about 5 points at Caltech whether or not the student
is inside the school's GPA range or has submitted a test the school requires. I
reproduced it locally: the same profile goes 1–4% → 7–10% as ec_rating moves 600 → 750.

## Proposed changes (exact numbers)

| # | Change | Where | Moves odds? |
|---|---|---|---|
| A | **Academic gate on the EC lift**, for untested applicants only. Panel-verified `is_exceptional` and tested profiles are untouched. `gate = max(0.30, 1 − (gpa_lo − effGPA)/0.25)` when the student's effective GPA is below the school's low end. Then ×0.40 if the school requires a test and none was submitted. `exc_eff = exc × gate`. | `estimate_odds`, via `ec_exceptional_strength` | yes |
| B | **Test-required school with no score:** cap the odds center at the school's own accept rate, and show a flag: "Test required: your application is incomplete without an SAT/ACT." The required set also becomes `_is_test_focused_school`, so the existing −6 no-test fit penalty applies to these schools too. | `estimate_odds`, `_is_test_focused_school` | yes |
| C | **Test-optional school, no score, effective GPA below the school's GPA midpoint:** fit −3 × C7(test_scores). No change if the GPA is at or above the midpoint. This is the "below-25th test-optional reads as average" fix. | `compute_fit` | yes (small) |
| D | **Required-course flag:** Caltech requires calculus, physics and chemistry (verify on caltech.edu). If the profile's courses lack calculus, show "Missing a required course: calculus." | plan page | **no** (display) |
| E | **School-aware round label:** drop "& legacies" where C7 rates legacy `not_considered`: Caltech, MIT, Northeastern, JHU, Georgia Tech, UT Austin, Purdue. Keep "incl. recruited athletes" where athletics exist. | `render_admissions_breakdown` (~app.py:1816) and the rounds block (~13280) | **no** (display) |
| F | **Sanity bound:** no score and effective GPA below the school's low end → odds center ≤ 1.5 × the school's accept rate. | `estimate_odds` | yes (rarely binds after A) |

**Test-required list used:** MIT, Caltech, Harvard, Yale, Penn, Brown, Dartmouth,
Cornell, Stanford, JHU, Georgetown, Georgia Tech, UT Austin. Princeton and Columbia
stay test-optional for 2026-27. Purdue "expects" scores but isn't strict, so it stays
off the list. Yale announced its requirement on May 27, 2026.

These come from third-party roundups, not official pages:
[GradPilot](https://gradpilot.com/news/sat-act-required-top-colleges-2026-2027),
[Crimson](https://www.crimsoneducation.org/us/blog/colleges-that-require-sat-act),
[Oriel](https://orieladmissions.com/colleges-require-sat-act/).
**Check each school on its official admissions page before shipping.**

## Gate results

- **`scripts/odds_regress.py` before:** PASS, all 43 entries identical.
- **After (patch applied):** 2 of 43 entries drift. Both are the `notest` fixture,
  moved by change C:
  - Northeastern 3–6 → 2–5
  - NYU 8–11 → 7–10
- **USAMO/ISEF `spike` fixture:** unchanged. An earlier draft of gate A also halved
  that fixture's odds (Harvard 17–21 → 6–9), which is why A is now scoped to untested,
  non-verified profiles only.
- **Strong tested profile (3.95/1520):** unchanged at every school.
- **Mid tested profile (3.50/1300):** unchanged at every school.

## Before / after (v1 engine, which is prod)

### Jasper: 3.67 trending up, no test, CA, EC rating about 740

| school | accept | before | after |
|---|---|---|---|
| Caltech | 3.8% | 7–10% | **2–5%** |
| MIT | 4.6% | 7–11% | **3–6%** |
| Stanford | 3.8% | 7–10% | **2–5%** |
| Harvard | 4.2% | 7–10% | **3–6%** |
| Columbia (test-optional) | 4.9% | 8–12% | 6–9% |
| Northeastern | 5.6% | 8–12% | 6–10% |
| Tulane | 14.5% | 18–23% | 18–23% |
| UVA | 15.7% | 8–11% | 6–9% |
| Michigan | 16.4% | 13–17% | 10–14% |
| Wisconsin | 40.8% | 24–30% | 24–30% |
| BC | 14.2% | 16–20% | 15–19% |
| ASU | 88.4% | 87–95% | 87–95% |

### Test-optional 3.80, no test, typical ECs

The only movement is at Northeastern (3–6 → 2–5), Wisconsin (28–33 → 25–32) and BC
(8–12 → 8–11). All other schools are unchanged.

### Strong tested 3.95/1520 and mid tested 3.50/1300

No cell moved.

Full tables: `scripts/recal_20261203/measure_out.md`.

## Caveats

- Jasper's exact prod profile could not be pulled because the `railway ssh` host key
  changed. I didn't bypass that. His profile was rebuilt from the screenshot, with an EC
  rating of about 740, which reproduces prod's 6–9% as 7–10%.
- Columbia and Northeastern still sit above their accept rate for him (6–9%, 6–10%).
  That is the spike lift working as designed at test-optional schools. Deciding whether
  that is still too high is a separate call.
- Shipping requires porting A–F into `app.py` behind a flag, running smoke plus the
  regression gate, then deliberately re-baselining the 2 C-drift entries.
