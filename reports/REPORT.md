# AgentWeather: project report

10Pearls SHINE Internship, Cohort 10. This report grows every day of the build, from 1 to 11 January 2027. Section numbers are fixed from the start, so a missing number is a part that has not been built yet.

## 1. Introduction

### Goal
AgentWeather forecasts six weather and air-quality metrics for the next 24 hours, for one city, without anyone running it by hand. On top of the forecasts sits a small team of software agents. They publish the forecast, warn people about hazards, write a short news-style weather report, and watch for signs that the models are going out of date.

The six metrics are the Air Quality Index (AQI), temperature, precipitation (amount and chance of rain), humidity, UV index, and wind (speed and direction). Two of them need two numbers each, so the system produces eight outputs.

### City
The city is Karachi, Pakistan (24.8607 N, 67.0011 E). It is a useful test for three reasons. Its air is often unhealthy, so an AQI forecast matters to the people who live there. Its rain falls mostly in a short monsoon season, which makes rain hard to predict and easy to score wrongly. And it has little official air-quality monitoring: the US Consulate station has sent nothing to AQICN since 4 March 2025.

### Tools and why
| Tool | Used for | Why |
|---|---|---|
| Python 3.12, `uv` | All code | Every library we need supports it, and the lockfile gives the same versions on every machine |
| Open-Meteo | Weather and air-quality data, past and live | No key, and the same variables for past and live data |
| OpenWeather | Pollutant concentrations, and filling gaps in live weather | Required by the internship, with pollution history from November 2020 |
| AQICN | A check against a real sensor in Karachi | Required by the internship. It has no history, so it can't train a model |
| Hopsworks | Feature Store and Model Registry | Required by the brief, with a free plan |
| scikit-learn, PyTorch, SARIMAX or Prophet | Models from three families | The brief asks for classical, deep learning and statistical models |
| LangGraph | The four agents | Required by the brief. One graph with one shared state |
| Groq | Wording of alerts and reports | A free API with open models |
| GitHub Actions | Tests, and the hourly and daily jobs | Free for public repos |
| Streamlit Community Cloud | The public dashboard | Free, and connects directly to the repo |

## 10. Testing

Tests run on every pull request and never call a live API. Anything that could silently corrupt results gets its test before its code.

**Day 1** covers two things: settings load correctly, and a missing or failing key never shows up in any output. The second matters because OpenWeather and AQICN take their key in the web address, and the HTTP library prints the full address in its error messages.

### Breaking it on purpose
A test that has never failed proves little. For the checks that matter most, the code was broken on purpose in a throwaway copy to confirm that a test notices.

| Day | What was broken | Test that failed |
|---|---|---|
| 1 | Turned the HTTP library's request log back on, which prints web addresses with keys | `test_a_successful_request_never_logs_the_key` |
| 1 | Printed the full text of a network error | `test_a_failed_request_never_prints_the_key` |
| 1 | Printed the full text of an unexpected error | `test_an_unexpected_error_shows_its_type_but_not_its_text` |

## 11. Security and guardrails

The repo, its workflow logs and the dashboard are public, so the rule is to assume that strangers read everything.

| What could go wrong | What stops it |
|---|---|
| A key is committed | `gitleaks` checks every commit before it is made, and CI checks the full history. GitHub also blocks pushes that contain keys it recognises |
| A key appears in a log or error message | Our scripts print the type of an error or its status code, never its text |
| A library has a known vulnerability | `pip-audit` checks the locked versions in CI, and Dependabot opens an update |
| Our own code or workflows have a weakness | CodeQL and the `ruff` security rules |
| A GitHub Action is changed by an attacker | Every action is pinned to an exact commit |
| A workflow is misused | Workflows can only read the code unless a job needs more, and pull requests from forks get no secrets |

**The default secret scan was not enough.** We tested `gitleaks` with eight random fake keys: each of our four key types, once in a settings file and once in the kind of text it would leak through. The default rules caught five. They missed a bare Groq key, a bare Hopsworks key, and an OpenWeather key inside a web address. Four extra rules in `.gitleaks.toml` now catch all eight.

## 14. Known risks and limits

These are problems we expect but may not meet. If one really happens, it is also written up in section 13.

| Expected problem | Likely effect | How the design handles it | Status |
|---|---|---|---|
| Groq's daily limit runs out | No new LLM text that day | Few calls, a daily cap, a second model, then templates | Not seen |
| The LLM invents numbers | A wrong warning or report | Every number is checked against the input data | Not seen |
| GitHub runs the hourly job late or skips it | Missing hours | Each run fetches the last 72 hours again | Not seen |
| Hopsworks writes are slow, or the 100-model limit is reached | Slow jobs, or models that can't be saved | Delta tables, and only promoted models are registered | Not seen |
| The AQICN station goes offline | No real-sensor check | It is only a check, so forecasts don't depend on it | Not seen |
| Our air-quality data is a model estimate that differs from real sensors | AQI forecasts can differ from what people measure | Compared with AQICN and stated openly | Not seen |
| Live data doesn't match the backfill | Models see something they were not trained on | Same sources and code for both, with an overlap check | Not seen |
| Little or no winter rain, so R² is undefined | No meaningful rain score | Extra rain scores, and validation that includes a rainy season | Not seen |
| Changing seasons look like drift | False drift alarms | Compared with the same time of year | Not seen |
| Drift keeps starting new training runs | Wasted runs | 24-hour cooldown | Not seen |
| Only a few days of live forecasts by the deadline | Weak evidence on live quality | Replayed history is used as well, and kept separate | Not seen |
| An API key leaks through a log or error message | Someone else uses our quota | Keys removed from all output, secret scans, and keys replaced if exposed | Not seen |
| People treat the page as official warnings | Someone relies on it for safety | A notice on every page that links to the national weather service | Not seen |
| The dashboard sleeps or runs out of memory | The page is slow or down | Small app, cached reads, a clear loading message | Not seen |
| After submission, schedules stop after 60 days without repo activity, free tiers change and models age | The live system slowly stops | Listed here as a limit, with what to do about each | Not seen |
