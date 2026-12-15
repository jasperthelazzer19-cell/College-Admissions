#!/usr/bin/env python3
"""Instinct posting handoff (2026-11-30).

At each posting slot (launchd com.jasper.instinct-handoff): for every account
Instinct is logged into, claim the next carousel from Candor
(/content/handoff/claim), email its slides + caption to Jasper's Gmail (Instinct
reads that inbox), then text Instinct once to go post them.

  python3 instinct_handoff.py            # real run
  python3 instinct_handoff.py --dry      # peek only: nothing claimed, emailed or texted
  python3 instinct_handoff.py --no-text  # claim + email, skip the iMessage

Accounts are Candor's tiktok_accounts labels (what assigned_account holds).
"""
import json, os, smtplib, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime
from email.message import EmailMessage

ACCOUNTS = [a.strip() for a in os.environ.get(
    "INSTINCT_ACCOUNTS", "@candoradmit.com,candoradmit19,@candoradmit").split(",") if a.strip()]
INSTINCT_NUMBER = os.environ.get("INSTINCT_NUMBER", "+16507925427")
BASE = "https://candoradmit.com"
KEY = os.environ.get("CRON_KEY", "candor2026secret")
MODE = os.environ.get("INSTINCT_MODE", "drive")   # drive | imessage | email
# drive mode: keep this many unposted posts waiting per account (4 = one day ahead),
# so posting keeps going even when the Mac is asleep.
AHEAD = int(os.environ.get("INSTINCT_AHEAD", "8"))  # 2026-12-09 raised to 8 (Jasper "Ye" in thread; held posts were clogging the 4 cap)
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instinct_handoff.log")


