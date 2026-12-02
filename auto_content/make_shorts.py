#!/usr/bin/env python3
"""Turn posted TikTok carousels into 9:16 slideshow MP4s for YouTube Shorts / IG Reels (2026-12-01).

Reads Drive "Candor Posts/Posted/<id> <acct> <School>/" (slide_N.jpg + caption.txt), newest first,
and writes Drive "Candor Shorts/<id> <School>.mp4" + "<id> <School>.txt" (caption, hashtags kept).
Silent video: Instinct's IG/YT agent adds a trending sound. Free (local ffmpeg).

  python3 make_shorts.py            # up to SHORTS_PER_RUN new videos
  python3 make_shorts.py --n 10
"""
import os, re, subprocess, sys, tempfile, glob

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import instinct_handoff as h  # noqa: E402

FFMPEG = os.path.expanduser("~/.local/bin/ffmpeg")
SECS = float(os.environ.get("SHORTS_SECS_PER_SLIDE", "2.5"))
N = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv and __name__ == "__main__" else int(os.environ.get("SHORTS_PER_RUN", "4"))


def render(folder, out_mp4):
    slides = sorted(glob.glob(os.path.join(folder, "slide_*.jpg")),
                    key=lambda p: int(re.search(r"slide_(\d+)", p).group(1)))
    if not slides:
        return False
    with tempfile.TemporaryDirectory() as td:
        lst = os.path.join(td, "list.txt")
        with open(lst, "w") as f:
            for s in slides:
                f.write(f"file '{s}'\nduration {SECS}\n")
            f.write(f"file '{slides[-1]}'\n")          # concat demuxer needs the last frame repeated
        # 1080x1620 slides centered on a 1080x1920 white canvas
        vf = ("scale=1080:1920:force_original_aspect_ratio=decrease,"
              "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=white,format=yuv420p,fps=30")
        tmp = os.path.join(td, "o.mp4")
        r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                            "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                            "-movflags", "+faststart", tmp], capture_output=True, text=True)
        if r.returncode:
            h.log("shorts ffmpeg failed", folder, r.stderr[:200]); return False
        with open(tmp, "rb") as a, open(out_mp4, "wb") as b:
            b.write(a.read())
    return True


def main():
    root = h.drive_root()
    posted = os.path.join(root, "Posted")
    out = os.path.join(os.path.dirname(root), "Candor Shorts")
    os.makedirs(out, exist_ok=True)
    done = {f.split(" ")[0] for f in os.listdir(out) if f.endswith(".mp4")}
    folders = sorted((d for d in os.listdir(posted) if re.match(r"^\d+ ", d)),
                     key=lambda d: os.path.getmtime(os.path.join(posted, d)), reverse=True)
    made = 0
    for d in folders:
        if made >= N:
            break
        cid = d.split(" ")[0]
        if cid in done:
            continue
        school = " ".join(d.split(" ")[2:]) or cid
        base = re.sub(r'[/:\\]', '-', f"{cid} {school}")
        src = os.path.join(posted, d)
        if render(src, os.path.join(out, base + ".mp4")):
            try:
                cap = open(os.path.join(src, "caption.txt")).read()
            except Exception:
                cap = ""
            open(os.path.join(out, base + ".txt"), "w").write(cap)
            h.log("short made", base)
            made += 1
    print(f"shorts: made {made}")


if __name__ == "__main__":
    main()
