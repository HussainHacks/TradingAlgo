"""Local paper summaries and development report generation."""

import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .study import ROOT


def period(snapshot, days, now):
    start = now - timedelta(days=days)
    rows = [
        x for x in snapshot["history"] if datetime.fromisoformat(x["timestamp"]) <= now
    ]
    recent = [x for x in rows if datetime.fromisoformat(x["timestamp"]) >= start]
    old = rows[: len(rows) - len(recent)]
    nav = old[-1]["equity"] if old else snapshot["capital"]
    return dict(
        through=now.isoformat(),
        days=days,
        observations=len(recent),
        fills=sum(x["fill_qty"] != 0 for x in recent),
        cost=sum(x["cost"] for x in recent),
        last_mark=rows[-1]["timestamp"] if rows else None,
        return_to_last_mark=recent[-1]["equity"] / nav - 1 if recent else None,
        rejected=sum(x["status"] == "rejected" for x in recent),
        halted=snapshot["killed"],
    )


def paper():
    from .api import ledger

    state = ledger().snapshot()
    now = datetime.now(timezone.utc)
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    for days in (1, 7):
        path = folder / f"{now.date()}-{days}d.json"
        path.write_text(json.dumps(period(state, days, now), indent=2))


def development():
    runs = {}
    for path in sorted((ROOT / "runs").glob("*.json"), key=lambda x: x.stat().st_mtime):
        r = json.loads(path.read_text(encoding="utf8"))
        if r["status"] == "complete":
            runs[(r["symbol"], r["strategy"])] = r
    lines = [
        "# Development and stress report",
        "",
        "Latest completed run per asset and rule. These are simulated results. Each isolated account starts at $100,000 with a 9.5% target on eligible bars. USDT is valued at par. The first 504 observations warm up the policy. The subsequent windows form one continuous portfolio with no parameter refitting. Cash earns zero. Positions remain marked at the last close. Trades count only flat-to-flat episodes.",
        "",
        "A positive total can coexist with negative closed-trade expectancy. Exposure is capped while passive holds one full unit of capital. Matched passive scales realized benchmark returns to sample volatility after the fact, with no rebalancing costs. This is descriptive only. The fast screen omits drift trades and ignores risk rejections. Event results determine evaluation.",
        "",
        "Intervals are mean daily excess in basis points from 20,000 circular 21-day block samples. Bonferroni uses a conservative 128-comparison budget for this fixed study. Extreme tails depend on about four samples each. Do not infer significance. Repeated exploratory trials beyond that budget require a new correction.",
        "",
        "Stress entries show total returns. Double and five multiply both fee and impact. Delay adds one bar. Thin retains one millionth of observed volume. Gap permanently cuts prices 35% halfway through evaluation. Shock applies a 15% alternating weekly discount. Size uses an 8% target. These perturbations are hypothetical.",
        "",
    ]
    for (symbol, name), r in sorted(runs.items()):
        base = r["results"][0]
        end = r["curve"][-1]
        lines.extend(
            [
                f"## {symbol} · {name}",
                "",
                f"Run `{r['id']}` · dataset SHA-256 `{r['dataset']}`",
                "",
                f"Passive {end['passive'] / r['capital'] - 1:.2%}, matched {end['matched'] / r['capital'] - 1:.2%}, simple trend {end['simple'] / r['capital'] - 1:.2%}. Screen minus event {r['screening_difference']:.2%}.",
                f"Cash excess interval {tuple(round(x * 10000, 3) for x in r['cash_interval'])}. Matched excess interval {tuple(round(x * 10000, 3) for x in r['matched_interval'])}.",
                "",
                "|Scenario|Net|CAGR|Sharpe|Max DD|Trades|Cost USD|Expectancy USD|",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for x in r["results"]:

            def number(key):
                return "—" if x[key] is None else f"{x[key]:.3f}"

            lines.append(
                f"|{x['scenario']}|{x['total']:.2%}|{x['cagr']:.2%}|{number('sharpe')}|{x['drawdown']:.2%}|{x['trades']}|{x['cost']:.2f}|{number('expectancy')}|"
            )
        lines.extend(
            [
                "",
                "|Start UTC|End UTC|Prior bars|Policy|Passive|",
                "|---|---|---:|---:|---:|",
            ]
        )
        for x in r["folds"]:
            lines.append(
                f"|{x['start']}|{x['end']}|{x['prior_bars']}|{x['total']:.2%}|{x['passive']:.2%}|"
            )
        lines.extend(
            [
                "",
                f"Promotion blocked. Completed {base['trades']} of 100 required trades. No final test.",
                "",
            ]
        )
    Path("docs/results.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["development", "paper"])
    (development if parser.parse_args().mode == "development" else paper)()
