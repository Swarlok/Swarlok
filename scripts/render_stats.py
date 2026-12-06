#!/usr/bin/env python3
"""Render the animated contribution heatmap and stats card used in the profile README.

Reads public data from the GitHub GraphQL API and writes two self-contained SVGs
into ../assets. Needs a token in GH_TOKEN (the Actions GITHUB_TOKEN is enough).
Standard library only.
"""
import datetime as dt
import json
import os
import urllib.request
from html import escape

LOGIN = os.environ.get("GH_LOGIN", "Swarlok")
TOKEN = os.environ["GH_TOKEN"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel weekday } }
      }
    }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100) {
      nodes {
        name
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

# Theme
BG, BORDER, TEXT, MUTED = "#0d1117", "#30363d", "#c9d1d9", "#8b949e"
GREEN, GREEN_LIGHT = "#2ea043", "#3fb950"
LEVELS = {
    "NONE": "#161b22",
    "FIRST_QUARTILE": "#0e4429",
    "SECOND_QUARTILE": "#006d32",
    "THIRD_QUARTILE": "#26a641",
    "FOURTH_QUARTILE": "#39d353",
}
FONT = "font-family=\"'Segoe UI', system-ui, -apple-system, Ubuntu, sans-serif\""


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]


def streaks(days):
    """Return (current, longest) streaks of consecutive days with contributions."""
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    tail = list(reversed(days))
    if tail and tail[0]["contributionCount"] == 0:  # today may not have started yet
        tail = tail[1:]
    for d in tail:
        if not d["contributionCount"]:
            break
        current += 1
    return current, longest


# --------------------------------------------------------------------------- heatmap

def render_heatmap(cal):
    weeks = cal["weeks"]
    cell, step = 11, 14
    left, top = 44, 36
    width = left + len(weeks) * step + 18
    height = top + 7 * step + 40
    sweep = 0.055 * len(weeks)  # seconds for the wave to cross the grid
    period = sweep + 3.0
    intro = 0.03 * len(weeks) + 0.6

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">',
        f'<title id="t">{LOGIN} contribution heatmap</title>',
        f'<desc id="d">{cal["totalContributions"]} contributions in the last year. Brighter green means more.</desc>',
        "<defs>",
        '<linearGradient id="beam" x1="0" x2="1">'
        f'<stop offset="0" stop-color="{GREEN_LIGHT}" stop-opacity="0"/>'
        f'<stop offset=".5" stop-color="{GREEN_LIGHT}" stop-opacity=".35"/>'
        f'<stop offset="1" stop-color="{GREEN_LIGHT}" stop-opacity="0"/></linearGradient>',
        f'<clipPath id="grid"><rect x="{left - 4}" y="{top - 4}" width="{len(weeks) * step + 5}" height="{7 * step + 5}"/></clipPath>',
        "</defs>",
        "<style>",
        ".c{transform-box:fill-box;transform-origin:center}",
        ".beam{opacity:0}",
        "@media (prefers-reduced-motion:no-preference){",
        " .c{animation:pop .45s cubic-bezier(.3,1.5,.5,1) both}",
        f" .a{{animation:pop .45s cubic-bezier(.3,1.5,.5,1) both,wave {period:.2f}s ease-in-out infinite}}",
        f" .beam{{animation:beam {period:.2f}s linear {intro:.2f}s infinite}}",
        "}",
        "@keyframes pop{from{transform:scale(0);opacity:0}to{transform:scale(1);opacity:1}}",
        "@keyframes wave{0%,9%,100%{transform:scale(1)}4%{transform:scale(1.45)}}",
        f"@keyframes beam{{0%{{opacity:1;transform:translateX(0)}}"
        f"{sweep / period * 100:.1f}%{{opacity:1;transform:translateX({len(weeks) * step + 60}px)}}"
        f"{sweep / period * 100 + 0.1:.1f}%,100%{{opacity:0;transform:translateX({len(weeks) * step + 60}px)}}}}",
        "</style>",
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8" fill="{BG}" stroke="{BORDER}"/>',
        f'<g fill="{MUTED}" {FONT} font-size="10">',
    ]

    # month and weekday labels
    last_month = None
    for i, w in enumerate(weeks):
        first = dt.date.fromisoformat(w["contributionDays"][0]["date"])
        if first.month != last_month and i < len(weeks) - 2:
            if last_month is not None or first.day <= 7:
                out.append(f'<text x="{left + i * step}" y="{top - 9}">{first.strftime("%b")}</text>')
            last_month = first.month
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="12" y="{top + row * step + 9}">{name}</text>')
    out.append("</g>")

    # cells
    out.append('<g clip-path="url(#grid)">')
    for i, w in enumerate(weeks):
        pop_delay = 0.03 * i + 0.05 * w["contributionDays"][0]["weekday"] / 7
        wave_delay = intro + 0.055 * i
        for d in w["contributionDays"]:
            x, y = left + i * step, top + d["weekday"] * step
            fill = LEVELS.get(d["contributionLevel"], LEVELS["NONE"])
            n = d["contributionCount"]
            label = f'{n} contribution{"" if n == 1 else "s"} on {d["date"]}'
            if n:
                out.append(
                    f'<rect class="c a" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{fill}" '
                    f'style="animation-delay:{pop_delay:.2f}s,{wave_delay:.2f}s"><title>{label}</title></rect>'
                )
            else:
                out.append(
                    f'<rect class="c" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{fill}" '
                    f'style="animation-delay:{pop_delay:.2f}s"><title>{label}</title></rect>'
                )
    out.append(
        f'<rect class="beam" x="{left - 60}" y="{top - 4}" width="44" height="{7 * step + 5}" fill="url(#beam)"/>'
    )
    out.append("</g>")

    # footer: total + legend
    fy = top + 7 * step + 22
    out.append(
        f'<text x="{left}" y="{fy}" fill="{TEXT}" {FONT} font-size="12">'
        f'<tspan fill="{GREEN_LIGHT}" font-weight="600">{cal["totalContributions"]}</tspan> contributions in the last year</text>'
    )
    lx = width - 18 - 5 * step - 62
    out.append(f'<text x="{lx}" y="{fy}" fill="{MUTED}" {FONT} font-size="10">Less</text>')
    for k, color in enumerate(LEVELS.values()):
        out.append(f'<rect x="{lx + 28 + k * step}" y="{fy - 10}" width="{cell}" height="{cell}" rx="2.5" fill="{color}"/>')
    out.append(f'<text x="{lx + 32 + 5 * step}" y="{fy}" fill="{MUTED}" {FONT} font-size="10">More</text>')
    out.append("</svg>")
    return "\n".join(out)


