#!/usr/bin/env python3
"""AI-presenter test video for Candor (2026-12-01). $0, fully local.

  synthetic face (FLUX.1-schnell, Apache-2.0, generated locally with mflux)
  + Kokoro TTS voice (local, Apache-2.0)
  + MuseTalk v1.5 lip-sync (barnent1/musetalk-mac, Apple MPS)
  -> 1080x1920 MP4 with burned captions and an on-screen "AI presenter" tag.

Facts on screen and in the script are pulled from Candor's own data/engine at render
time (school admit rate + an odds band for a clearly labelled EXAMPLE student). No
personal story, no "I got in". Nothing posts; output lands in Drive "Candor Videos".

Setup lives in ~/ai-presenter (musetalk-mac/, ttsenv/, fluxenv/, kokoro model files).

  python3 make_ai_presenter.py --face ~/ai-presenter/face.png --slug nyu --out "<Drive>/Candor Videos/ai-presenter-test.mp4"
"""
import argparse, json, os, sqlite3, subprocess, sys, tempfile, textwrap

ROOT = os.path.expanduser("~/ai-presenter")
FFMPEG = os.path.expanduser("~/.local/bin/ffmpeg")
FFPROBE = os.path.expanduser("~/.local/bin/ffprobe")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def facts(slug):
    """Real numbers from Candor: admit rate, SAT middle 50%, and the engine's odds band
    for the demo content profile (user 181) — labelled on screen as an example."""
    sys.path.insert(0, REPO)
    import app  # noqa
    m = app.merged_school(app.COLLEGES_BY_SLUG[slug])
    c = sqlite3.connect(os.path.join(REPO, "college.db")); c.row_factory = sqlite3.Row
    prof = dict(c.execute("select * from profiles where user_id=181").fetchone())
    fit, _ = app.compute_fit(prof, m)
    lo, hi = app.estimate_odds(m, fit, prof)
    short = app._school_brand(slug, m["name"])[0].title() if slug != "nyu" else "NYU"
    return dict(name=short, accept=round(m["accept"] * 100, 1), sat25=m.get("sat_25"),
                sat75=m.get("sat_75"), gpa=prof["uw_gpa"], sat=prof["sat"], lo=lo, hi=hi)


def _say_sat(n):
    """1480 -> '14 80' so the voice says 'fourteen eighty', like a person would."""
    return f"{int(n) // 100} {int(n) % 100:02d}" if n else ""


def script(f, spoken=False):
    # Short sentences, plain words. One sentence = one caption card.
    s = _say_sat if spoken else (lambda n: str(n))
    return [
        f"{f['name']} takes about {round(f['accept'])} percent of applicants.",
        f"Half the kids who get in scored between {s(f['sat25'])} and {s(f['sat75'])} on the SAT.",
        f"So say you've got a {f['gpa']} and a {s(f['sat'])}.",
        "Solid activities. Nothing that jumps off the page.",
        f"Candor puts that at {f['lo']} to {f['hi']} percent.",
        "Not bad. Not safe either.",
        "Check your own odds. Link in bio.",
    ]


def tts(lines, wav_out):
    """Kokoro per sentence so we know exactly when each caption starts."""
    code = textwrap.dedent(f"""
        import json, sys, numpy as np, soundfile as sf
        from kokoro_onnx import Kokoro
        k = Kokoro({os.path.join(ROOT, 'kokoro-v1.0.onnx')!r}, {os.path.join(ROOT, 'voices-v1.0.bin')!r})
        lines = json.loads(sys.argv[1]); out = []; t = 0.0; parts = []
        for ln in lines:
            a, sr = k.create(ln, voice="af_heart", speed=1.08, lang="en-us")
            gap = np.zeros(int(sr * 0.18), dtype=a.dtype)
            parts += [a, gap]; d = len(a) / sr
            out.append([t, t + d, ln]); t += d + 0.18
        sf.write({wav_out!r}, np.concatenate(parts), sr)
        print(json.dumps(out))
    """)
    r = subprocess.run([os.path.join(ROOT, "ttsenv/bin/python"), "-c", code, json.dumps(lines)],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout.strip().splitlines()[-1])


