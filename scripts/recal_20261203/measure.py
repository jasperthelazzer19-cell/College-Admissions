import os, sys, io, contextlib, json
os.environ.pop("ANTHROPIC_KEY", None); os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ["ODDS_ENGINE"] = "v1"
sys.path.insert(0, "."); sys.path.insert(0, "scripts/recal_20261203")
with contextlib.redirect_stdout(io.StringIO()):
    import app
import recal
SCH = ["caltech","mit","stanford","harvard","columbia","northeastern","tulane","uva","umich","wisc","bc","asu"]
def P(**k):
    b = dict(uw_gpa=None, weighted_gpa=None, sat=None, act=None, major="Economics", state="Texas",
             school_type="private", ecs="", leadership="", awards="", legacy_schools="", legacy=0,
             athlete=0, first_gen=0, is_exceptional=0, grade_json=None)
    b.update(k); return b
PROFS = {
 "Jasper (3.67 up-trend, no test, CA, EC~740)": P(uw_gpa=3.67, gpa_freshman=3.24, gpa_sophomore=3.8, gpa_junior=3.96,
        state="California", major="Computer Science", ec_rating=740.0),
 "Test-optional 3.80, no test": P(uw_gpa=3.80, ec_rating=450.0),
 "Strong tested 3.95/1520": P(uw_gpa=3.95, sat=1520, ec_rating=550.0),
 "Mid tested 3.50/1300": P(uw_gpa=3.50, sat=1300, ec_rating=300.0),
}
def run():
    out = {}
    for pn, p in PROFS.items():
        for s in SCH:
            sc = app.merged_school(app.COLLEGES_BY_SLUG[s])
            f, _ = app.compute_fit(dict(p), sc)
            out[(pn, s)] = (f, app.odds_for(sc, f, dict(p)))
    return out
before = run(); recal.apply(app); after = run()
acc = {s: round(app.merged_school(app.COLLEGES_BY_SLUG[s])["accept"] * 100, 1) for s in SCH}
for pn in PROFS:
    print(f"\n### {pn}\n| school | accept | before | after |\n|---|---|---|---|")
    for s in SCH:
        b, a = before[(pn, s)], after[(pn, s)]
        fl = " ←" if b[1] != a[1] else ""
        print(f"| {s} | {acc[s]}% | {b[1][0]}–{b[1][1]}% | {a[1][0]}–{a[1][1]}%{fl} |")