# --------------------------------------------------------------------------- stats card

def top_languages(repos, limit=5):
    totals, colors = {}, {}
    for repo in repos:
        if repo["name"].lower() == LOGIN.lower():
            continue
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            totals[name] = totals.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or GREEN
    grand = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return [(name, size / grand * 100, colors[name]) for name, size in ranked]


def render_card(user):
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    active = sum(1 for d in days if d["contributionCount"])
    langs = top_languages(user["repositories"]["nodes"])

    width, height = 798, 230
    tiles = [
        ("Contributions", cal["totalContributions"]),
        ("Active days", active),
        ("Commits", cc["totalCommitContributions"]),
        ("Pull requests", cc["totalPullRequestContributions"]),
        ("Current streak", f"{current}d"),
        ("Longest streak", f"{longest}d"),
    ]

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">',
        f'<title id="t">{LOGIN} GitHub stats</title>',
        f'<desc id="d">{cal["totalContributions"]} contributions, {active} active days, '
        f'current streak {current} days, longest streak {longest} days in the last year.</desc>',
        "<style>",
        ".up,.bar,.dot{transform-box:fill-box}",
        ".bar{transform-origin:left center}",
        ".dot{transform-origin:center}",
        "@media (prefers-reduced-motion:no-preference){",
        " .up{animation:up .6s cubic-bezier(.2,.8,.2,1) both}",
        " .bar{animation:grow 1.1s cubic-bezier(.2,.8,.2,1) both}",
        " .dot{animation:pulse 1.8s ease-in-out infinite}",
        "}",
        "@keyframes up{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}",
        "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}",
        "@keyframes pulse{0%,100%{transform:scale(1);opacity:1}50%{transform:scale(1.8);opacity:.35}}",
        "</style>",
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8" fill="{BG}" stroke="{BORDER}"/>',
        f'<g {FONT}>',
        f'<text x="24" y="34" fill="{GREEN_LIGHT}" font-size="15" font-weight="600">Last 12 months</text>',
        f'<text x="430" y="34" fill="{GREEN_LIGHT}" font-size="15" font-weight="600">Top languages</text>',
        f'<text x="{width - 24}" y="34" fill="{MUTED}" font-size="10" text-anchor="end">by code size · public repos</text>',
        f'<line x1="405" y1="20" x2="405" y2="{height - 20}" stroke="{BORDER}"/>',
    ]

    # metric tiles: 3 columns x 2 rows
    for k, (label, value) in enumerate(tiles):
        col, row = k % 3, k // 3
        x, y = 24 + col * 126, 60 + row * 80
        out.append(
            f'<g class="up" style="animation-delay:{0.1 + k * 0.12:.2f}s">'
            f'<rect x="{x}" y="{y}" width="114" height="68" rx="6" fill="#161b22" stroke="{BORDER}"/>'
            f'<text x="{x + 12}" y="{y + 32}" fill="{TEXT}" font-size="22" font-weight="700">{escape(str(value))}</text>'
            f'<text x="{x + 12}" y="{y + 52}" fill="{MUTED}" font-size="11">{label}</text>'
            "</g>"
        )
        if label == "Current streak" and current:
            out.append(f'<circle class="dot" cx="{x + 100}" cy="{y + 14}" r="3.5" fill="{GREEN_LIGHT}"/>')

    # language bars
    for k, (name, pct, color) in enumerate(langs):
        y = 62 + k * 32
        bar_w = max(344 * pct / 100, 4)
        out.append(
            f'<g class="up" style="animation-delay:{0.2 + k * 0.12:.2f}s">'
            f'<text x="430" y="{y + 9}" fill="{TEXT}" font-size="12">{escape(name)}</text>'
            f'<text x="{width - 24}" y="{y + 9}" fill="{MUTED}" font-size="11" text-anchor="end">{pct:.1f}%</text>'
            f'<rect x="430" y="{y + 15}" width="344" height="7" rx="3.5" fill="#21262d"/>'
            "</g>"
            f'<rect class="bar" x="430" y="{y + 15}" width="{bar_w:.1f}" height="7" rx="3.5" '
            f'fill="{color}" style="animation-delay:{0.35 + k * 0.12:.2f}s"/>'
        )
    out.append("</g></svg>")
    return "\n".join(out)


def main():
    user = fetch()
    os.makedirs(OUT, exist_ok=True)
    files = {
        "contributions.svg": render_heatmap(user["contributionsCollection"]["contributionCalendar"]),
        "stats.svg": render_card(user),
    }
    for name, svg in files.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(svg + "\n")
        print(f"wrote assets/{name}")


if __name__ == "__main__":
    main()
