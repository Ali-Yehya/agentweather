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

## 3. Data

### Where it comes from

| Source | What we take | Past | Live | Key |
|---|---|---|---|---|
| Open-Meteo, weather | Temperature, humidity, rain, wind speed and direction, pressure, cloud cover | Yes, from its Historical Forecast service | Yes | No |
| Open-Meteo, air quality | US AQI, UV index, and six pollutants: PM2.5, PM10, NO2, O3, SO2 and CO | Since August 2022 | Yes | No |
| OpenWeather, pollution | The same six pollutants | Since November 2020 | Yes | Yes |
| OpenWeather, current weather | One reading of the weather now, used only to fill gaps | No | Yes | Yes |
| AQICN | One AQI reading from a real sensor at the University of Karachi | No | Yes | Yes |

One rule decides what a model may use: **a source must exist in both the past and the live data.** Otherwise a model trains on one thing and meets another in real use. That is why AQICN is only a check.

The two Open-Meteo weather services have different addresses, so we compared them. For the 720 hours up to 12:00 UTC on 1 January 2027, all seven variables had identical values in every hour.

**Wind is an exception further back.** From 12 November 2024 on, Open-Meteo's wind speed for Karachi is almost 40% lower than before: 10.7 km/h on average, down from 17.1. The real wind did not change like that. We compared it with ERA5, a long weather record made with one unchanged method. Until October 2024 our monthly wind was between 1.01 and 1.21 times the ERA5 value. From December 2024 it was between 0.60 and 0.75 times. Temperature, humidity, rain, pressure and cloud cover show no such step; wind direction was not compared. The day matches an update of the European weather model that Open-Meteo uses here. The step is measured, and the cause is our conclusion from the matching date. About half of the history since August 2022 is on the old scale, so the wind model can't simply be trained on all of it.

UV is offered by two Open-Meteo services, and they don't agree. Over the same 30 days they differed by 0.59 index points on average in daytime, and by up to 2.15. We always take it from the air-quality service, because that is the one with hourly history.

**OpenWeather's pollutants have a step too.** We compared them with Open-Meteo's for 37,560 hours since August 2022. From 6 April 2025 on, OpenWeather's NO2 almost disappears: its middle value was 14.7 µg/m³ in the year before and 0.09 in the year after. SO2 fell from 4.7 to 0.41 and CO from 501 to 109. Open-Meteo's values for the same pollutants did not fall, so the air did not change like that. The cause is not known, but a change in OpenWeather's own model is likely. Even before the step, the two sources agreed only loosely. Over the whole period, the correlation is between 0.34 and 0.52, depending on the pollutant. OpenWeather's history also has 34 gaps of one to five days, and one day that is a copy of an earlier one. So only Open-Meteo's pollutants go into the models. OpenWeather's are stored next to them for comparison, but never mixed in.

### Limits to keep in mind
- **Open-Meteo's values are model estimates, not measurements.** Its air-quality model works in steps of three hours on a grid of about 45 km, so it can't show differences between parts of the city.
- **OpenWeather's own index is not used.** It runs from 1 to 5 and can't be compared with the US AQI, which runs to 500. We take its pollutant concentrations only.
- **OpenWeather's pollutants are not one consistent record.** See below.

### One row per hour
Each source becomes a table with UTC times and with the unit in every column name, such as `wind_speed_kmh`. A change of unit by Open-Meteo is treated as an error, because a silent switch from km/h to m/s would look like a calm day. OpenWeather sends wind in m/s, so we convert it.

The tables are then joined into exactly one row for every hour:
- A reading belongs to the hour it was taken in. One from 10:40 goes to 10:00, because 11:00 has not happened yet.
- An hour that every source skipped is still a row, with missing values.
- If a source repeats an hour, the last value that is not missing counts.
- Each pollutant is taken from Open-Meteo. OpenWeather's value is kept in a column of its own and never fills a gap.
- OpenWeather's current weather fills a gap in Open-Meteo's weather, and the filled value is marked.

