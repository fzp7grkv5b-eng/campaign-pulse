# campaign-pulse

**Did that paid campaign actually move anything?**

A one-hour homepage takeover can send tens of thousands of people to a landing page — and still leave orders flat. `campaign-pulse` reads a plain event log and answers the questions that matter the morning after:

- How much traffic did the campaign window bring vs. the same window a week earlier?
- How many ad visitors left without touching anything but the landing page?
- How many grabbed the coupon, added to cart, ordered?
- Did orders and revenue actually go up?

It writes a single self-contained HTML report, and can optionally ask **Grok** (xAI API) for a blunt three-sentence verdict.

No dependencies — Python 3.10+ standard library only.

## Quick start

```bash
python3 make_sample.py                       # synthetic log: baseline day + campaign day
python3 campaign_pulse.py sample_events.csv --start 2026-12-08T10:00 --out report.html
open report.html
```

Sample output (synthetic data):

```
landing_bounce_rate  93.1%     # ad visitors who never left the landing page
coupon_rate          1.43%
ad_orders            17        # out of 8,000 ad sessions
```

## Grok narrative (optional)

```bash
export XAI_API_KEY=...          # https://console.x.ai
python3 campaign_pulse.py sample_events.csv --start 2026-12-08T10:00 --grok
```

Uses the OpenAI-compatible endpoint `https://api.x.ai/v1/chat/completions`. Model defaults to `grok-4.7` (override with `--model` or `XAI_MODEL`). Without a key the report is still generated; only the narrative is skipped.

## Input format

| column | example | notes |
|---|---|---|
| `ts` | `2026-12-08T10:05:12` | ISO 8601 |
| `session_id` | `48213` | |
| `source` | `ad` / `organic` | first event of the session decides |
| `page` | `/event` | landing page is set with `--landing` |
| `action` | `view`, `coupon`, `add_to_cart`, `order` | |
| `amount` | `39000` | orders only |

Export this from GA4, your web server logs, or your order DB — the tool does not care where it came from.

## Options

```
--start           campaign window start (required)
--hours           window length, default 1
--baseline-days   compare with the same window N days earlier, default 7
--landing         landing page path, default /event
--grok            add a Grok narrative (needs XAI_API_KEY)
```

## Tests

```bash
python3 -m unittest
```

## License

MIT
