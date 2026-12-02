#!/usr/bin/env python3
"""Candor demo videos: real screen captures of candoradmit.com + local AI voiceover + captions (2026-12-01).

$0 pipeline, nothing paid:
  - agent-browser (headless, isolated; never Jasper's Chrome) logs into a DEMO account
    (video-demo@candoradmit.com, an example student profile) and screenshots the real site
    at 1080x1920 (360x640 viewport @3x).
  - Kokoro TTS (open-source, runs locally; venv ~/.venvs/kokoro, model in ~/.cache/kokoro).
  - PIL draws captions + a permanent "EXAMPLE STUDENT" tag; ffmpeg assembles a 1080x1920 MP4.
No music (Instinct adds a sound when posting). Output: Drive "Candor Videos/<name>.mp4" + .txt caption.

Rules: every number on screen is real engine output from the live site, captured as-is. The only
page change is hiding the floating "Install Candor" button and dismissing the add-to-home-screen
banner (they cover the caption area). Voiceover numbers must match the captured screens.

  python3 make_demo_video.py --list
  python3 make_demo_video.py nyu-rounds            # capture + build one
  python3 make_demo_video.py all
  DEMO_PW_FILE=... overrides where the demo password is read from.
"""
import json, os, re, subprocess, sys, tempfile, glob, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import instinct_handoff as h  # noqa: E402

AB = shutil.which("agent-browser") or os.path.expanduser("~/.nvm/versions/node/v25.9.0/bin/agent-browser")
FFMPEG = os.path.expanduser("~/.local/bin/ffmpeg")
KOKORO_PY = os.path.expanduser("~/.venvs/kokoro/bin/python")
KOKORO_DIR = os.path.expanduser("~/.cache/kokoro")
VOICE, SPEED = os.environ.get("DEMO_VOICE", "af_heart"), float(os.environ.get("DEMO_SPEED", "1.08"))
SITE = "https://candoradmit.com"
DEMO_EMAIL = "video-demo@candoradmit.com"
PW_FILE = os.environ.get("DEMO_PW_FILE", os.path.expanduser("~/.candor_demo_video_pw"))
TAG = "EXAMPLE STUDENT · 3.9 GPA · 1500 SAT"
W, H = 1080, 1920

# Each scene: what to show (url + text to scroll to) and what's said over it.
# `cap` is the on-screen caption (shorter than the line). Numbers verified against the
# live page on 2026-12-01 for the demo profile; re-check them if the profile or engine changes.
VIDEOS = {
    "nyu-rounds": {
        "caption": "same stats, different round. which one are you applying? #collegeadmissions #nyu #earlydecision #collegetok\n\ncheck your own odds, link in bio",
        "scenes": [
            {"url": "/profile", "at": "Academics",
             "line": "Okay. Example student. Three point nine GPA, fifteen hundred SAT.",
             "cap": "example student: 3.9 GPA, 1500 SAT"},
            {"url": "/chances/nyu", "at": None,
             "line": "Candor puts them at nine to thirteen percent for NYU.",
             "cap": "NYU: 9–13%"},
            {"url": "/chances/nyu", "at": "By application round",
             "line": "But look at the round. Early decision, about nineteen percent. Regular decision, eleven.",
             "cap": "ED ≈ 19%  vs  RD ≈ 11%"},
            {"url": "/chances/nyu", "at": "What would actually move your odds",
             "line": "And fifty more SAT points? Thirteen to seventeen.",
             "cap": "+50 SAT → 13–17%"},
            {"url": "/", "at": None,
             "line": "Run your own. Link's in my bio.",
             "cap": "check yours · candoradmit.com"},
        ],
    },
    "same-stats-3-schools": {
        "caption": "same kid, three schools. which one's the reach? #collegeadmissions #collegetok #umich #northeastern\n\ncheck your own list, link in bio",
        "scenes": [
            {"url": "/profile", "at": "Academics",
             "line": "Same example student. Three nine, fifteen hundred. Three schools.",
             "cap": "example student: 3.9 / 1500"},
            {"url": "/chances/umich", "at": None,
             "line": "Michigan comes back seventeen to twenty two percent. That's a target.",
             "cap": "Michigan: 17–22% · target"},
            {"url": "/chances/nyu", "at": None,
             "line": "NYU, nine to thirteen.",
             "cap": "NYU: 9–13%"},
            {"url": "/chances/northeastern", "at": None,
             "line": "Northeastern, seven to ten. Same kid. That's why one school isn't a list.",
             "cap": "Northeastern: 7–10%"},
            {"url": "/", "at": None,
             "line": "Check your whole list. Link in bio.",
             "cap": "check yours · candoradmit.com"},
        ],
    },
    "what-moves-odds": {
        "caption": "is the SAT retake actually worth it? #sat #collegeadmissions #northeastern #collegetok\n\ncheck what moves YOUR odds, link in bio",
        "scenes": [
            {"url": "/chances/northeastern", "at": None,
             "line": "This example student has a seven to ten percent shot at Northeastern.",
             "cap": "example student · Northeastern: 7–10%"},
            {"url": "/chances/northeastern", "at": "What would actually move your odds",
             "line": "Fifty more SAT points? Nine to thirteen. Barely moves.",
             "cap": "+50 SAT → 9–13%"},
            {"url": "/chances/northeastern", "at": "If you were a recruited athlete",
             "line": "A national-level award, though? Twenty three to twenty nine.",
             "cap": "national award → 23–29%"},
            {"url": "/chances/northeastern", "at": "By application round",
             "line": "And applying early decision instead of regular? About nineteen versus eight and a half.",
             "cap": "ED ≈ 19%  vs  RD ≈ 8.5%"},
            {"url": "/", "at": None,
             "line": "See what actually moves yours. Link in bio.",
             "cap": "check yours · candoradmit.com"},
        ],
    },
}


