# Progress

Deadline: 11 January 2027, 11:59 PM (Asia/Karachi). A day is ticked only when its whole "Done when" list passes.

## Week 1
- [ ] **Day 1, Fri 1 Jan:** setup and service check
  - Built: project skeleton, settings, CI with five required checks, secret scan, service check, first README and report.
  - Changed on 2 Jan: Hopsworks asked for a payment card, so PostgreSQL on Neon takes its place (decision 15). Open-Meteo, OpenWeather, AQICN and Groq pass the service check with real keys.
  - Left: create the Neon account, then run the whole service check on the laptop and on GitHub, and write its timings in `docs/DECISIONS.md`.
  - Left: screenshots of the passing service check and of the Neon project.
- [x] **Day 2, Sat 2 Jan:** fetch, fuse, impute (done on 1 Jan, one day early)
  - Built: clients for Open-Meteo, OpenWeather and AQICN, checks for impossible values, joining into one row per hour, filling gaps, and one command that prints the last 72 hours.
  - Built: key removal for logs, errors and saved answers. 295 tests in total.
  - Done on 2 Jan with real keys: OpenWeather and AQICN answer as expected, the tests use OpenWeather's real answers, and its pollutants were compared with Open-Meteo's. They change their meaning in April 2025 (issue 11).
  - Decided on 2 Jan: only Open-Meteo's pollutants go into the models (decision 14).
- [ ] **Day 3, Sun 3 Jan:** features, Feature Store, hourly job live
- [ ] **Day 4, Mon 4 Jan:** backfill, targets, EDA
- [ ] **Day 5, Tue 5 Jan:** first models, registry, promotion gate
- [ ] **Day 6, Wed 6 Jan:** Forecast Agent live, daily training, bare dashboard, `v0.1.0`

## Week 2
- [ ] **Day 7, Thu 7 Jan:** SARIMAX or Prophet, LSTM, final comparison, SHAP
- [ ] **Day 8, Fri 8 Jan:** LLM client, Alert Agent, Weather Report Agent
- [ ] **Day 9, Sat 9 Jan:** Drift Agent, agent evaluation
- [ ] **Day 10, Sun 10 Jan:** full dashboard
- [ ] **Day 11, Mon 11 Jan:** finish README and report, full check, submit
