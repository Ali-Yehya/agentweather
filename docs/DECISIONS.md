# Decisions

One entry per choice, written on the day it was made.

## Day 1, 1 January 2027

### 1. Add our own rules to the secret scan
- **Question:** are the default `gitleaks` rules enough for our four key types?
- **Options:** the default rules, or the default rules plus our own.
- **Choice:** add four rules in `.gitleaks.toml`.
- **Why:** we scanned eight random fake keys, two per service. The default rules caught five. They missed a bare Groq key, a bare Hopsworks key, and an OpenWeather key inside a web address, which is the most likely way for that key to leak. With our rules all eight are caught. A review then tried more formats: the OpenWeather and AQICN rules missed keys in notebooks, in commands and sometimes in nested settings. We widened both. In a test with 1,280 random fake keys (four key types, eight formats, 40 each), the first version caught every key in 20 of the 32 combinations and the final version in all 32, with no false alarms in our own history.
- **Cost:** a small file to maintain. A provider that changes its key format would need a new rule.
- **Changed on 2 January 2027:** the Hopsworks rule made way for two rules for the database: Neon passwords, and database addresses with a password in them. See issue 13.

### 2. Print the type of an error, never its text
- **Question:** how do we report a failed request without leaking a key?
- **Options:** print the error and remove keys from it, or never print the text.
- **Choice:** the service check prints only the error type or the HTTP status code. It also turns off the HTTP library's request log.
- **Why:** OpenWeather and AQICN take the key in the web address, and the library puts the full address in both its errors and its log.
- **Cost:** less detail when something fails. Day 2 adds proper key removal, so later code can show more.

### 3. Use Hopsworks client 5.2.5, and write Delta tables from Linux
- **Question:** which client version, and can it write Delta tables from the development laptop?
- **Options:** the newest client (5.3.2) or the one matching the server (5.2.5). For local writes: Hudi from Windows, or Delta through WSL.
- **Choice:** pin `hopsworks[python]==5.2.5`, keep Delta, and run anything that writes to the Feature Store on GitHub or in WSL.
- **Why:** the hosted cluster reports version 5.2.5, and the client expects the same major and minor version. The package that writes Delta directly, `hops-deltalake`, has builds for Linux and Apple Silicon only. Without it the client falls back to a route that starts a Spark job, which is slow.
- **Cost:** two Python environments on the laptop. The scheduled jobs are not affected, because GitHub runners are Linux.
- **Still open:** direct Delta writes from outside need Hopsworks to expose its storage servers to the internet. We could not confirm that without an account. The service check tests it. If it fails, the alternative is the Kafka and Spark route.
- **Replaced on 2 January 2027** by decision 15. We no longer use Hopsworks.

### 4. Use the University of Karachi station as the AQICN check, and keep its data out of the repo
- **Question:** which live station, and what are we allowed to do with its readings?
- **Options:** the US Consulate station, the University of Karachi station (A401143), or another community sensor.
- **Choice:** A401143. Readings go to the Feature Store only. Recorded test responses for AQICN are written by hand, not copied from the service.
- **Why:** the consulate station stopped on 4 March 2025. A401143 was reporting on 1 January 2027. AQICN's terms don't allow cached or archived data to be redistributed, ask for credit to the project and the station's owner, and ask for notice by email before public non-profit use.
- **In practice:** the service check says that a reading exists and how old it is, but not its value, because our logs are public.
- **Cost:** no public file of real sensor readings. Several nearby sensors have stopped in recent weeks, so this one may stop too. Forecasts don't depend on it.

### 5. Use a patched `fsspec` against the Hopsworks limit
- **Question:** the dependency audit found CVE-2026-104851 in `fsspec` 2025.10.0. What do we do about it?
- **Options:** ignore the finding with a reason, or override the version limit that Hopsworks sets.
- **Choice:** override it in `pyproject.toml`, so that `fsspec` 2026.6.0 or later is installed.
- **Why:** the flaw lets a crafted file run code. We never open that kind of file, but a fix is better than an exception. The Hopsworks client uses `fsspec` in one place, which runs only inside its own cluster.
- **Cost:** a combination that Hopsworks has not tested. The override should go when Hopsworks raises its limit.
- **Replaced on 2 January 2027** by decision 15. The override is gone together with Hopsworks.

### 6. Turn on the certificate check in the Hopsworks client
- **Question:** is the client's default connection safe for our key?
- **Options:** keep the default, or pass `hostname_verification=True`.
- **Choice:** turn it on.
- **Why:** the default is off, and the client then accepts any certificate. In a test with a fake key, it sent the key to a server with a made-up name. With the check on, it refused to connect.
- **Cost:** none found. The real server has a normal public certificate.
- **Replaced on 2 January 2027** by decision 15. The database connection checks the certificate too.