def ab(*args, check=False):
    r = subprocess.run([AB, *args], capture_output=True, text=True, timeout=120)
    if check and r.returncode:
        raise RuntimeError(f"agent-browser {args[0]} failed: {r.stderr[:300]}")
    return r.stdout.strip()


CLEAN_JS = """(()=>{const p=document.getElementById('pwaInstall');if(p)p.style.display='none';
[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()=='Got it').forEach(b=>b.click());return 1})()"""


def scroll_js(text):
    t = json.dumps(text)
    return f"""(()=>{{const t={t};const el=[...document.querySelectorAll('body *')].reverse().find(e=>e.children.length<6&&(e.innerText||'').trim().startsWith(t));
if(!el)return 'MISSING';el.scrollIntoView({{block:'start'}});window.scrollBy(0,-150);return 'ok'}})()"""


def login():
    pw = open(PW_FILE).read().strip()
    ab("set", "viewport", "360", "640", "3", check=True)
    ab("open", f"{SITE}/login", check=True)
    out = ab("eval", f"""(()=>{{const f=document.querySelector('form input[type=password]').form;
const em=f.querySelector('input[type=email],input[name=email]')||f.querySelectorAll('input:not([type=hidden])')[0];
em.value={json.dumps(DEMO_EMAIL)};f.querySelector('input[type=password]').value={json.dumps(pw)};f.submit();return 'ok'}})()""")
    import time; time.sleep(4)
    if "/login" in ab("get", "url"):
        raise RuntimeError("demo login failed")


def capture(scenes, outdir):
    import time
    paths = []
    for i, sc in enumerate(scenes):
        ab("open", SITE + sc["url"], check=True)
        time.sleep(3.5)
        ab("eval", CLEAN_JS)
        if sc["at"]:
            r = ab("eval", scroll_js(sc["at"]))
            if "MISSING" in r:
                raise RuntimeError(f"scene {i}: text not found on {sc['url']}: {sc['at']}")
        else:
            ab("eval", "window.scrollTo(0,0)")
        time.sleep(1.2)
        p = os.path.join(outdir, f"shot{i}.png")
        ab("screenshot", p, check=True)
        paths.append(p)
    return paths


