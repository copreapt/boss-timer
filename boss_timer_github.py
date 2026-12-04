"""
Boss Timer - posts boss spawn reminders to Discord via a webhook.

How to run (Windows):  python boss_timer.py
Send one test message: python boss_timer.py --test
Leave the window open; it keeps running and posts automatically.
No extra installs needed (only standard Python 3).
"""

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

# ============================ SETTINGS ============================

WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")  # set as a GitHub secret, never paste it here

BOT_NAME = "Boss Timer"

# Who to ping: "@here", "@everyone", "<@&ROLE_ID>" for a role, or "" for nobody
PING = "<@&1578014950285381682>"

# Each boss: which Romanian-time hours it spawns on ("odd", "even" or "all"),
# the minute of the hour it's anchored to, and each channel's spawn offset
# in seconds from that anchor (negative = before the anchor).
BOSSES = [
    {
        "title": "SPAWN MARE + LABS/FIXED",
        "hours": "odd",            # odd hour Romania = even hour CET
        "anchor_minute": 0,        # e.g. 13:00:00
        "remind_minutes_before": 3,
        "color": 16734296,
        "text": "Boss will spawn soon, prepare your weapons!",
        "image": "https://en-wiki.metin2.gameforge.com/images/4/48/Northwind_Descent_Header.jpg",
        "thumbnail": "https://en-wiki.metin2.gameforge.com/images/a/a5/Northwind_Sh._War_Chief_(Ice-Lightning).png",
        "channels": {              # CH1 xx:59:02 ... CH6 xx:00:10
            "CH1": -58, "CH2": -48, "CH3": -32,
            "CH4": -8,  "CH5": 6,   "CH6": 10,
        },
    },
    {
        "title": "Boss xx:43",
        "hours": "all",            # change to "odd" or "even" if it's every 2h
        "anchor_minute": 43,       # e.g. 14:43:00
        "remind_minutes_before": 3,
        "color": 0x9B59B6,
        "text": "Boss will spawn soon, prepare your weapons!",
        "image": "https://en-wiki.metin2.gameforge.com/images/4/48/Northwind_Descent_Header.jpg",
        "thumbnail": "https://en-wiki.metin2.gameforge.com/images/a/a5/Northwind_Sh._War_Chief_(Ice-Lightning).png",
        "channels": {              # CH1 xx:43:20 ... CH6 xx:43:50
            "CH1": 20, "CH2": 25, "CH3": 35,
            "CH4": 40, "CH5": 45, "CH6": 50,
        },
    },
]

# ==================================================================


def last_sunday(year, month):
    d = datetime(year, month + 1, 1, tzinfo=timezone.utc) - timedelta(days=1) if month < 12 \
        else datetime(year, 12, 31, tzinfo=timezone.utc)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def romania_offset(utc_dt):
    """Romania: UTC+3 in summer (last Sun Mar 01:00 UTC -> last Sun Oct 01:00 UTC), else UTC+2."""
    y = utc_dt.year
    start = last_sunday(y, 3).replace(hour=1)
    end = last_sunday(y, 10).replace(hour=1)
