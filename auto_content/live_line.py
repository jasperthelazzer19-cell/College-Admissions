#!/usr/bin/env python3
"""Stream @claude texts from the Instinct thread into a live Claude Code session (Monitor).
Touches .live_session every loop so instinct_watch.py (headless fallback) stands down."""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import instinct_watch as w
import instinct_handoff as h
st = json.load(open(w.STATE))
last = st.get("last_rowid", 0)
while True:
    open(w.LIVE, "a").close(); os.utime(w.LIVE)
    try:
        for rowid, me, text in w.thread(last):
            last = rowid
            if re.search(r"@claude\b", text or "", re.I) and not re.match(r"^(Liked|Loved|Laughed at|Emphasized|Questioned|Disliked|Reacted .{1,4} to|Removed .{1,40} from)\b", text or "") and not (me and text.lstrip().startswith("Claude:")):
                h.mark_thread_read()   # Jasper doesn't want the unread bubble for @claude traffic
                print(f"[{rowid}] {'JASPER' if me else 'INSTINCT'}: {text}".replace("\n", " ⏎ "), flush=True)
        st = json.load(open(w.STATE)); st["last_rowid"] = max(st.get("last_rowid", 0), last)
        json.dump(st, open(w.STATE, "w"))
    except Exception as e:
        print("live_line error:", e, flush=True); time.sleep(20)
    time.sleep(3)
