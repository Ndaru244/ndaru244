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


def esc(value):
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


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
    years = range(2019, date.today().year + 1)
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
            issues(states: [OPEN, CLOSED]) {{ totalCount }}
            repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {{
              nodes {{
                name
                stargazerCount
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
    repos = user["repositories"]["nodes"]
    stars = sum(repo["stargazerCount"] for repo in repos)
    commits = 0
    languages = {}
    colors = {}
    for repo in repos:
        if repo["name"].lower() == USER.lower():
            continue
        target = ((repo.get("defaultBranchRef") or {}).get("target") or {})
        commits += (target.get("history") or {}).get("totalCount") or 0
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            languages[name] = languages.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"] or "#8b949e"
    days = {}
    for year in years:
        calendar = user[f"y{year}"]["contributionCalendar"]["weeks"]
        for week in calendar:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
    current, longest = current_and_longest(days, date.today())
    ranked = sorted(languages.items(), key=lambda item: item[1], reverse=True)[:5]
    total = sum(languages.values()) or 1
    return {
        "stars": stars,
        "commits": commits,
        "prs": user["pullRequests"]["totalCount"],
        "issues": user["issues"]["totalCount"],
        "contribs": sum(days.values()),
        "current": current,
        "longest": longest,
        "languages": [
            (name, size / total * 100, colors[name]) for name, size in ranked
        ],
        "updated": date.today().isoformat(),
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
        f'  <rect width="{width}" height="{height}" rx="4.5" fill="#1a1b27"/>\n'
        f"{body}\n</svg>\n"
    )


def render(stats):
    stats_body = "\n".join(
        [
            text(25, 36, f"{USER}'s GitHub Stats", 16, "#70a5fd", "600"),
            text(25, 84, stats["stars"], 22, "#38bdae", "700"),
            text(25, 104, "Total Stars", 12, "#38bdae"),
            text(25, 150, stats["commits"], 22, "#38bdae", "700"),
            text(25, 170, "Total Commits", 12, "#38bdae"),
            text(230, 84, stats["prs"], 22, "#38bdae", "700"),
            text(230, 104, "Total PRs", 12, "#38bdae"),
            text(230, 150, stats["issues"], 22, "#38bdae", "700"),
            text(230, 170, "Total Issues", 12, "#38bdae"),
        ]
    )
    rows = [text(20, 32, "Most Used Languages", 16, "#70a5fd", "600")]
    for index, (name, pct, color) in enumerate(stats["languages"]):
        y = 64 + index * 26
        width = round(210 * pct / 100)
        rows.append(text(20, y, name, 12, "#38bdae"))
        rows.append(
            f'<rect x="130" y="{y - 10}" width="210" height="8" rx="4" fill="#292e42"/>'
        )
        if width:
            rows.append(
                f'<rect x="130" y="{y - 10}" width="{width}" height="8" rx="4" fill="{esc(color)}"/>'
            )
        rows.append(text(352, y, f"{pct:.1f}%", 12, "#38bdae", anchor="end"))
    streak_body = "\n".join(
        [
            text(20, 36, "Contribution Streak", 16, "#70a5fd", "600"),
            text(80, 108, stats["contribs"], 28, "#38bdae", "700", "middle"),
            text(80, 132, "Total Contributions", 12, "#38bdae", anchor="middle"),
            text(230, 108, stats["current"], 28, "#38bdae", "700", "middle"),
            text(230, 132, "Current Streak", 12, "#38bdae", anchor="middle"),
            text(370, 108, stats["longest"], 28, "#38bdae", "700", "middle"),
            text(370, 132, "Longest Streak", 12, "#38bdae", anchor="middle"),
            text(20, 176, f"Updated {stats['updated']}", 11, "#565f89"),
        ]
    )
    return {
        "overview.svg": card(430, 195, stats_body),
        "languages.svg": card(380, 195, "\n".join(rows)),
        "streak.svg": card(430, 195, streak_body),
    }


def main():
    _self_check()
    stats = fetch()
    images = render(stats)
    for name, svg in images.items():
        if "<svg" not in svg or str(stats["commits"]) not in images["overview.svg"]:
            raise SystemExit(f"invalid svg: {name}")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, svg in images.items():
        (OUT / name).write_text(svg)
    print(json.dumps({k: v for k, v in stats.items() if k != "languages"}))
    print("languages", [(n, round(p, 1)) for n, p, _ in stats["languages"]])


if __name__ == "__main__":
    main()
