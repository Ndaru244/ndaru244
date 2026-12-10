#!/usr/bin/env python3
import json
import os
import urllib.request
from datetime import date, timedelta
from pathlib import Path

USER = os.environ.get("GH_USER", "Ndaru244")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
OUT = Path(os.environ.get("STATS_OUT", "stats"))
FONT = "Segoe UI, Ubuntu, Sans-Serif"
TITLE = "#7aa2f7"
NUM = "#c0caf5"
MUTED = "#565f89"
TRACK = "#24283b"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FILLS = ["#24283b", "#16324a", "#1f5678", "#3d8eb5", "#7dcfff"]


def current_and_longest(days, today):
    if not days:
        return 0, 0
    start = min(date.fromisoformat(d) for d in days)
    end = max(date.fromisoformat(d) for d in days)
    longest = run = 0
    cursor = start
    while cursor <= end:
        if days.get(cursor.isoformat(), 0) > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
        cursor += timedelta(days=1)
    probe = today
    if days.get(probe.isoformat(), 0) == 0:
        probe -= timedelta(days=1)
    current = 0
    while days.get(probe.isoformat(), 0) > 0:
        current += 1
        probe -= timedelta(days=1)
    return current, longest


def weeks_ending(days, today):
    start = today - timedelta(days=364)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    weeks = []
    cursor = start
    while cursor <= today:
        week = []
        for _ in range(7):
            week.append((cursor, days.get(cursor.isoformat(), 0)))
            cursor += timedelta(days=1)
        weeks.append(week)
    return weeks


def level(count):
    if count <= 0:
        return 0
    if count < 4:
        return 1
    if count < 8:
        return 2
    if count < 12:
        return 3
    return 4


def _self_check():
    sample = {
        "2026-12-01": 1,
        "2026-12-02": 1,
        "2026-12-03": 1,
        "2026-12-04": 0,
        "2026-12-08": 1,
        "2026-12-09": 1,
        "2026-12-10": 0,
    }
    assert current_and_longest(sample, date(2026, 12, 10)) == (2, 3)
    assert current_and_longest({}, date(2026, 12, 10)) == (0, 0)
    weeks = weeks_ending({}, date(2026, 12, 10))
    assert weeks and all(len(week) == 7 for week in weeks)
    assert weeks[0][0][0].weekday() == 6
    assert level(0) == 0 and level(12) == 4


