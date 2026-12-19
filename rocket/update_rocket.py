"""Draws the last year of GitHub contributions as 0s and 1s, with a rocket collecting the 1s.

Runs every day from .github/workflows/rocket.yml. Needs only the Python standard library.
    python rocket/update_rocket.py <user> <output.svg>
With GITHUB_TOKEN set it asks the GitHub API; without it, it reads the public contribution page.
"""
import datetime as dt
import json
import math
import os
import random
import re
import sys
import urllib.request
from pathlib import Path

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
COLORS = ["#2c3466", "#d9772b", "#ff9a3c", "#ffc65c", "#fff3c4"]
X0, Y0, PITCH = 67., 34., 13.5          # first day's centre and the distance between days
LOOP, FLY = 15., .90                    # seconds per loop, share of it spent flying
START, END = -34., 872.                 # the rocket is hidden behind a planet at both ends


def get(url, data=None, headers=None):
    req = urllib.request.Request(url, data, {"User-Agent": "contribution-rocket", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def fetch(user):
    """-> (total, [(date, level)]) for the last year."""
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        q = ("query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{totalContributions "
             "weeks{contributionDays{date contributionLevel}}}}}}")
        res = json.loads(get("https://api.github.com/graphql",
                             json.dumps({"query": q, "variables": {"u": user}}).encode(),
                             {"Authorization": f"Bearer {token}"}))
        if res.get("errors"):
            sys.exit(f"GitHub API error: {res['errors']}")
        cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        days = [(d["date"], LEVELS[d["contributionLevel"]]) for w in cal["weeks"] for d in w["contributionDays"]]
        total = cal["totalContributions"]
    else:
        html = get(f"https://github.com/users/{user}/contributions")
        days = []
        for td in re.findall(r"<td[^>]*data-date[^>]*>", html):
            days.append((re.search(r'data-date="([\d-]+)"', td)[1], int(re.search(r'data-level="(\d)"', td)[1])))
        total = int(re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)[1].replace(",", ""))
    if len(days) < 300:
        sys.exit(f"Only {len(days)} days received; keeping the previous picture.")
    return total, sorted(days)


def draw(total, days):
    first = dt.date.fromisoformat(days[0][0])
    first -= dt.timedelta(days=(first.weekday() + 1) % 7)          # weeks start on Sunday
    cells = []
    for date, level in days:
        n = (dt.date.fromisoformat(date) - first).days
        cells.append((n // 7, n % 7, level, dt.date.fromisoformat(date)))
    weeks = max(c[0] for c in cells) + 1
    pitch = min(PITCH, 702 / (weeks - 1))
    px, py = lambda c: X0 + c * pitch, lambda r: Y0 + 8 + r * PITCH
    active = [c for c in cells if c[2]]

    # flight path: drifts gently, and leans towards the days with contributions
    mid = py(3)

    def height(x):
        num, den = .12 * (mid + 15 * math.sin(x / 62)), .12
        for c, r, lv, _ in active:
            w = math.exp(-((x - px(c)) / (pitch * 1.7)) ** 2 / 2)
            num, den = num + w * py(r), den + w
        edge = min(1, max(0, min(x - 10, 830 - x) / 90))           # level out near the planets
        edge = edge * edge * (3 - 2 * edge)
        return mid + (num / den - mid) * edge

    when = lambda x: (x - START) / (END - START) * FLY * 100       # % of the loop at which x is reached
    steps, frames = 110, []
    for i in range(steps + 1):
        x = START + (END - START) * i / steps
        a = math.degrees(math.atan2(height(x + 7) - height(x - 7), 14))
        frames.append(f"{when(x):.2f}%{{transform:translate({x:.1f}px,{height(x):.1f}px) rotate({max(-32, min(32, a)):.1f}deg)}}")
    css = ["@keyframes fly{" + "".join(frames) + f"100%{{transform:translate({END}px,{mid:.1f}px)}}}}",
           f".ship,.fl{{animation:fly {LOOP}s linear infinite}}"]

    out = []
    for lv in range(5):                                            # the quiet sky stays, dimly, under the 1s
        pts = [c for c in cells if (c[2] == 0) == (lv == 0) and (lv < 2)]
        if pts:
            xs = " ".join(f"{px(c) - 3.3:.1f}" for c, *_ in pts)
            ys = " ".join(f"{py(r) + 3.9:.1f}" for _, r, *_ in pts)
            color = COLORS[0] if lv == 0 else "#54391f"
            out.append(f'<text font-size="11" fill="{color}" x="{xs}" y="{ys}">{("0" if lv == 0 else "1") * len(pts)}</text>')
    for col in sorted({c[0] for c in active}):
        x, t = px(col), when(px(col) - 6)
        css.append(f"@keyframes day{col}{{0%,{t - 1.2:.2f}%{{opacity:1;transform:none}}"
                   f"{t + .7:.2f}%{{opacity:1;transform:translate(6px,var(--d)) scale(.45)}}"
                   f"{t + 1.1:.2f}%,94%{{opacity:0;transform:translate(6px,var(--d)) scale(.2)}}"
                   f"94.1%{{opacity:0;transform:scale(2.2)}}98%,100%{{opacity:1;transform:none}}}}"
                   f".day{col}{{animation:day{col} {LOOP}s ease-in infinite}}")
        for c, r, lv, _ in active:
            if c == col:
                d = height(x + 6) - py(r)
                glow = f'<circle r="{5 + lv * 1.3:.1f}" fill="{COLORS[lv]}" opacity="{.10 + .05 * lv:.2f}"/>'
                out.append(f'<g transform="translate({x:.1f},{py(r):.1f})"><g class="day{col}" style="--d:{d:.1f}px">{glow}'
                           f'<text font-size="12.5" font-weight="700" fill="{COLORS[lv]}" x="-3.75" y="4.4">1</text></g></g>')

    month, last = None, -9                                         # month names above the grid
    for c, r, _, date in cells:
        if date.month != month and r == 0:
            if c - last > 2 and c < weeks - 1:
                out.append(f'<text class="W" x="{px(c) - 4:.1f}" y="25" font-size="10" fill="#7f8ac0">{date:%b}</text>')
                last = c
            month = date.month

    rnd, flame = random.Random(7), []                              # exhaust: digits that follow the same path, later
    for i in range(34):
        lag = i / 34
        color = ["#fff3c4", "#ffc65c", "#ff9a3c", "#ff5a3c", "#a8402c", "#5b2a34"][min(5, int(lag * 6.5))]
        y = rnd.uniform(-1, 1) * (3 + 6 * lag)
        flame.append(f'<g class="fl" style="animation-delay:{.04 + lag * .85 - LOOP:.3f}s"><text x="-31" y="{y + 2.5:.1f}" '
                     f'font-size="{8.5 - 3 * lag:.1f}" font-weight="700" fill="{color}" opacity="{1 - .75 * lag:.2f}">'
                     f'{rnd.choice("01")}</text></g>')

    css.append(f"@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.fl{{display:none}}"
               f".ship{{transform:translate(90px,{mid:.1f}px)}}}}")
    s = "" if total == 1 else "s"
    caption = (f'<text class="W" x="{X0 - 4}" y="160" font-size="12.5" fill="#ffffff" font-weight="600">{total:,} contribution{s}'
               f'<tspan fill="#b9c2e8" font-weight="400"> in the last year</tspan></text>'
               f'<text class="W" x="{px(weeks - 1) + 4:.1f}" y="160" font-size="11.5" fill="#7f8ac0" text-anchor="end">'
               f'<tspan fill="#ffc65c" font-weight="700">1</tspan> = a day with contributions   '
               f'<tspan fill="#7f8ac0" font-weight="700">0</tspan> = a quiet day</text>')
    return {"/*STYLE*/": "".join(css), "<!--DAYS-->": "".join(out), "<!--FLAME-->": "".join(reversed(flame)),
            "<!--CAPTION-->": caption,
            "<!--TITLE-->": f"A rocket flying from Earth to Mars, collecting {total:,} contribution{s} from the last year"}


if __name__ == "__main__":
    user, target = sys.argv[1], Path(sys.argv[2])
    total, days = fetch(user)
    svg = Path(__file__).with_name("template.svg").read_text(encoding="utf-8")
    for key, value in draw(total, days).items():
        assert svg.count(key) == 1, key
        svg = svg.replace(key, value)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg, encoding="utf-8")
    print(f"{target}: {total} contributions, {sum(1 for d in days if d[1])} active days, {len(svg.encode()) // 1024} KB")
