"""
server.py
Serves static Compass newsletter HTML editions.
Deployed as a standalone Railway service from the compassIssues repo.

/ is a home page with one tile per sport. Each sport page lists only the newest
season that has an issue, so a new season replaces the old one on its own. Old
issue files are never removed and their links keep working.
"""

import calendar
import os
import re
from functools import lru_cache

from flask import Flask, send_from_directory, render_template, redirect, abort

app = Flask(__name__)

ROOT = os.path.dirname(os.path.abspath(__file__))
ISSUES_DIR = os.path.join(ROOT, "compass_issues")   # MLB
NFL_DIR = os.path.join(ROOT, "nfl_issues")

# Each sport keeps its own folder so one sport's /latest never sees another's files.
SPORTS = {
    "mlb": {"name": "MLB", "tracker": "https://mlb.up.railway.app/"},
    "nfl": {"name": "NFL", "tracker": "https://tracker-web-production-140c6150.up.railway.app/nfl"},
    "nba": {"name": "NBA", "tracker": "https://tracker-web-production-140c6150.up.railway.app/nba"},
    "nhl": {"name": "NHL", "tracker": "https://tracker-web-production-140c6150.up.railway.app/nhl"},
}

# NBA and NHL seasons span two years. Issues from this month on belong to the next one.
SPLIT_SEASON_START = 9

NFL_REGULAR_WEEKS = 18
NFL_PLAYOFFS = {19: "Wild Card", 20: "Divisional", 21: "Conference", 22: "Super Bowl"}

MLB_FILE = re.compile(r"^compass_(\d{4}-\d{2}-\d{2})\.html$")
NFL_FILE = re.compile(r"^compass_nfl_(\d{4})_week(\d{2})\.html$")
MATCHUP = re.compile(r">\s*@\s*<")   # "AWAY @ HOME" in a game recap, in every MLB template


# ── Finding issues ────────────────────────────────────────────
def matches(folder, pattern):
    if not os.path.exists(folder):
        return []
    return [m for f in os.listdir(folder) if (m := pattern.match(f))]


def mlb_dates():
    """['2026-03-27', ...] newest first."""
    return sorted((m[1] for m in matches(ISSUES_DIR, MLB_FILE)), reverse=True)


def daily_dates(sport):
    """['2026-12-27', ...] newest first."""
    pattern = re.compile(rf"^compass_{sport}_(\d{{4}}-\d{{2}}-\d{{2}})\.html$")
    return sorted((m[1] for m in matches(os.path.join(ROOT, f"{sport}_issues"), pattern)), reverse=True)


def nfl_weeks():
    """[(2026, 16), ...] newest first."""
    return sorted(((int(m[1]), int(m[2])) for m in matches(NFL_DIR, NFL_FILE)), reverse=True)


# ── Seasons ───────────────────────────────────────────────────
@lru_cache(maxsize=None)
def has_games(path):
    """True if an MLB issue has at least one game recap. Offseason issues have none."""
    with open(path, encoding="utf-8") as f:
        recaps = f.read().partition('id="recaps"')[2].partition('id="rankings"')[0]
    return MATCHUP.search(recaps) is not None


def mlb_season(dates):
    """
    (year, dates) for the newest MLB season. MLB issues go out all winter, so a
    season starts with its first issue that has games, not on January 1. This
    also holds if Opening Day is delayed.
    """
    for year in sorted({d[:4] for d in dates}, reverse=True):
        for day in sorted(d for d in dates if d.startswith(year)):
            if has_games(os.path.join(ISSUES_DIR, f"compass_{day}.html")):
                return int(year), [d for d in dates if d >= day]
    return None, dates


def split_season(day):
    """First year of the NBA or NHL season that '2027-01-15' falls in."""
    year, month = int(day[:4]), int(day[5:7])
    return year if month >= SPLIT_SEASON_START else year - 1