If a source is down, its columns are missing and the run continues with the others. Asking for hours in the future is refused, because there the services return their own forecasts.

![Terminal output: the last 72 hours for Karachi, one row per hour](screenshots/day-02-fused-72-hours.png)

*The last 72 hours for Karachi, printed by one command on 2 January 2027, with all five sources answering. The sensor's value is left out on purpose.*

### Impossible values
Before joining, each value is compared with the lowest and highest possible value for its column. Humidity of 140% or negative rain is set aside, counted in the log, and treated as missing. The limits are wide on purpose, so that a rare dust storm is not thrown away: PM10 may reach 5,000 µg/m³, and the highest value for Karachi since August 2022 is 643.

### Filling gaps
Gaps are filled from past values only, metric by metric, and every filled value is marked.

| Missing hour | Filled with |
|---|---|
| 1st to 3rd hour of a gap | The last real value before the gap |
| 4th to 24th hour | The real value from the same hour on the day before |
| From the 25th hour | Nothing. It stays missing |

The rule depends on how many hours have been missing **so far**, not on how long the gap turns out to be. A live run can't know that a gap will end in two hours. If the history were filled with that knowledge, the models would train on something that real use never offers. So the first three hours of a long gap are also carried forward. A filled value is never used to fill another one.

### What the real record looks like
We checked every hour from 5 August 2022 to 1 January 2027 from Open-Meteo: 38,641 hours of weather and the same number for air quality. No hour was missing or repeated. One value was impossible, an ozone reading of -1 on 5 August 2022, and the check caught it. OpenWeather's pollution history lacks 1,104 hours of the same period, always whole days, and holds four values of -9999, which the check also catches.

For Open-Meteo, filling gaps matters mostly for single missing hours in live data. It does not help when a whole service is down: one request covers all the hours of a run, so the earlier values are missing too. The service's columns then stay empty until it is back.

## 10. Testing

Tests run on every pull request and never call a live API. Anything that could silently corrupt results gets its test before its code.

**Day 1** has 52 tests. They cover four things:
- Settings load correctly, and an impossible or missing value gives an error that names the setting.
- A missing or failing key never shows up in any output. This matters because OpenWeather and AQICN take their key in the web address, and the HTTP library prints the full address in its error messages.
- The service check tells real failures from successes. For example, AQICN reports a bad token with a "success" status code, so the check reads the answer itself. It deletes its test table and test model even when a step fails, and says so if it can't.
- The tool that makes terminal images for this report refuses to save anything that shows a key.

![Terminal output: 52 tests passed](screenshots/day-01-tests.png)

*The test run on 1 January 2027. Coverage counts the package in `src/`, which holds only the settings code so far.*

**Day 2** brought the total to 294 tests. The new ones cover five things:
- Each service with a normal, empty and malformed answer, a timeout, and "too many requests". Open-Meteo's and OpenWeather's answers are real recordings. AQICN's are written by hand.
- Every column holds the right variable, in the right unit, for the right hour and the right city.
- Joining: missing hours, repeated hours, each source being down, and random mixes of gaps and repeats, which must always give one sorted row per hour.
- Filling gaps: each rule, and that later data never changes an earlier row. A live window must give the same values as the full history.
- Keys: a fake key is planted in addresses, error messages, log lines, crashes and saved answers, and must not come out.

![Terminal output: 294 tests passed](screenshots/day-02-tests.png)

*The full test run with coverage, 2 January 2027.*

A review of the Day 2 code by independent AI agents then reported 36 problems. A second agent tried to disprove each one, and 31 held up. Without repeats, that is 26. We fixed 24 of them in the code and the tests. The other two are limits that later days must handle: the change in wind, and empty columns while a service is down.

### Breaking it on purpose
A test that has never failed proves little. For the checks that matter most, the code was broken on purpose in a throwaway copy to confirm that a test notices.

