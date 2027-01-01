# Decisions

One entry per choice, written on the day it was made.

## Day 1, 1 January 2027

### 1. Add our own rules to the secret scan
- **Question:** are the default `gitleaks` rules enough for our four key types?
- **Options:** the default rules, or the default rules plus our own.
- **Choice:** add four rules in `.gitleaks.toml`.
- **Why:** we scanned eight random fake keys, two per service. The default rules caught five. They missed a bare Groq key, a bare Hopsworks key, and an OpenWeather key inside a web address, which is the most likely way for that key to leak. With our rules all eight are caught.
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

### 4. Use the University of Karachi station as the AQICN check, and keep its data out of the repo
- **Question:** which live station, and what are we allowed to do with its readings?
- **Options:** the US Consulate station, the University of Karachi station (A401143), or another community sensor.
- **Choice:** A401143. Readings go to the Feature Store only. Recorded test responses for AQICN are written by hand, not copied from the service.
- **Why:** the consulate station stopped on 4 March 2025. A401143 was reporting on 1 January 2027. AQICN's terms don't allow cached or archived data to be redistributed, ask for credit to the project and the station's owner, and ask for notice by email before public non-profit use.
- **Cost:** no public file of real sensor readings. Several nearby sensors have stopped in recent weeks, so this one may stop too. Forecasts don't depend on it.