def season_of(sport):
    """(label, issues) for the season on show. label is None with no issues."""
    if sport == "nfl":
        weeks = nfl_weeks()
        if not weeks:
            return None, []
        season = weeks[0][0]
        return f"{season} season", [w for s, w in weeks if s == season]
    if sport == "mlb":
        year, dates = mlb_season(mlb_dates())
        return (f"{year} season" if year else None), (dates if year else [])
    dates = daily_dates(sport)
    if not dates:
        return None, []
    start = split_season(dates[0])
    return (f"{start}–{(start + 1) % 100:02d} season",
            [d for d in dates if split_season(d) == start])


def month_calendars(dates, url_prefix):
    """One calendar per month that has an issue, newest month first."""
    links = {}
    for day in dates:
        year, month, number = map(int, day.split("-"))
        links.setdefault((year, month), {})[number] = url_prefix + day
    sunday_first = calendar.Calendar(firstweekday=calendar.SUNDAY)
    return [{"id": f"{year}-{month}", "year": year, "name": calendar.month_name[month],
             "weeks": sunday_first.monthdayscalendar(year, month), "links": found}
            for (year, month), found in sorted(links.items(), reverse=True)]


# ── Pages ─────────────────────────────────────────────────────
@app.route("/")
def home():
    return render_template("home.html", sports=[
        {"key": key, "name": sport["name"], "season_label": season_of(key)[0]}
        for key, sport in SPORTS.items()])


@app.route("/mlb", defaults={"sport": "mlb"})
@app.route("/nfl", defaults={"sport": "nfl"})
@app.route("/nba", defaults={"sport": "nba"})
@app.route("/nhl", defaults={"sport": "nhl"})
def sport_page(sport):
    label, issues = season_of(sport)
    page = {"name": SPORTS[sport]["name"], "tracker_url": SPORTS[sport]["tracker"],
            "season_label": label, "latest_url": None}
    if label:
        page["latest_url"] = "/latest" if sport == "mlb" else f"/{sport}/latest"

    if sport == "nfl":
        season = nfl_weeks()[0][0] if label else None

        def week(number, text):
            return text, f"/nfl/{season}-week-{number}" if number in issues else None

        rounds = [("Regular season", [week(n, f"Week {n}") for n in range(1, NFL_REGULAR_WEEKS + 1)]),
                  ("Playoffs", [week(n, text) for n, text in NFL_PLAYOFFS.items()])]
        return render_template("weeks.html", rounds=rounds, **page)

    prefix = "/" if sport == "mlb" else f"/{sport}/"
    return render_template("calendar.html", months=month_calendars(issues, prefix), **page)


# ── MLB editions (links already in sent emails) ───────────────
@app.route("/latest")
def latest():
    """Redirect to most recent edition."""
    dates = mlb_dates()
    if not dates:
        abort(404)
    return redirect(f"/{dates[0]}")


@app.route("/<date_str>")
def serve_edition(date_str):
    """Serve a newsletter edition by date."""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        abort(400)
    filename = f"compass_{date_str}.html"
    if not os.path.exists(os.path.join(ISSUES_DIR, filename)):
        return render_template("not_found.html", date=date_str), 404
    return send_from_directory(ISSUES_DIR, filename)


# ── NFL (weekly) ──────────────────────────────────────────────
@app.route("/nfl/latest")
def nfl_latest():
    weeks = nfl_weeks()
    if not weeks:
        abort(404)
    season, week = weeks[0]
    return redirect(f"/nfl/{season}-week-{week}")


@app.route("/nfl/<int:season>-week-<int:week>")
def nfl_edition(season, week):
    return send_from_directory(NFL_DIR, f"compass_nfl_{season}_week{week:02d}.html")


# ── NBA and NHL (daily) ───────────────────────────────────────
@app.route("/nba/latest", defaults={"sport": "nba"})
@app.route("/nhl/latest", defaults={"sport": "nhl"})
def daily_latest(sport):
    dates = daily_dates(sport)
    if not dates:
        abort(404)
    return redirect(f"/{sport}/{dates[0]}")


@app.route("/nba/<day>", defaults={"sport": "nba"})
@app.route("/nhl/<day>", defaults={"sport": "nhl"})
def daily_edition(sport, day):
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", day):
        abort(404)
    folder = os.path.join(ROOT, f"{sport}_issues")
    return send_from_directory(folder, f"compass_{sport}_{day}.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port)