def tts(lines, outdir):
    code = f"""
import soundfile as sf, json, sys
from kokoro_onnx import Kokoro
k=Kokoro({json.dumps(KOKORO_DIR + '/kokoro-v1.0.onnx')},{json.dumps(KOKORO_DIR + '/voices-v1.0.bin')})
out=[]
for i,l in enumerate(json.loads(sys.argv[1])):
    s,sr=k.create(l,voice={json.dumps(VOICE)},speed={SPEED},lang='en-us')
    p={json.dumps(outdir)}+f'/line{{i}}.wav'; sf.write(p,s,sr); out.append([p,len(s)/sr])
print(json.dumps(out))
"""
    r = subprocess.run([KOKORO_PY, "-c", code, json.dumps(lines)], capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise RuntimeError("kokoro failed: " + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def frame(shot, cap, out):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(shot).convert("RGB").resize((W, H))
    d = ImageDraw.Draw(im, "RGBA")

    def font(sz):
        for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
                  "/System/Library/Fonts/Helvetica.ttc"):
            if os.path.exists(f):
                return ImageFont.truetype(f, sz)
        return ImageFont.load_default()
    # caption, lower third, wrapped
    f2 = font(64)
    words, lines, cur = cap.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=f2) > W - 160 and cur:
            lines.append(cur); cur = w_
        else:
            cur = t
    lines.append(cur)
    lh = 82
    top = 1380 - (len(lines) * lh) // 2
    boxw = max(d.textlength(l, font=f2) for l in lines) + 70
    d.rounded_rectangle([(W - boxw) / 2, top - 30, (W + boxw) / 2, top + len(lines) * lh + 20], 28, fill=(0, 0, 0, 215))
    for i, l in enumerate(lines):
        lw = d.textlength(l, font=f2)
        d.text(((W - lw) / 2, top + i * lh), l, font=f2, fill=(255, 255, 255, 255))
    # permanent "example student" tag, centered just above the caption
    f1 = font(36)
    tw = d.textlength(TAG, font=f1)
    ty = top - 30 - 30 - 66
    d.rounded_rectangle([(W - tw) / 2 - 24, ty, (W + tw) / 2 + 24, ty + 66], 18, fill=(250, 204, 21, 245))
    d.text(((W - tw) / 2, ty + 13), TAG, font=f1, fill=(17, 17, 17, 255))
    im.save(out, quality=95)


def build(name, spec, out_dir, keep=None):
    with tempfile.TemporaryDirectory() as td:
        shots = capture(spec["scenes"], td)
        audio = tts([s["line"] for s in spec["scenes"]], td)
        lst_v, lst_a = [], []
        for i, (sc, shot, (wav, dur)) in enumerate(zip(spec["scenes"], shots, audio)):
            fr = os.path.join(td, f"frame{i}.jpg")
            frame(shot, sc["cap"], fr)
            seg = dur + 0.35                         # small breath between lines
            lst_v.append(f"file '{fr}'\nduration {seg:.3f}\n")
            # pad each line with silence to the segment length so audio stays in sync
            padded = os.path.join(td, f"pad{i}.wav")
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", wav, "-af", f"apad=whole_dur={seg:.3f}",
                            "-ar", "24000", "-ac", "1", padded], check=True)
            lst_a.append(f"file '{padded}'\n")
            if keep:
                shutil.copy(fr, os.path.join(keep, f"{name}_frame{i}.jpg"))
        lst_v.append(f"file '{os.path.join(td, f'frame{len(shots) - 1}.jpg')}'\n")
        open(os.path.join(td, "v.txt"), "w").write("".join(lst_v))
        open(os.path.join(td, "a.txt"), "w").write("".join(lst_a))
        tmp = os.path.join(td, "out.mp4")
        subprocess.run([FFMPEG, "-y", "-loglevel", "error",
                        "-f", "concat", "-safe", "0", "-i", os.path.join(td, "v.txt"),
                        "-f", "concat", "-safe", "0", "-i", os.path.join(td, "a.txt"),
                        "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "20",
                        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", tmp], check=True)
        dst = os.path.join(out_dir, f"{name}.mp4")
        shutil.copy(tmp, dst)
        open(os.path.join(out_dir, f"{name}.txt"), "w").write(spec["caption"] + "\n")
        return dst


def main():
    if "--list" in sys.argv:
        print("\n".join(VIDEOS)); return
    names = list(VIDEOS) if "all" in sys.argv else [a for a in sys.argv[1:] if a in VIDEOS]
    if not names:
        print(__doc__); return
    root = os.path.dirname(h.drive_root())          # My Drive
    out_dir = os.path.join(root, "Candor Videos")
    os.makedirs(out_dir, exist_ok=True)
    keep = os.environ.get("DEMO_KEEP_FRAMES")
    login()
    for n in names:
        p = build(n, VIDEOS[n], out_dir, keep)
        h.log("demo video made", p)
        print("made", p)


if __name__ == "__main__":
    main()
