#!/usr/bin/env python3
"""Fetch GoatCounter stats for the quiz and write stats.json.

Runs inside GitHub Actions. The GoatCounter API token comes from the
GOATCOUNTER_TOKEN secret and never appears in the page or the repo.
"""
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

BASE = os.environ.get("GOATCOUNTER_BASE", "https://kazem-quiz.goatcounter.com").rstrip("/")
TOKEN = (os.environ.get("GOATCOUNTER_TOKEN") or "").strip()
OUT = os.environ.get("STATS_OUT", "stats.json")
TZ_NAME = os.environ.get("GOATCOUNTER_TZ", "Africa/Cairo")
SINCE = os.environ.get("GOATCOUNTER_SINCE", "2026-01-01T00:00:00Z")

TZ = ZoneInfo(TZ_NAME)
UTC = datetime.timezone.utc


def stamp(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def api(path, **params):
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    url = BASE + path + ("?" + query if query else "")
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    if not TOKEN:
        print("GOATCOUNTER_TOKEN is missing", file=sys.stderr)
        return 1

    now = datetime.datetime.now(UTC).replace(microsecond=0)
    end = stamp(now)
    today_local = now.astimezone(TZ).date()
    week_start_local = datetime.datetime.combine(
        today_local - datetime.timedelta(days=6), datetime.time(0, 0), tzinfo=TZ
    )

    notes = []

    # --- per-day numbers for the last 7 days (GoatCounter groups by the
    #     account's timezone, which is Africa/Cairo) ----------------------
    days = []
    today = 0
    last7 = 0
    try:
        week = api("/api/v0/stats/total", start=stamp(week_start_local), end=end)
        by_day = {}
        for row in week.get("stats") or []:
            day = row.get("day")
            if day:
                by_day[day] = int(row.get("daily") or 0)
        for i in range(6, -1, -1):
            d = (today_local - datetime.timedelta(days=i)).isoformat()
            days.append({"date": d, "count": by_day.get(d, 0)})
        last7 = sum(d["count"] for d in days)
        today = days[-1]["count"]
    except Exception as exc:  # noqa: BLE001
        print("stats/total failed: %s" % exc, file=sys.stderr)
        notes.append("أرقام الأيام مش متاحة دلوقتي.")
        days = []

    # --- all-time total ----------------------------------------------------
    total = None
    try:
        alltime = api("/api/v0/stats/total", start=SINCE, end=end)
        total = int(alltime.get("total") or 0)
    except Exception as exc:  # noqa: BLE001
        print("all-time total failed: %s" % exc, file=sys.stderr)
        notes.append("إجمالي الزيارات مش متاح دلوقتي.")

    # --- top pages ---------------------------------------------------------
    pages = []
    try:
        hits = api("/api/v0/stats/hits", start=SINCE, end=end, limit=50)
        for row in hits.get("hits") or []:
            pages.append(
                {
                    "path": row.get("path") or "",
                    "title": row.get("title") or "",
                    "count": int(row.get("count") or 0),
                }
            )
        pages.sort(key=lambda p: p["count"], reverse=True)
        pages = pages[:10]
    except Exception as exc:  # noqa: BLE001
        print("stats/hits failed: %s" % exc, file=sys.stderr)
        notes.append("قائمة الصفحات مش متاحة دلوقتي.")

    data = {
        "generated_at": end,
        "timezone": TZ_NAME,
        "total": total,
        "today": today,
        "last7": last7,
        "days": days,
        "pages": pages,
        "note": " ".join(notes) if notes else None,
    }

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(
        "wrote %s: total=%s today=%s last7=%s pages=%d"
        % (OUT, total, today, last7, len(pages))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
