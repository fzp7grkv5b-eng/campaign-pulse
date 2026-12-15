"""Generate a synthetic event log: a quiet baseline day and a campaign day
where a 1-hour ad burst sends lots of traffic to a landing page that mostly bounces."""
import csv
import random
import sys
from datetime import datetime, timedelta


def sessions(rng, day, hour_weights, n, source):
    for i in range(n):
        hour = rng.choices(range(24), hour_weights)[0]
        yield source, day + timedelta(hours=hour, minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))


def main(out="sample_events.csv", seed=7):
    rng = random.Random(seed)
    normal = [1, 1, 1, 1, 1, 2, 3, 5, 7, 9, 10, 10, 9, 9, 10, 10, 9, 8, 8, 9, 10, 9, 6, 3]
    burst = [0] * 24
    burst[10] = 1
    base_day, camp_day = datetime(2026, 12, 1), datetime(2026, 12, 8)
    plan = [(base_day, normal, 1200, "organic"), (camp_day, normal, 1300, "organic"), (camp_day, burst, 8000, "ad")]
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ts", "session_id", "source", "page", "action", "amount"])
        sid = 0
        for day, weights, n, source in plan:
            for src, t in sessions(rng, day, weights, n, source):
                sid += 1
                landing = "/event" if src == "ad" else "/home"
                w.writerow([t.isoformat(), sid, src, landing, "view", ""])
                p_coupon, p_browse, p_order = (0.013, 0.07, 0.002) if src == "ad" else (0.0, 0.55, 0.05)
                if rng.random() < p_coupon:
                    w.writerow([(t + timedelta(seconds=20)).isoformat(), sid, src, landing, "coupon", ""])
                if rng.random() < p_browse:
                    w.writerow([(t + timedelta(seconds=40)).isoformat(), sid, src, "/product", "view", ""])
                    if rng.random() < 0.3:
                        w.writerow([(t + timedelta(seconds=90)).isoformat(), sid, src, "/cart", "add_to_cart", ""])
                    if rng.random() < p_order / p_browse:
                        amt = rng.choice([12000, 25000, 39000, 58000])
                        w.writerow([(t + timedelta(minutes=5)).isoformat(), sid, src, "/checkout", "order", amt])
    print(f"wrote {out}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
