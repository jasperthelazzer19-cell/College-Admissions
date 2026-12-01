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
import json, os, smtplib, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime
from email.message import EmailMessage

ACCOUNTS = [a.strip() for a in os.environ.get(
    "INSTINCT_ACCOUNTS", "@candoradmit.com,candoradmit19,@candoradmit").split(",") if a.strip()]
INSTINCT_NUMBER = os.environ.get("INSTINCT_NUMBER", "+16507925427")
BASE = "https://candoradmit.com"
KEY = os.environ.get("CRON_KEY", "candor2026secret")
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


def text_instinct(body):
    script = ('on run argv\n tell application "Messages"\n'
              '  set s to 1st account whose service type = iMessage\n'
              '  send (item 1 of argv) to participant (item 2 of argv) of s\n'
              ' end tell\nend run')
    subprocess.run(["osascript", "-e", script, body, INSTINCT_NUMBER], check=True, timeout=30)


def main():
    dry = "--dry" in sys.argv
    cfg = env()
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
            subj = email(cfg, c)
            sent.append(subj)
            log("emailed", subj)
        except Exception as e:
            log("EMAIL FAILED (carousel already marked posted)", acct, c.get("id"), e)
    if sent and "--no-text" not in sys.argv:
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
