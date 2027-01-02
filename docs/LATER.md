# Ideas for later

- Day 6: log "checked, no alert" as well, because the brief says every agent decision is logged.
- Day 9: say in the report that the 24-hour cooldown limits the brief's "retrain on drift" rule.
- Day 3: remove repeated rows before the first write to a table. Hopsworks merges repeats only from the second write on.
- Day 6: Hopsworks matches rows on the key and the event time together. So the event time of `forecast_ledger` must be the target time. With the issue time, a repeated run would add duplicates.
- Day 6, before the page is public: email the AQICN team about public use (only the repo owner can do this). Credit the World Air Quality Index Project and the station's owner, and say that the readings are unverified.
- Day 6: check the link to the Pakistan Meteorological Department again. Its site answered "503 Service Unavailable" on 1 January 2027.
- Day 8: keep prompt plus answer under 8,000 tokens per Groq call. A "Request too large" error needs a shorter request, not a retry. Turn off the Groq library's own hidden retries, so that every attempt is logged and counted.
- Day 10: a Hopsworks key can't be made read-only through its scopes, so the dashboard's safety has to come from its own code and the fewest scopes that work.
- Day 3: when a source is down, a run has empty columns for all 72 hours. Don't let those replace good stored rows. Take the missing source's last 96 hours from `raw_observations`, or leave its stored columns alone. Store OpenWeather's current reading as well, so that later runs still have it.
- Day 3: give the hourly job a `timeout-minutes` value, because response headers that drip in slowly have no time limit of their own.
- Day 4: wind speed before 12 November 2024 is about 60% too high for today's data (issue 7). Train wind on later data only, or rescale the older part, and show the step in the EDA. Check AQI, UV and Open-Meteo's pollutants for a similar step, because they have no long reference record. OpenWeather's pollutants do have one, on 6 April 2025 (issue 11).
- Day 4: don't use values marked `_from_openweather` as targets. They are one reading at one moment, not the hour's value.
- Day 3: Open-Meteo still corrects recent pollutant values. CO for six hours on 1 January rose by 1% to 3% within a day, and nothing else changed. Writing the last 72 hours again on every run picks this up.
- Day 6: show "Weather data provided by OpenWeather" with a link on the public page, next to the Open-Meteo credit. Its free plan requires it.
