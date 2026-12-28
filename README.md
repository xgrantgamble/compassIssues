# compass-issues

Static host for Compass MLB newsletter editions.

Deployed as a standalone Railway service. HTML files are pushed here nightly by the `compass` pipeline repo via GitHub Actions.

## Structure

```
compass-issues/
├── server.py           # Flask app — serves editions by date
├── railway.toml        # Railway deploy config
├── requirements.txt
└── compass_issues/     # Newsletter HTML files (auto-populated by pipeline)
    └── compass_YYYY-MM-DD.html
```

## Routes

- `/` — Home page, one tile per sport
- `/mlb`, `/nfl`, `/nba`, `/nhl` — Current season's archive and stat tracker link
- `/latest`, `/{YYYY-MM-DD}` — MLB latest and specific edition
- `/nfl/latest`, `/nfl/{season}-week-{n}` — NFL editions
- `/nba/latest`, `/nba/{YYYY-MM-DD}` (same for `nhl`) — Daily editions

## Seasons

A sport page shows only the newest season that has an issue. MLB starts a season
at its first issue with game recaps, NFL uses the season in the filename, and
NBA and NHL seasons run from September to August. Old issues stay in their
folders and their links keep working.

## Deployment

Railway auto-deploys on push to `main`. The pipeline repo (`compass`) pushes new HTML here after each nightly run.
