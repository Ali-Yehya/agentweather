# Progress

Deadline: 11 January 2027, 11:59 PM (Asia/Karachi). A day is ticked only when its whole "Done when" list passes.

## Week 1
- [ ] **Day 1, Fri 1 Jan:** setup and service check
  - Built: project skeleton, settings, CI with five required checks, secret scan, service check, first README and report.
  - Left: the service check with real keys, on the laptop (in WSL) and on GitHub. Then write its timings, the Groq limits and the Groq models in `docs/DECISIONS.md`.
  - Left: screenshots of the passing service check and of the Hopsworks project.
- [x] **Day 2, Sat 2 Jan:** fetch, fuse, impute (done on 1 Jan, one day early)
  - Built: clients for Open-Meteo, OpenWeather and AQICN, checks for impossible values, joining into one row per hour, filling gaps, and one command that prints the last 72 hours.
  - Built: key removal for logs, errors and saved answers. 288 tests in total.
  - Left: the first real calls to OpenWeather and AQICN, once the keys are set up. Record OpenWeather's answers for the tests, compare its pollutants with Open-Meteo's, and take the picture of the 72 hours again.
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