| Day | What was broken | Test that failed |
|---|---|---|
| 1 | Turned the HTTP library's request log back on, which prints web addresses with keys | `test_a_successful_request_never_logs_the_key` |
| 1 | Printed the full text of a network error | `test_a_failed_request_never_prints_the_key` |
| 1 | Printed the full text of an unexpected error | `test_an_unexpected_error_shows_its_type_but_not_its_text` |
| 1 | Let the Hopsworks client print its link, which contains the project number | `test_project_link_printed_by_the_client_is_hidden` |
| 1 | Left the test table behind | `test_test_table_is_deleted_even_when_reading_breaks` and two others |
| 1 | Deleted a model that was never saved | `test_a_model_that_was_never_saved_is_not_deleted` |
| 1 | Turned off the check of the Hopsworks server's certificate | `test_hopsworks_login_checks_the_server_certificate` |
| 1 | Checked only a command's output for keys, and not the command itself | `test_nothing_is_printed_or_saved_when_a_key_would_show` |
| 2 | Filled gaps with the next value, which a live run can't know | `test_gaps_up_to_3_hours_carry_the_last_value_forward` and others |
| 2 | Joined the sources by position instead of by hour | `test_a_missing_hour_is_a_row_with_missing_values` and two others |
| 2 | Kept hours after the requested end, which are forecasts | `test_hours_outside_the_range_are_dropped_so_no_forecast_slips_in` |
| 2 | Used impossible values anyway | `test_an_impossible_value_becomes_missing_and_is_reported` |
| 2 | Swapped latitude and longitude | `test_the_request_names_our_city_the_right_service_and_every_variable` |
| 2 | Read humidity from the cloud cover values, which have the same unit | `test_every_weather_column_holds_its_own_variable` |
| 2 | Cut an error message short before removing keys, which can leave half a key | `test_a_key_is_hidden_even_where_a_long_message_is_cut` |
| 2 | Left out the key removal in the command | `test_the_command_prints_72_hours_and_hides_keys` |

On Day 2 we made 35 such breaks, and this table shows the most important ones. At first, some of them went unnoticed, such as the swapped latitude and longitude. We added the missing tests, and now all 35 are noticed.

## 11. Security and guardrails

The repo, its workflow logs and the dashboard are public, so the rule is to assume that strangers read everything.

| What could go wrong | What stops it |
|---|---|
| A key is committed | `gitleaks` checks every commit before it is made, and CI checks the full history. GitHub also blocks pushes that contain keys it recognises |
| A key appears in a log or error message | Keys are removed from every log line, error message and crash report. The text of network errors is never shown, because it can hold the full address |
| A key ends up in a recorded test answer | Answers are cleaned by the same function before they are saved |
| A data service sends something harmful or never finishes | HTTPS only, no redirects, 20 seconds of silence at most, 60 seconds and 5 MB for a whole answer, and no compressed answers, which can hide their size |
| A data service sends wrong values | Units, times and number types are checked before use, and impossible values are treated as missing, logged and counted |
| AQICN readings are published by accident | The command shows only that a reading arrived, and error messages never include data |
| A key is sent to a fake server | Every connection is encrypted and checks the server's certificate. The Hopsworks client does not check it by default, so we turn that on |
| A key ends up in a screenshot | The image tool compares the command and its output with our keys before it prints or saves anything |
| A library has a known vulnerability | `pip-audit` checks the locked versions in CI, and Dependabot opens an update |
| Our own code or workflows have a weakness | CodeQL and the `ruff` security rules |
| A GitHub Action is changed by an attacker | Every action is pinned to an exact commit |
| A workflow is misused | Workflows can only read the code unless a job needs more, and pull requests from forks get no secrets |

**The default secret scan was not enough.** We tested `gitleaks` with eight random fake keys: each of our four key types, once in a settings file and once in the kind of text it would leak through. The default rules caught five. They missed a bare Groq key, a bare Hopsworks key, and an OpenWeather key inside a web address. We added four rules of our own. A review then found that these still missed keys in notebooks and in commands, so we widened two of them. In a second test with 1,280 random fake keys, in eight formats for each of the four key types, the final rules caught every one.

