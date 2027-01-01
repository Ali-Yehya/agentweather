# Ideas for later

- Day 2: Open-Meteo's forecast and air-quality services give different UV values for the same hour, so take UV from one of them only.
- Day 6: log "checked, no alert" as well, because the brief says every agent decision is logged.
- Day 9: say in the report that the 24-hour cooldown limits the brief's "retrain on drift" rule.
- Day 3: remove repeated rows before the first write to a table. Hopsworks merges repeats only from the second write on.
- Day 6: Hopsworks matches rows on the key and the event time together. So the event time of `forecast_ledger` must be the target time. With the issue time, a repeated run would add duplicates.
- Day 6, before the page is public: email the AQICN team about public use (only the repo owner can do this). Credit the World Air Quality Index Project and the station's owner, and say that the readings are unverified.
- Day 6: check the link to the Pakistan Meteorological Department again. Its site answered "503 Service Unavailable" on 1 January 2027.
- Day 8: keep prompt plus answer under 8,000 tokens per Groq call. A "Request too large" error needs a shorter request, not a retry. Turn off the Groq library's own hidden retries, so that every attempt is logged and counted.
- Day 10: a Hopsworks key can't be made read-only through its scopes, so the dashboard's safety has to come from its own code and the fewest scopes that work.
