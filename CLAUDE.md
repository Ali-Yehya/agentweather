# AgentWeather: notes for Claude Code

Forecasts AQI, temperature, precipitation, humidity, UV and wind for Karachi, 24 hours ahead.
Hourly pipeline, daily training, four LangGraph agents, a public dashboard and a report.
10Pearls SHINE internship, Cohort 10. **Due 11 January 2027, 11:59 PM. Aim for 6 PM.**

The full approved design is `AGENTWEATHER_PROMPT.md` in the repo root. It is kept local and is not
in git. Read it and `docs/DECISIONS.md` at the start of every session. Where they differ, the newer
decision wins. The brief (`docs/brief/`, also local) wins over the design.

## Pacing (section 2 of the design)
1. One day per session. Today's day is the first unticked one in `docs/PROGRESS.md`.
2. Run `date` first and compare it with the schedule. Ahead: say so and stop, unless told to go on.
   Behind: say by how much. Never more than two days of work on one date.
3. No working ahead: no code, stubs or placeholder files for a later day. Ideas go in `docs/LATER.md`.
4. Plan in at most eight lines, get a go-ahead, then build the whole day.
5. One branch and one pull request per day, like `day-03-feature-store`.
6. Commit and push each small working piece to the day's branch. **Merging to `main` needs a yes.**
   Never change commit dates. Never force-push. Merge commits only.
7. Settled decisions stay settled, unless there is evidence of a real problem.
8. If a day runs over, stop at a working point and write what is left in `docs/PROGRESS.md`.
9. From Day 6, `main` must always be good enough to submit.

## Commands
```
uv sync                                 install from the lockfile
uv run pre-commit install               secret scan and lint before each commit
uv run pytest                           fast tests
uv run ruff check . && uv run ruff format --check .
uv run python scripts/check_services.py one real call to each service
uv run python -m agentweather.pipeline.ingest   last 72 fused hours, stores nothing
uv run python scripts/capture_terminal.py NAME.png COMMAND...   real output as a report image
```
Feature Store writes need Linux. On the laptop, run them in WSL from this folder:
`export UV_PROJECT_ENVIRONMENT=~/.venvs/agentweather && ~/.local/bin/uv run COMMAND`

## Standards
- Network code stays apart from logic. Logic is pure functions with tests.
- Write the test first for time alignment, target shifting, splits, leakage, promotion, hazard rules.
- Tests never call live APIs. Never delete, skip or loosen a failing test.
- Secrets live in `.env` and GitHub Actions secrets. Never print, commit or ask for them in chat.
- Third-party actions are pinned to a commit. Workflows get the lowest permissions they need.
- Store times in UTC. Use Asia/Karachi only for hour-of-day features and display.
- Simple code the author can explain to a mentor. No extra abstraction layers.
- Commit messages: `feat|fix|test|docs|data|ci|chore: what changed`.

## Every day also includes
Its rows in the section 7 tables of the design: **tests, security, guardrails, report, screenshots**.

## End of the day (section 10 of the design)
1. Run the linter, all tests and the security checks. Show the real output.
2. Go through "Done when" with evidence. If something fails, say so and leave the day unticked.
3. From Day 4, check that the scheduled jobs since last session succeeded.
4. Update `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/ISSUES.md` and the known risks.
5. Update `reports/REPORT.md` and screenshots. Show the new text. Push, write the pull request
   description from what was done, and mark it ready.
6. Give three questions a mentor might ask, with short answers.
7. Say what tomorrow covers and what is needed first. Then stop.