### 7. Limits we plan around
These are published figures, read on 1 January 2027. On 2 January 2027 our own Groq account reported the same 100 requests a day and 8,000 tokens a minute.

| Service | Published limit | Note |
|---|---|---|
| Groq, free plan | 10 requests a minute, 100 a day, 8,000 tokens a minute and 200,000 a day, for each of `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` | Older guides say 1,000 a day. The Qwen model is a preview and can be withdrawn at short notice |
| Neon, free plan | 1 GB of storage, and 100 compute hours and 5 GB of downloads a month | Read on 2 January 2027. Using up the compute or the downloads stops the database until the next month. No data is deleted. It sleeps after 5 idle minutes and wakes by itself |
| OpenWeather, free plan | 60 calls a minute, 1,000,000 a month | Hourly weather history is not included. Pollution history is |
| Open-Meteo | 600 calls a minute, 5,000 an hour, 10,000 a day, 300,000 a month | Long date ranges count as more than one call, which matters for the backfill on Day 4 |

## Day 2, done on 1 January 2027

### 8. Where each value comes from
- **Question:** several services offer the same value. Which one do we use?
- **Options:** the best source for each moment, or the same source for past and live data.
- **Choice:** the same source for both. Weather, AQI and UV come from Open-Meteo. Pollutants come from Open-Meteo and OpenWeather. UV always comes from Open-Meteo's air-quality service. OpenWeather's pollution comes from its history service in live runs too.
- **Why:** a model must see in real use what it saw in training. Past and live weather from Open-Meteo were identical for all 720 hours up to 12:00 UTC on 1 January 2027. Further back, wind speed is an exception: see issue 7. The two Open-Meteo services that offer UV differed by 0.59 on average in daytime and by up to 2.15, and only the air-quality one has hourly history.
- **Cost:** we depend on Open-Meteo. If it is down, a run has no AQI or UV at all, because one request covers all its hours.

### 9. Fill a gap by how long it has lasted so far
- **Question:** the plan says "gaps up to 3 hours: carry the last value forward" and "gaps of 4 to 24 hours: same hour on the previous day". Is a gap's length its full length, or its length so far?
- **Options:** look at the full gap, or judge each missing hour by how many hours came before it.
- **Choice:** the length so far. Hours 1 to 3 carry the last value forward, hours 4 to 24 use the day before, later hours stay missing.
- **Why:** a live run can't know how long a gap will last. Using the full length in the history would let later data change earlier rows, and live rows would differ from training rows. A test checks with random gaps that later data never changes an earlier row.
- **Cost:** in a long gap, the first three hours are carried forward, although the day before might be closer. A run also needs 24 extra hours at the start, which are fetched and then dropped.

### 10. Average the pollutants of both sources
- **Question:** how do two pollutant sources become one value?
- **Options:** pick one, or keep both and add their average.
- **Choice:** keep both and add the average. If one is missing, the average is the other one's value.
- **Why:** nothing is lost, and the models on Day 5 can show which version helps.
- **Cost:** if the two sources differ a lot, the average jumps when one is down. Measured on 2 January 2027: since April 2025, losing OpenWeather moves the average by 17% (O3) to 50% (NO2) in a typical hour.
- **Replaced on 2 January 2027** by decision 14.

### 11. One careful way to call a service
- **Question:** what may a request do?
- **Choice:** HTTPS only, no redirects, 20 seconds of silence at most, 60 seconds and 5 MB for a whole answer, no compressed answers, and three tries. Only timeouts, connection errors, "too many requests" and server errors are tried again. If a service asks us to wait more than 30 seconds, we give up.
- **Why:** the hourly job fetches the last 72 hours every time, so a run that gives up is repaired by the next one. Waiting for long would only use up the job's time.
- **Cost:** a service that is down for a few minutes costs that run its data. One case has no limit yet: headers that drip in very slowly. The hourly job gets its own time limit for that on Day 3.

### 12. Show error text again, after removing keys
- **Question:** decision 2 hides all error text. Is that still needed?
- **Choice:** show the service's own message, with keys removed first and then at most 200 characters. Show nothing else from the answer, because it could hold an AQICN reading. For network errors, still show only the type.
- **Why:** "unknown variable" is much easier to fix than "HTTP 400". Keys are removed from error messages, log lines, the error that stops a program, and saved test answers. Tests plant a fake key in each of them.
- **Cost:** the removal has to be right. It looks for our own keys and for the places in an address where a key stands.