def esc(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def graphql(query):
    if not TOKEN:
        raise SystemExit("GH_TOKEN missing")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "ndaru244-stats",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(json.dumps(body["errors"]))
    return body["data"]


def fetch():
    today = date.today()
    years = range(2019, today.year + 1)
    year_fields = "\n".join(
        f'y{year}: contributionsCollection(from: "{year}-01-01T00:00:00Z", to: "{year}-12-31T23:59:59Z") '
        "{ contributionCalendar { weeks { contributionDays { contributionCount date } } } }"
        for year in years
    )
    data = graphql(
        f"""
        query {{
          user(login: "{USER}") {{
            pullRequests(states: [OPEN, CLOSED, MERGED]) {{ totalCount }}
            repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {{
              nodes {{
                name
                defaultBranchRef {{ target {{ ... on Commit {{ history {{ totalCount }} }} }} }}
                languages(first: 8, orderBy: {{field: SIZE, direction: DESC}}) {{
                  edges {{ size node {{ name color }} }}
                }}
              }}
            }}
            {year_fields}
          }}
        }}
        """
    )
    user = data["user"]
    commits = 0
    languages = {}
    colors = {}
    repo_count = 0
    for repo in user["repositories"]["nodes"]:
        if repo["name"].lower() == USER.lower():
            continue
        repo_count += 1
        target = ((repo.get("defaultBranchRef") or {}).get("target") or {})
        commits += (target.get("history") or {}).get("totalCount") or 0
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            languages[name] = languages.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"] or "#8b949e"
    days = {}
    for year in years:
        for week in user[f"y{year}"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    _, longest = current_and_longest(days, today)
    ranked = sorted(languages.items(), key=lambda item: item[1], reverse=True)[:4]
    total = sum(languages.values()) or 1
    cutoff = (today - timedelta(days=365)).isoformat()
    return {
        "repos": repo_count,
        "commits": commits,
        "prs": user["pullRequests"]["totalCount"],
        "year": sum(count for day, count in days.items() if day >= cutoff),
        "longest": longest,
        "today": today,
        "weeks": weeks_ending(days, today),
        "languages": [
            (name, size / total * 100, colors[name]) for name, size in ranked
        ],
    }


def text(x, y, value, size, fill, weight="400", anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{weight}" '
        f'font-family="{FONT}" text-anchor="{anchor}">{esc(value)}</text>'
    )


def card(width, height, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">\n'
        f'  <rect width="{width}" height="{height}" rx="8" fill="#1a1b27"/>\n'
        f"{body}\n</svg>\n"
    )


def rule(width):
    return f'<line x1="22" y1="46" x2="{width - 22}" y2="46" stroke="{TRACK}" stroke-width="1"/>'


def stat(x, y, value, label):
    return "\n".join(
        [
            text(x, y, value, 26, NUM, "600"),
            text(x, y + 20, label, 12, MUTED),
        ]
    )


def overview(stats):
    body = "\n".join(
        [
            text(22, 32, "Activity", 15, TITLE, "600"),
            rule(420),
            stat(22, 90, stats["repos"], "Repos"),
            stat(216, 90, stats["commits"], "Commits"),
            stat(22, 148, stats["prs"], "Pull requests"),
            stat(216, 148, stats["year"], "Last 12 months"),
        ]
    )
    return card(420, 176, body)


def languages(stats):
    shown = [item for item in stats["languages"] if item[1] >= 5] or stats["languages"][:3]
    rows = [text(22, 32, "Languages", 15, TITLE, "600"), rule(400)]
    step = 32 if len(shown) < 4 else 26
    for index, (name, pct, color) in enumerate(shown):
        y = 78 + index * step
        width = max(8, round(188 * pct / 100))
        rows.append(text(22, y, name, 12, "#a9b1d6"))
        rows.append(
            f'<rect x="118" y="{y - 9}" width="188" height="8" rx="4" fill="{TRACK}"/>'
        )
        rows.append(
            f'<rect x="118" y="{y - 9}" width="{width}" height="8" rx="4" fill="{esc(color)}"/>'
        )
        rows.append(text(378, y, f"{pct:.0f}%", 12, MUTED, anchor="end"))
    return card(400, 176, "\n".join(rows))


def contributions(stats):
    cell, gap = 8, 3
    step = cell + gap
    weeks = stats["weeks"]
    pad_x, grid_y = 20, 52
    width = pad_x * 2 + len(weeks) * step - gap
    height = grid_y + 7 * step - gap + 26
    parts = [
        text(pad_x, 24, "Last 12 months", 15, TITLE, "600"),
        text(width - pad_x, 24, stats["year"], 15, NUM, "600", "end"),
    ]
    last_month = None
    last_x = -100
    for index, week in enumerate(weeks):
        first = week[0][0]
        if first.month != last_month and first.day <= 7:
            x = pad_x + index * step
            if x - last_x >= 32:
                parts.append(text(x, 42, MONTHS[first.month - 1], 10, MUTED))
                last_x = x
            last_month = first.month
        for row, (day, count) in enumerate(week):
            if day > stats["today"]:
                count = 0
            x = pad_x + index * step
            y = grid_y + row * step
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{FILLS[level(count)]}"/>'
            )
    parts.append(
        text(pad_x, height - 8, f"Longest run {stats['longest']} days", 11, MUTED)
    )
    return card(width, height, "\n".join(parts))


def render(stats):
    return {
        "overview.svg": overview(stats),
        "languages.svg": languages(stats),
        "contributions.svg": contributions(stats),
    }


def main():
    _self_check()
    stats = fetch()
    images = render(stats)
    if str(stats["commits"]) not in images["overview.svg"]:
        raise SystemExit("overview missing commit count")
    if "<svg" not in images["contributions.svg"]:
        raise SystemExit("contributions svg missing")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, svg in images.items():
        (OUT / name).write_text(svg)
    shown = {k: v for k, v in stats.items() if k not in ("languages", "weeks", "today")}
    print(json.dumps(shown))
    print("languages", [(n, round(p, 1)) for n, p, _ in stats["languages"]])
    print("weeks", len(stats["weeks"]))


if __name__ == "__main__":
    main()
