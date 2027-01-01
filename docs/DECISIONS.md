# Decisions

One entry per choice, written on the day it was made.

## Day 1, 1 January 2027

### 1. Add our own rules to the secret scan
- **Question:** are the default `gitleaks` rules enough for our four key types?
- **Options:** the default rules, or the default rules plus our own.
- **Choice:** add four rules in `.gitleaks.toml`.
- **Why:** we scanned eight random fake keys, two per service. The default rules caught five. They missed a bare Groq key, a bare Hopsworks key, and an OpenWeather key inside a web address, which is the most likely way for that key to leak. With our rules all eight are caught. A review then tried more formats: the OpenWeather and AQICN rules missed keys in notebooks, in commands and sometimes in nested settings. We widened both. In a test with 1,280 random fake keys (four key types, eight formats, 40 each), the first version caught every key in 20 of the 32 combinations and the final version in all 32, with no false alarms in our own history.
- **Cost:** a small file to maintain. A provider that changes its key format would need a new rule.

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

### 6. Turn on the certificate check in the Hopsworks client
- **Question:** is the client's default connection safe for our key?
- **Options:** keep the default, or pass `hostname_verification=True`.
- **Choice:** turn it on.
- **Why:** the default is off, and the client then accepts any certificate. In a test with a fake key, it sent the key to a server with a made-up name. With the check on, it refused to connect.
- **Cost:** none found. The real server has a normal public certificate.

### 7. Limits we plan around
These are published figures, read on 1 January 2027. The ones for our own accounts are added when the service check runs with real keys.

| Service | Published limit | Note |
|---|---|---|
| Groq, free plan | 10 requests a minute, 100 a day, 8,000 tokens a minute and 200,000 a day, for each of `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` | Older guides say 1,000 a day. The Qwen model is a preview and can be withdrawn at short notice |
| Hopsworks, free plan | One project, "capped capacity" | The older figures (50 GB offline storage, a limit on models) are no longer published, so we keep the plan's careful use of storage and models. The free plan has also left the main pricing page since October 2026, though the sign-up page still offers it |
| OpenWeather, free plan | 60 calls a minute, 1,000,000 a month | Hourly weather history is not included. Pollution history is |
| Open-Meteo | 600 calls a minute, 5,000 an hour, 10,000 a day, 300,000 a month | Long date ranges count as more than one call, which matters for the backfill on Day 4 |