def dur(path):
    return float(subprocess.check_output([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", path]).strip())


def lipsync(face_png, wav, td):
    """Still face -> idle clip -> MuseTalk lip-sync. Returns the result mp4."""
    idle = os.path.join(td, "idle.mp4")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", face_png, "-t", str(dur(wav) + 0.5),
                    "-vf", "scale=768:768,fps=25,format=yuv420p", "-c:v", "libx264", idle], check=True)
    mt = os.path.join(ROOT, "musetalk-mac")
    cfg = os.path.join(mt, "upstream/configs/inference/presenter.yaml")
    open(cfg, "w").write(f'task_0:\n  video_path: "{idle}"\n  audio_path: "{wav}"\n')
    subprocess.run(["./run_inference.sh", "configs/inference/presenter.yaml"], cwd=mt, check=True)
    res = os.path.join(mt, "upstream/results/v15")
    mp4s = sorted((os.path.join(res, f) for f in os.listdir(res) if f.endswith(".mp4") and "idle" in f),
                  key=os.path.getmtime)
    return mp4s[-1]


def ass(cues, path):
    head = ("[Script Info]\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, "
            "Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: C,Arial,66,&H00FFFFFF,&H00000000,&H80000000,1,1,6,0,2,70,70,560\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n")
    def ts(s):
        h, s = divmod(s, 3600); m, s = divmod(s, 60); return f"{int(h)}:{int(m):02d}:{s:05.2f}"
    with open(path, "w") as f:
        f.write(head)
        for a, b, t in cues:
            f.write(f"Dialogue: 0,{ts(a)},{ts(b + 0.15)},C,{t}\n")


def compose(talk_mp4, wav, cues, f, out):
    from PIL import Image, ImageDraw, ImageFont
    td = tempfile.mkdtemp(prefix="aip_")
    bg = Image.new("RGB", (1080, 1920), (14, 20, 33))
    d = ImageDraw.Draw(bg)
    F = lambda s: ImageFont.truetype(FONT, s)
    d.text((540, 90), "CANDOR", font=F(44), fill=(94, 234, 212), anchor="mm")
    card_y = 1420
    d.rounded_rectangle((60, card_y, 1020, card_y + 300), 28, fill=(25, 35, 56))
    d.text((540, card_y + 60), f"{f['name']}: {f['accept']}% admit rate", font=F(46), fill="white", anchor="mm")
    d.text((540, card_y + 140), f"Example student: {f['gpa']} GPA, {f['sat']} SAT", font=F(38),
           fill=(180, 190, 205), anchor="mm")
    d.text((540, card_y + 220), f"Candor odds: {f['lo']}–{f['hi']}%", font=F(54), fill=(96, 165, 250), anchor="mm")
    d.text((540, 1810), "candoradmit.com", font=F(48), fill=(94, 234, 212), anchor="mm")
    d.text((540, 1870), "AI presenter · numbers from Candor", font=F(26), fill=(120, 130, 150), anchor="mm")
    bgp = os.path.join(td, "bg.png"); bg.save(bgp)
    sub = os.path.join(td, "c.ass"); ass(cues, sub)
    fc = ("[1:v]scale=1000:1000,format=yuv420p[f];"
          "[0:v][f]overlay=40:170:shortest=1[v];"
          f"[v]ass={sub}[o]")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-i", bgp, "-i", talk_mp4, "-i", wav,
                    "-filter_complex", fc, "-map", "[o]", "-map", "2:a", "-c:v", "libx264", "-crf", "20",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", out], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--face", required=True)
    ap.add_argument("--slug", default="nyu")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    f = facts(a.slug)
    lines = script(f)
    td = tempfile.mkdtemp(prefix="aip_")
    wav = os.path.join(td, "voice.wav")
    timed = tts(script(f, spoken=True), wav)               # voice reads "fourteen eighty"
    cues = [[a, b, shown] for (a, b, _), shown in zip(timed, lines)]   # captions show "1480"
    talk = lipsync(a.face, wav, td)
    compose(talk, wav, cues, f, a.out)
    caption = (f"{f['name']} takes about {round(f['accept'])}%. Where would you land? "
               f"#collegeadmissions #classof2027 #{f['name'].lower().replace(' ', '')} #collegetok\nlink in bio")
    open(os.path.splitext(a.out)[0] + ".txt", "w").write(caption + "\n")
    print(json.dumps({"out": a.out, "facts": f, "secs": round(dur(a.out), 1)}))


if __name__ == "__main__":
    main()