### 13. Test answers: real ones where allowed
- **Question:** the tests need answers from each service. Where do they come from?
- **Choice:** real recorded answers for Open-Meteo and, since 2 January 2027, for OpenWeather. For AQICN, always hand-written.
- **Why:** AQICN's terms don't allow its data to be passed on, and this repo is public.
- **Cost:** tests for AQICN only prove that we read the documentation correctly. A real call on 2 January 2027 worked.

## 2 January 2027

### 14. Only Open-Meteo's pollutants go into the models
- **Question:** OpenWeather's pollutants change their meaning on 6 April 2025 (issue 11). Which pollutants may the models use?
- **Options:** keep the average of both sources, train only on data since April 2025, correct the older values, or use Open-Meteo's alone.
- **Choice:** Open-Meteo's alone. OpenWeather's values are still fetched and stored, in columns ending in `_openweather`, but they are never mixed in, never fill a gap and are never a model input. The average of decision 10 is gone. Agreed with the project owner.
- **Why:** with the average, the models would learn a change that never happened in the air. Training only on data since April 2025 would throw away more than half of the history. Correcting the older values needs a fixed relation between the two sources, and their correlation is only 0.34 to 0.52.
- **What OpenWeather is still for:** its current weather fills gaps in live data, and its pollutants are there for comparison.
- **Cost:** pollution has one source. If Open-Meteo is down, there is no second one to fall back on.

### 15. PostgreSQL on Neon in place of Hopsworks
- **Question:** the brief names "Feature Store (Hopsworks free tier)", but Hopsworks asks our account for a payment card (issue 12). Where do the features and the models live instead? The project owner agreed to any alternative, as long as it is documented.
- **What it has to do:** need no card, take hourly writes from GitHub without making duplicates, join features and targets by time, keep AQICN's readings private, and keep models with their versions, scores and a marker for the best one.
- **Options:**

  | Option | What we found |
  |---|---|
  | **PostgreSQL on Neon, for both** | No card and no end date, according to its price page. Passed every local test. One new account |
  | The same tables, with MLflow as the registry | Works in local tests, but adds 72 tables and dozens of packages. It loaded a swapped model file without complaint |
  | The same tables, with Feast on top | Feast can't write to PostgreSQL, so we would write that part anyway. Its join took about 100 seconds where plain SQL took under 2 |
  | Hopsable, a card-free way into Hopsworks by the same company | Real Hopsworks, but nothing public says that our code can reach it from outside. It has no read-only key for one account |
  | Supabase | Also PostgreSQL. No clear statement about a card, and it pauses after a week without use. This is our spare |
  | Files in a private GitHub repo | No new account, but no keys and no safe updates, so hardly a feature store |
  | Databricks, BigQuery, MotherDuck, DagsHub | The feature store works only inside Databricks. BigQuery's free tables expire after 60 days. MotherDuck's free plan has no read-only key. DagsHub takes no new users |

- **Choice:** plain PostgreSQL tables on Neon. The feature store is a set of tables keyed by city and hour. The model registry is one table with each model's version, scores, file and SHA-256. Both are small and our own, and we say so: this is not a feature store product.
- **Why:** it does what we need with the fewest parts. In local tests, 40,000 rows of 60 columns were stored in about 2 seconds, and writing the same 72 hours twice left no duplicates. The join showed no value from the future, and a read-only login was refused the sensor table. It also works from Windows, which the fast Hopsworks route did not.
- **Cost:** the brief's product is missing, so the report has to explain why. We write and test a few functions that Hopsworks would have given us. The monthly limits are real: loading every model from the database each hour would use more than the 5 GB of downloads.
- **Still open:** everything above was tested on local PostgreSQL servers and not on Neon. The service check tests the real one as soon as the account exists. If Neon asks for a card after all, the same code works with another PostgreSQL provider.

### 16. Test the database code against a real PostgreSQL
- **Question:** tests may not call live services. What stands in for the database?
- **Options:** a made-up stand-in in Python, a PostgreSQL service on GitHub only, or a real PostgreSQL that the tests start themselves.
- **Choice:** the tests start a real PostgreSQL with the `pixeltable-pgserver` package, and delete it afterwards.
- **Why:** a stand-in only repeats what we believe, and that has hidden a mistake before (issue 6). The package works on Windows and Linux without an installation.
- **Cost:** the first database test takes a few seconds longer. The test server is version 16, which is older than Neon's.