def log(*a):
    line = f"{datetime.now():%Y-%m-%d %H:%M} " + " ".join(str(x) for x in a)
    print(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def env(path="~/.college_portals.env"):
    out = {}
    for ln in open(os.path.expanduser(path)):
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def handle(label):
    return label if label.startswith("@") else "@" + label


def claim(acct, dry):
    q = urllib.parse.urlencode({"key": KEY, "account": acct, **({"dry": "1"} if dry else {})})
    req = urllib.request.Request(f"{BASE}/content/handoff/claim?{q}", method="GET",
                                 headers={"User-Agent": "candor-handoff"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "candor-handoff"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def email(cfg, c):
    msg = EmailMessage()
    msg["From"] = cfg["GMAIL_USER"]
    msg["To"] = cfg["GMAIL_USER"]
    msg["Subject"] = f"Candor post → {handle(c['account'])} · #{c['id']} {c['school']}"
    msg.set_content(c["caption"])
    for i, url in enumerate(c["slides"], 1):
        name = f"slide_{i}.jpg" if i < len(c["slides"]) else f"slide_{i}_cta.jpg"
        msg.add_attachment(fetch(url), maintype="image", subtype="jpeg", filename=name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(cfg["GMAIL_USER"], cfg["GMAIL_APP_PASSWORD"].replace(" ", ""))
        s.send_message(msg)
    return msg["Subject"]


_SEND_TEXT = ('on run argv\n tell application "Messages"\n'
              '  set s to 1st account whose service type = iMessage\n'
              '  send (item 1 of argv) to participant (item 2 of argv) of s\n'
              ' end tell\nend run')
_SEND_FILE = ('on run argv\n tell application "Messages"\n'
              '  set s to 1st account whose service type = iMessage\n'
              '  send (POSIX file (item 1 of argv)) to participant (item 2 of argv) of s\n'
              ' end tell\nend run')
# Messages is sandboxed: files sent by AppleScript must sit somewhere it can read.
OUTBOX = os.path.expanduser("~/Pictures/candor-handoff")


def text_instinct(body):
    # Every automated text must start "Claude:". The @claude line and the approval rule
    # tell Jasper's own (from-me) texts apart from ours by that prefix, so an unprefixed
    # text that quotes an APPROVE code would read as Jasper approving it.
    if not body.lstrip().startswith("Claude:"):
        body = "Claude: " + body
    if body.startswith("-"):   # osascript reads a leading "-" in argv as an option and dies
        body = "​" + body
    subprocess.run(["osascript", "-e", _SEND_TEXT, body, INSTINCT_NUMBER], check=True, timeout=30)


def imessage_post(c):
    """Whole carousel straight to Instinct: one instruction text, then the slides in order."""
    import time
    os.makedirs(OUTBOX, exist_ok=True)
    n = len(c["slides"])
    text_instinct(f"POST #{c['id']} → {handle(c['account'])}\n"
                  f"{n} slides coming next, in order (1 to {n}, last one is the CTA). "
                  f"Post them as one photo carousel on {handle(c['account'])} with a trending sound. "
                  f"Caption, word for word:\n\n{c['caption']}")
    for i, url in enumerate(c["slides"], 1):
        fp = os.path.join(OUTBOX, f"candor{c['id']}_slide{i}of{n}.jpg")
        with open(fp, "wb") as f:
            f.write(fetch(url))
        subprocess.run(["osascript", "-e", _SEND_FILE, fp, INSTINCT_NUMBER], check=True, timeout=60)
        time.sleep(2)          # keep slide order in the thread
    return f"#{c['id']} -> {handle(c['account'])}"


def drive_root():
    import glob
    roots = [d for d in glob.glob(os.path.expanduser("~/Library/CloudStorage/GoogleDrive-*/My Drive"))
             if "newroads" not in d]          # personal Drive, not the school one
    if not roots:
        raise RuntimeError("personal Google Drive folder not found")
    root = os.path.join(roots[0], "Candor Posts")
    os.makedirs(os.path.join(root, "Posted"), exist_ok=True)
    return root


def drive_stock(dry):
    """Top each account up to AHEAD waiting posts in Drive/Candor Posts."""
    import re
    root = drive_root()
    waiting = [d for d in os.listdir(root) if re.match(r"^\d+ @", d)]
    for acct in ACCOUNTS:
        h = handle(acct)
        have = sum(1 for d in waiting if d.split(" ")[1] == h)
        for _ in range(max(0, AHEAD - have)):
            try:
                c = claim(acct, dry)
            except Exception as e:
                log("claim failed", acct, e); break
            if any(x and x in (c.get('school') or '').lower() for x in os.environ.get("EXCLUDE_SCHOOLS", "").lower().split(",")):
                log("pulled (excluded school)", c['id'], c.get('school')); continue
            name = re.sub(r'[/:\\]', '-', f"{c['id']} {h} {c['school']}")
            if dry:
                log("DRY would stock", name); break
            d = os.path.join(root, name)
            os.makedirs(d, exist_ok=True)
            for i, url in enumerate(c["slides"], 1):
                with open(os.path.join(d, f"slide_{i}.jpg"), "wb") as f:
                    f.write(fetch(url))
            with open(os.path.join(d, "caption.txt"), "w") as f:
                f.write(c["caption"] + "\n")
            log("stocked", name)


def main():
    if MODE == "drive":
        drive_stock("--dry" in sys.argv)
        if "--dry" not in sys.argv and os.environ.get("INSTINCT_SHORTS", "1") == "1":
            try:                       # 2026-12-01: Shorts/Reels videos from freshly posted carousels
                import make_shorts
                make_shorts.main()
            except Exception as e:
                log("shorts failed", e)
        return
    dry = "--dry" in sys.argv
    cfg = env() if MODE == "email" else {}
    sent = []
    for acct in ACCOUNTS:
        try:
            c = claim(acct, dry)
        except Exception as e:
            log("claim failed", acct, e)
            continue
        if dry:
            log("DRY", acct, "->", c["id"], c["school"], len(c["slides"]), "slides |", c["caption"].replace("\n", " ")[:120])
            continue
        try:
            if MODE == "email":
                subj = email(cfg, c)
            else:
                subj = imessage_post(c)
                time.sleep(5)
            sent.append(subj)
            log("sent", MODE, subj)
        except Exception as e:
            log("SEND FAILED (carousel already marked posted)", acct, c.get("id"), e)
    if sent and MODE == "imessage" and "--no-text" not in sys.argv:
        text_instinct(f"That's all {len(sent)} for this batch. Text back which went up or what failed.")
    if sent and MODE == "email" and "--no-text" not in sys.argv:
        n = len(sent)
        body = (f"{n} new Candor post{'s' if n > 1 else ''} just hit my Gmail, subject starts with \"Candor post →\". "
                "For each email: post the attached images as one photo carousel on the TikTok account named "
                "in the subject, in order (slide_1 first, the cta slide last). Caption is the email body, "
                "word for word. Add a trending sound. Don't wait for me, just post them, then text me "
                "which ones went up.")
        try:
            text_instinct(body)
            log("texted Instinct about", n)
        except Exception as e:
            log("TEXT FAILED", e)


if __name__ == "__main__":
    main()


_MARK_READ = '''on run argv
 -- remember the frontmost app by its process id, NOT its name: "tell application <name>"
 -- pops a "Choose Application" dialog when the name isn't a real app (e.g. Chrome's
 -- app-mode window reports itself as "app_mode_loader"). Fixed 2026-12-07.
 tell application "System Events" to set prevPID to unix id of first application process whose frontmost is true
 open location ("imessage://" & (item 1 of argv))
 delay 1.2
 tell application "System Events"
  set visible of process "Messages" to false
  try
   set frontmost of (first application process whose unix id is prevPID) to true
  end try
 end tell
end run'''


def mark_thread_read():
    """Messages has no 'mark read' API: flash the Instinct chat open, then hide Messages and hand focus back."""
    try:
        subprocess.run(["osascript", "-e", _MARK_READ, INSTINCT_NUMBER], timeout=20)
    except Exception:
        pass
