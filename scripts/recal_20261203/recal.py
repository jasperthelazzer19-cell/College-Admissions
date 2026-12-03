"""PROPOSED recalibration 2026-12-03 — NOT LIVE. Monkeypatches app at import
time when applied; prod and app.py are untouched. apply(app) turns it on.

A  academic gate on the exceptional-EC lift (the main Caltech inflation)
B  test-REQUIRED school + no score: cap center at the school's accept rate (+UI flag)
C  test-OPTIONAL school + no score + GPA below the school midpoint: test -3 (x C7)
F  sanity: GPA below the school's low end AND no score -> center <= 1.5 x accept
(D calculus flag and E school-aware legacy label are display-only; see doc.)
"""
import contextvars

# Test REQUIRED for 2026-27 (verify on official pages before shipping; see doc).
TEST_REQUIRED = {"mit", "caltech", "harvard", "yale", "upenn", "brown", "dartmouth",
                 "cornell", "stanford", "jhu", "georgetown", "gatech", "ut-austin"}

GATE_GPA_SPAN = 0.25     # GPA points below the school's low end where the gate bottoms out
GATE_GPA_FLOOR = 0.30
GATE_NO_TEST_REQ = 0.40  # extra factor when a test-required school gets no score
NOTEST_OPT_PEN = -3.0
SANITY_MULT = 1.5

_cur = contextvars.ContextVar("recal_school", default=None)


def academic_gate(app, profile, school):
    # Scope: only UNTESTED applicants, and never a panel-verified exceptional one
    # (the USAMO/ISEF fixture must keep its lift — spike boost is intentional).
    if profile.get("sat") or profile.get("act") or profile.get("is_exceptional"):
        return 1.0
    g = 1.0
    gpa = app.effective_gpa(profile, school)
    lo = school.get("gpa_lo")
    if gpa is not None and lo and gpa < lo and (school.get("gpa_hi") or 0) <= 4.0:
        g = max(GATE_GPA_FLOOR, 1.0 - (lo - gpa) / GATE_GPA_SPAN)
    has_test = bool(profile.get("sat") or profile.get("act"))
    if not has_test and school.get("slug") in TEST_REQUIRED:
        g *= GATE_NO_TEST_REQ
    return g


def apply(app):
    orig_exc = app.ec_exceptional_strength
    orig_est = app.estimate_odds
    orig_fit = app.compute_fit
    orig_focus = app._is_test_focused_school

    def exc(profile, *a, **k):
        v = orig_exc(profile, *a, **k)
        s = _cur.get()
        return v * academic_gate(app, profile, s) if s is not None else v

    def est(school, fit, profile):
        tok = _cur.set(school)
        try:
            lo, hi = orig_est(school, fit, profile)
        finally:
            _cur.reset(tok)
        a = school.get("accept") or 0
        has_test = bool(profile.get("sat") or profile.get("act"))
        cap = None
        if not has_test and school.get("slug") in TEST_REQUIRED:
            cap = a                                    # B
        gpa = app.effective_gpa(profile, school)
        if not has_test and gpa is not None and school.get("gpa_lo") and gpa < school["gpa_lo"] \
                and (school.get("gpa_hi") or 0) <= 4.0:
            cap = min(cap or 9, a * SANITY_MULT)        # F
        if cap is not None:
            c = (lo + hi) / 200
            if c > cap:
                w = (hi - lo) / 100
                lo = max(1, int(round((cap - w / 2) * 100))); hi = max(lo + 2, int(round((cap + w / 2) * 100)))
        return lo, hi

    def focus(school):
        return orig_focus(school) or school.get("slug") in TEST_REQUIRED

    def fit(profile, school):
        f, comp = orig_fit(profile, school)
        has_test = bool(profile.get("sat") or profile.get("act"))
        if (not has_test and school.get("slug") not in app.TEST_BLIND_SCHOOLS
                and not focus(school)):
            gpa = app.effective_gpa(profile, school)
            mid = (school["gpa_lo"] + school["gpa_hi"]) / 2
            if gpa is not None and gpa < mid:
                d = NOTEST_OPT_PEN * app.c7_factor_scale(school, "test_scores", "acad")   # C
                f = max(0, min(100, round(f + d, 1))); comp = dict(comp); comp["test"] = round(comp.get("test", 0) + d, 1)
        return f, comp

    app.ec_exceptional_strength = exc
    app.estimate_odds = est
    app.compute_fit = fit
    app._is_test_focused_school = focus
