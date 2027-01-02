# AgentWeather

AgentWeather forecasts air quality (AQI), temperature, rain, humidity, UV and wind for Karachi, 24 hours ahead. It refreshes itself every hour, and a small team of LangGraph agents turns the numbers into alerts and a news-style weather report. It is a 10Pearls SHINE internship project (Cohort 10).

**Status:** being built from 1 to 11 January 2027. See [progress](docs/PROGRESS.md) for what works today.

**Report:** [reports/REPORT.md](reports/REPORT.md)

> This is a student project, not an official warning service. For official warnings, see the [Pakistan Meteorological Department](https://www.pmd.gov.pk/).

## How it is designed to work

1. Every hour, a job fetches weather and pollution data and joins it into one row per hour.
2. Gaps are filled by fixed rules, features are computed, and everything is stored in a PostgreSQL database on Neon.
3. Every day, models from three families are trained. A new one is used only if it scores better.
4. Every hour, the Forecast Agent predicts the next 24 hours and logs every forecast.
5. The Alert and Weather Report agents put the results into words. Fixed rules decide, the LLM only writes.
6. The Drift Agent compares live data and errors with what is normal, and can start extra training.

```mermaid
flowchart LR
    A[Weather and pollution APIs] --> B[Hourly features]
    B --> C[(PostgreSQL: Feature Store and Model Registry)]
    C <--> D[Daily training]
    C <--> E[Forecast Agent]
    E --> F[Alert Agent] --> G[Weather Report Agent]
    C --> H[Drift Agent]
    H -. retrain .-> D
    C --> I[Dashboard]
```

## Tools

Python 3.12, scikit-learn, PyTorch, PostgreSQL on [Neon](https://neon.com/), LangGraph, Groq, GitHub Actions and Streamlit. Data comes from [Open-Meteo](https://open-meteo.com/), [OpenWeather](https://openweathermap.org/) and [AQICN](https://aqicn.org/).

## Set up

You need [uv](https://docs.astral.sh/uv/) and free accounts at OpenWeather, AQICN, Groq and Neon. The brief names Hopsworks, and [decision 15](docs/DECISIONS.md) explains why we use Neon.

```
git clone https://github.com/Ali-Yehya/agentweather.git
cd agentweather
uv sync
cp .env.example .env        # then fill in your keys
uv run pytest
uv run python scripts/check_services.py
```

To see the last 72 hours for Karachi, joined from all sources:

```
uv run python -m agentweather.pipeline.ingest
```

This works without any key, and then uses Open-Meteo only. To contribute, also run `uv run pre-commit install`. The first run builds the secret scanner and can take several minutes.

## Layout

| Folder | Holds |
|---|---|
| `src/agentweather/` | The package |
| `config/` | City settings |
| `scripts/` | One-off commands, such as the service check |
| `tests/` | Tests, which never call live APIs |
| `reports/` | The report and its figures |
| `docs/` | Progress, decisions and issues |

Security policy: [SECURITY.md](SECURITY.md)