![Terminal output: a commit is refused because it contains a key](screenshots/day-01-secret-scan-blocks-fake-key.png)

*A commit with a random fake OpenWeather key is refused, 1 January 2027. The scanner hides the key itself.*

**`main` is protected.** A change needs a pull request and five passing checks: tests, secret scan, dependency audit, and CodeQL for the code and for the workflows. This applies to the repo owner too.

![GitHub page: the CI run passed](screenshots/day-01-ci-green.png)

*The CI run for Day 1 on GitHub, 1 January 2027.*

## 12. Design decisions

Each decision is logged with its options and costs in [docs/DECISIONS.md](../docs/DECISIONS.md).

| Day | Decision | Main reason |
|---|---|---|
| 1 | Add four rules of our own to the secret scan | The default rules missed three of eight fake keys |
| 1 | Turn on the certificate check in the Hopsworks client | It is off by default, which would send our key to any server that answers |
| 1 | Print the type of an error, never its text | Error text can contain a key |
| 1 | Use Hopsworks client 5.2.5, and write Delta tables from Linux | It matches the server, and the fast Delta package has no Windows build |
| 1 | Use the University of Karachi station as the AQICN check, and keep its data out of the repo | It was reporting on 1 January 2027, and AQICN's terms don't allow its data to be passed on |
| 1 | Override the Hopsworks limit on `fsspec` | The version it allows has a known vulnerability |
| 2 | Take each value from the same source for past and live data | A model must see in real use what it saw in training |
| 2 | Fill a gap by how long it has lasted so far | A live run can't know how long a gap will last |
| 2 | Use only Open-Meteo's pollutants in the models, and store OpenWeather's next to them | OpenWeather's values change their meaning in April 2025. This replaces our first choice, the average of both |
| 2 | Give up on a service quickly | The next hourly run fetches the same hours again |
| 2 | Write AQICN test answers by hand | Its terms don't allow its data to be passed on |

**Delta tables from Linux.** Hopsworks can store a table in several formats. With Delta, the client writes straight to storage. With the others, it sends the rows to a queue and starts a Spark job to store them, which is too slow for an hourly job with little data. The package that writes Delta works on Linux but not on Windows, and development happens on a Windows laptop. We kept Delta, because the scheduled jobs run on Linux anyway, and use the Linux system built into Windows (WSL) for local writes. One thing is still unproven: the package installs and loads on Linux, but we have not made a real write yet. It works only if Hopsworks accepts direct connections to its storage from outside. If it doesn't, we use the slower queue and Spark route.

## 13. Issues we hit and how we fixed them

The full log, with what was tried, is in [docs/ISSUES.md](../docs/ISSUES.md).

| Day | What happened | Cause | Fix |
|---|---|---|---|
| 1 | The first commit took about seven minutes | The secret scanner is built from source the first time | Waited once. Later commits take seconds |
| 1 | The secret scan refused our own commit | A made-up key in a test looked real | Changed the made-up value instead of adding an exception |
| 1 | The Hopsworks client can't write Delta tables on Windows | No Windows build of the package exists | Write from WSL or GitHub. The package loads there, and a real write is still to be tested |
| 1 | The dependency audit found a vulnerable package | Hopsworks limits `fsspec` to old versions | Overrode the limit and checked that the client still loads |
| 1 | A review found that the Hopsworks login did not check the server's certificate | The client's default is off | Turned it on, before any real key was used |
| 1 | A test passed although the code was wrong | Our stand-in for the Hopsworks client behaved differently from the real one | Read the client's code, corrected the stand-in, then fixed the code |
| 2 | Wind speeds from before 12 November 2024 are about 60% higher than today's | The weather model behind Open-Meteo probably changed on 12 November 2024 | Found in review and measured. Days 4 and 5 must train the wind model with this in mind |
| 2 | A long error message could show most of a key | The message was cut short before the key was removed | Remove first, then cut. Found before any real key was used |
| 2 | One incomplete answer stopped the whole run | The code expected a list of times and got nothing | Every list is checked first, and the source then counts as down |
| 2 | OpenWeather's NO2, SO2 and CO drop sharply on 6 April 2025 | Not known. Probably a change in OpenWeather's own model | Found with the first real key and measured. Its pollutants are stored but kept out of the models |
| 2 | CodeQL blocked the pull request | It took a harmless comparison in a test for an unsafe address check | Made the test compare the exact list of services |

