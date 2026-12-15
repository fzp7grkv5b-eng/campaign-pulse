"""campaign-pulse: did that paid campaign actually move anything?

Reads an event log (CSV) and compares the campaign window with the same
window on a baseline day: traffic, landing-page drop-off, coupon uptake,
orders and revenue. Writes a self-contained HTML report and, optionally,
a short narrative written by Grok (xAI API).

CSV columns: ts (ISO 8601), session_id, source, page, action, amount
  action is one of: view, coupon, add_to_cart, order (amount only for order)
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import sys
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

XAI_URL = "https://api.x.ai/v1/chat/completions"


@dataclass
class WindowStats:
    sessions: int = 0
    ad_sessions: int = 0
    landing_only: int = 0          # ad sessions that never left the landing page
    coupon_sessions: int = 0
    cart_sessions: int = 0
    orders: int = 0
    revenue: float = 0.0
    ad_orders: int = 0
    by_hour: dict = field(default_factory=lambda: defaultdict(int))

    @property
    def bounce_rate(self) -> float:
        return self.landing_only / self.ad_sessions if self.ad_sessions else 0.0

    @property
    def coupon_rate(self) -> float:
        return self.coupon_sessions / self.ad_sessions if self.ad_sessions else 0.0


def load(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["ts"] = datetime.fromisoformat(r["ts"])
        r["amount"] = float(r["amount"] or 0)
    return rows


def window_stats(rows: list[dict], start: datetime, end: datetime, landing: str) -> WindowStats:
    sessions: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if start <= r["ts"] < end:
            sessions[r["session_id"]].append(r)
    s = WindowStats()
    for events in sessions.values():
        s.sessions += 1
        s.by_hour[events[0]["ts"].hour] += 1
        is_ad = events[0]["source"] == "ad"
        orders = [e for e in events if e["action"] == "order"]
        s.orders += len(orders)
        s.revenue += sum(e["amount"] for e in orders)
        if not is_ad:
            continue
        s.ad_sessions += 1
        s.ad_orders += len(orders)
        if all(e["page"] == landing for e in events):
            s.landing_only += 1
        if any(e["action"] == "coupon" for e in events):
            s.coupon_sessions += 1
        if any(e["action"] == "add_to_cart" for e in events):
            s.cart_sessions += 1
    return s


def change(now: float, base: float) -> str:
    if not base:
        return "n/a"
    return f"{(now - base) / base * 100:+.1f}%"


def summarize(now: WindowStats, base: WindowStats) -> dict:
    return {
        "sessions": [now.sessions, base.sessions, change(now.sessions, base.sessions)],
        "ad_sessions": [now.ad_sessions, base.ad_sessions, change(now.ad_sessions, base.ad_sessions)],
        "landing_bounce_rate": f"{now.bounce_rate:.1%}",
        "coupon_rate": f"{now.coupon_rate:.2%}",
        "ad_cart_sessions": now.cart_sessions,
        "ad_orders": now.ad_orders,
        "orders": [now.orders, base.orders, change(now.orders, base.orders)],
        "revenue": [round(now.revenue), round(base.revenue), change(now.revenue, base.revenue)],
    }


def grok_narrative(summary: dict, model: str) -> str:
    """Ask Grok for a 3-sentence verdict. Raises if XAI_API_KEY is missing."""
    key = os.environ["XAI_API_KEY"]
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a blunt growth analyst. Use only the numbers given. "
                                          "Say whether the campaign drove incremental orders, and the single biggest leak in the funnel. 3 sentences."},
            {"role": "user", "content": json.dumps(summary)},
        ],
    }
    req = urllib.request.Request(XAI_URL, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)["choices"][0]["message"]["content"].strip()


def render_html(summary: dict, now: WindowStats, title: str, narrative: str | None) -> str:
    def row(label, v):
        if isinstance(v, list):
            return f"<tr><td>{label}</td><td>{v[0]:,}</td><td>{v[1]:,}</td><td>{v[2]}</td></tr>"
        return f"<tr><td>{label}</td><td colspan=3>{v}</td></tr>"
    rows = "".join(row(k.replace("_", " "), v) for k, v in summary.items())
    peak = max(now.by_hour.values(), default=1)
    bars = "".join(
        f"<div class=b style='height:{now.by_hour.get(h, 0) / peak * 100:.0f}%' title='{h}:00 {now.by_hour.get(h, 0)}'></div>"
        for h in range(24))
    note = f"<p class=n>{html.escape(narrative)}</p>" if narrative else ""
    return f"""<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>
<style>body{{font:14px system-ui;margin:32px;max-width:760px}}table{{border-collapse:collapse;width:100%}}
td,th{{padding:6px 10px;border-bottom:1px solid #eee;text-align:right}}td:first-child,th:first-child{{text-align:left}}
.c{{display:flex;align-items:flex-end;gap:2px;height:80px;margin:16px 0}}.b{{flex:1;background:#3b82f6}}
.n{{background:#f6f8fa;padding:12px;border-left:3px solid #111}}</style>
<h1>{html.escape(title)}</h1>{note}
<table><tr><th>metric</th><th>campaign</th><th>baseline</th><th>change</th></tr>{rows}</table>
<h3>sessions by hour (campaign day)</h3><div class=c>{bars}</div>"""


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("csv")
    p.add_argument("--start", required=True, help="campaign window start, e.g. 2026-12-08T10:00")
    p.add_argument("--hours", type=float, default=1)
    p.add_argument("--baseline-days", type=int, default=7, help="compare with the same window N days earlier")
    p.add_argument("--landing", default="/event")
    p.add_argument("--out", default="report.html")
    p.add_argument("--grok", action="store_true", help="add a narrative from Grok (needs XAI_API_KEY)")
    p.add_argument("--model", default=os.environ.get("XAI_MODEL", "grok-4.7"))
    a = p.parse_args(argv)

    rows = load(a.csv)
    start = datetime.fromisoformat(a.start)
    end = start + timedelta(hours=a.hours)
    shift = timedelta(days=a.baseline_days)
    now = window_stats(rows, start, end, a.landing)
    base = window_stats(rows, start - shift, end - shift, a.landing)
    summary = summarize(now, base)

    narrative = None
    if a.grok:
        try:
            narrative = grok_narrative(summary, a.model)
        except Exception as e:  # report is still useful without the narrative
            print(f"grok narrative skipped: {e}", file=sys.stderr)

    day = start.replace(hour=0, minute=0)
    now_day = window_stats(rows, day, day + timedelta(days=1), a.landing)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(render_html(summary, now_day, f"Campaign pulse — {a.start}", narrative))
    print(json.dumps(summary, indent=2))
    print(f"report: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