## 14. Known risks and limits

These are problems we expect but may not meet. If one really happens, it is also written up in section 13.

| Expected problem | Likely effect | How the design handles it | Status |
|---|---|---|---|
| Groq's daily limit runs out | No new LLM text that day | Few calls, a daily cap, a second model, then templates | Not seen |
| The LLM invents numbers | A wrong warning or report | Every number is checked against the input data | Not seen |
| GitHub runs the hourly job late or skips it | Missing hours | Each run fetches the last 72 hours again | Not seen |
| Hopsworks writes are slow, or its limit on stored models is reached (100 in older documents, no longer published) | Slow jobs, or models that can't be saved | Delta tables, and only promoted models are registered | Not seen |
| Hopsworks does not accept direct Delta writes from outside | Each write starts a slow Spark job | The service check tests this before the hourly job depends on it. The fallback is the queue and Spark route | Not seen, not yet tested |
| The AQICN station goes offline | No real-sensor check | It is only a check, so forecasts don't depend on it | Not seen |
| Our air-quality data is a model estimate that differs from real sensors | AQI forecasts can differ from what people measure | Compared with AQICN and stated openly | Not seen |
| Live data doesn't match the backfill | Models see something they were not trained on | Same sources and code for both, with an overlap check. A recent overlap can't show an old change, so the history itself is checked too | **Happened**, for wind speed before 12 November 2024 and for OpenWeather's pollutants before 6 April 2025. See section 13 |
| A data service is down for hours | Its columns are empty in every run until it is back, and would replace good stored values | The run continues with the other sources. Protecting stored values belongs to Day 3, when storing starts | Not seen |
| OpenWeather or AQICN answer differently from their documentation | Their values are missing until the code is corrected | The source counts as down, and the rest goes on. Both were called with real keys on 2 January 2027 and answered as documented | Not seen |
| Little or no winter rain, so R² is undefined | No meaningful rain score | Extra rain scores, and validation that includes a rainy season | Not seen |
| Changing seasons look like drift | False drift alarms | Compared with the same time of year | Not seen |
| Drift keeps starting new training runs | Wasted runs | 24-hour cooldown | Not seen |
| Only a few days of live forecasts by the deadline | Weak evidence on live quality | Replayed history is used as well, and kept separate | Not seen |
| An API key leaks through a log or error message | Someone else uses our quota | Keys removed from all output, secret scans, and keys replaced if exposed | Not seen |
| People treat the page as official warnings | Someone relies on it for safety | A notice on every page that links to the national weather service | Not seen |
| The dashboard sleeps or runs out of memory | The page is slow or down | Small app, cached reads, a clear loading message | Not seen |
| After submission, schedules stop after 60 days without repo activity, free tiers change and models age | The live system slowly stops | Turn the schedules back on in the Actions tab, compare the limits in `docs/DECISIONS.md` with each provider's page, and start the training workflow by hand | Not seen |

## Appendix A. More screenshots

### Day 1

![GitHub page: the CodeQL run passed](screenshots/day-01-codeql-green.png)

*CodeQL on the Python code and the workflows, 1 January 2027.*

![Terminal output: no known vulnerabilities](screenshots/day-01-dependency-audit.png)

*The dependency audit after the `fsspec` fix, 1 January 2027.*
