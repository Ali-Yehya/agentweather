# Issues

Only things that really happened, written when they happened.

## 1 January 2027

### 1. The first commit waited about seven minutes
- **What we saw:** the first commit after adding the pre-commit hook did not finish within two minutes.
- **Cause:** the official `gitleaks` hook has no ready-made program. The first time, pre-commit downloads the Go language and several hundred megabytes of source, then builds it.
- **What we tried:** checked the running processes and the size of the download folder. It was growing, so it was slow and not stuck.
- **Fix:** let it finish once. The README warns that the first run takes several minutes.
- **How we know it is fixed:** later commits go through in seconds, and the scan itself takes well under a second.

### 2. The secret scan blocked our own test
- **What we saw:** five commits in a row were refused with "Detect hardcoded secrets: Failed".
- **Cause:** a made-up key in `tests/test_check_services.py` looked too much like a real one.
- **Fix:** changed the made-up value to `not-a-real-key`. We did not add an exception, because an exception would also hide a real key in that file.
- **How we know it is fixed:** the scan passes, and commit `673af86` went through.

### 3. The Hopsworks client can't write Delta tables on Windows
- **What we saw:** after installing `hopsworks[python]` on Windows, no Delta package was present.
- **Cause:** the package list installs `hops-deltalake` only on Linux and Apple Silicon.
- **Fix:** run Feature Store writes in WSL (Ubuntu 24.04) or on GitHub. See decision 3.
- **How we know it is fixed:** partly. The Delta package installs and imports in WSL, and all tests pass there. A real write still needs an account.

### 4. Adding Hopsworks brought in a package with a known vulnerability
- **What we saw:** `pip-audit` reported `fsspec` 2025.10.0, PYSEC-2026-4217 (CVE-2026-104851), before the change was committed.
- **Cause:** Hopsworks 5.2.5 only allows `fsspec` below 2025.12, and the fix is in 2026.6.0. The newest Hopsworks client has the same limit.
- **Fix:** override the limit. See decision 5.
- **How we know it is fixed:** `pip-audit` reports no known vulnerabilities, the Hopsworks client still imports, and all tests pass.

### 5. The Hopsworks login did not check who it was talking to
- **What we saw:** a review of the day's code, before any real key was used, found that the login accepted any certificate.
- **Cause:** the client's default for `hostname_verification` is off. The warning it would print was hidden, because the service check hides the client's output.
- **Fix:** turned the check on. See decision 6.
- **How we know it is fixed:** with the check on, a login to a server with a false certificate fails and the server receives nothing. A test fails if the setting is removed.

### 6. A test passed although the code was wrong
- **What we saw:** the service check was meant to report a model that never appears in the registry, and its test passed. With the real client code it printed "unexpected AttributeError" and left the test model behind.
- **Cause:** our stand-in returned nothing in that case. The real 5.2.5 client crashes instead.
- **Fix:** made the stand-ins for the model and the table behave like the real client, watched the tests fail, then fixed the clean-up.
- **How we know it is fixed:** the corrected tests pass. The real registry still has to confirm it.

## 1 January 2027, Day 2 work

### 7. Wind speed means something else before 12 November 2024
- **What we saw:** a review compared Open-Meteo's past wind for Karachi with ERA5, a long record made with one unchanged method. We measured it again over 38,376 hours. Up to October 2024 our monthly wind is 1.01 to 1.21 times the ERA5 value. From December 2024 it is 0.60 to 0.75 times. Our average fell from 17.1 to 10.7 km/h, while ERA5 stayed at 15.7 and 15.9.
- **Cause:** probably the update of the European weather model (ECMWF) on 12 November 2024. The date matches, and Open-Meteo's default values for Karachi equal that model's values. Open-Meteo itself has not confirmed it to us.
- **What we ruled out:** a change in ERA5, because it stays in step with a third model. A short dip, because the lower level lasts to the end of 2026. Other variables, because temperature, humidity, rain, pressure and cloud cover show no step. Wind direction was not compared.
- **Fix:** none needed in the code that fetches data. The training data must deal with it on Days 4 and 5. Our own check of 720 recent hours could not have shown this.
- **How we know it is fixed:** it is not fixed yet. It is measured and listed in the known risks.

### 8. A cut-off error message could show most of a key
- **What we saw:** in a test with a fake key, an error message showed 31 of its 32 characters.
- **Cause:** the message was cut to 200 characters before keys were removed. Half a key is not recognised as a key.
- **Fix:** remove keys first, then cut, in one place for all sources. No real key had been used yet.
- **How we know it is fixed:** a test moves a fake key across the cut, one character at a time, and fails with the old order.

### 9. One incomplete answer stopped the whole run
- **What we saw:** an Open-Meteo answer without its list of times ended the program, although the other sources were fine.
- **Cause:** our tests damaged single times, but never removed the whole list.
- **Fix:** every list and every number is checked first. A bad answer now counts as "this source is down". A single value in place of a list, and true or false in place of a number, are refused too. Before, they passed as real data.
- **How we know it is fixed:** nine kinds of damage are tested for both Open-Meteo services.

### 10. CodeQL blocked the pull request because of a test
- **What we saw:** the CodeQL check failed with "incomplete URL substring sanitization", rated high.
- **Cause:** a false alarm. The test asked whether an address is in a list, which looks like an unsafe way to check an address.
- **Fix:** the test now compares the exact set of services. That is stricter, and no exception was needed.
- **How we know it is fixed:** the check has to pass on the pull request.

## 2 January 2027

### 11. OpenWeather's pollutants mean something else from 6 April 2025
- **What we saw:** with the first real key, we compared OpenWeather's pollutants with Open-Meteo's for 37,560 hours since August 2022. From 6 April 2025, 01:00 UTC, several of OpenWeather's values drop sharply. Middle values for the year before and the year after:

  | | OpenWeather before | OpenWeather after | Open-Meteo before | Open-Meteo after |
  |---|---|---|---|---|
  | NO2, µg/m³ | 14.7 | 0.09 | 12.4 | 14.8 |
  | SO2, µg/m³ | 4.7 | 0.41 | 7.7 | 14.0 |
  | CO, µg/m³ | 501 | 109 | 270 | 368 |
  | PM2.5, µg/m³ | 34.5 | 24.1 | 23.0 | 26.5 |

- **Also in that history:** 34 gaps of 24, 48 or 120 hours (1,104 hours in total), four values of -9999, and 24 hours on 4 April 2025 that are an exact copy of 29 March.
- **Cause:** not known. A change in OpenWeather's own model is likely. The step comes right after its longest gap.
- **What we ruled out:** a real change in the air, because Open-Meteo's values for the same pollutants did not fall.
- **Fix:** the -9999 values were already caught by the check for impossible values, and a test now proves it. The step itself has no fix in the code that fetches data. So OpenWeather's pollutants are stored but kept out of the models. See decision 14.
- **How we know it is fixed:** tests check that OpenWeather's pollutants never reach the main columns and never fill a gap.

### 12. Hopsworks asked for a payment card
- **What we saw:** after signing up, every page led to "Complete Your Setup: Add a payment method to access your Hopsworks cluster". The Free plan on its home page says "No credit card".
- **Cause:** a rule on their side. The public code of the sign-up page has a message for some accounts: "This signup needs a payment method on file before using the free tier". We don't know why ours is one of them.
- **What we tried:** choosing the Free plan again, which led back to the same page. The page offers a manual review, without saying how long it takes. Its "spending cap" only sends warnings and does not stop charges, so adding a card was not a safe way around.
- **Fix:** replaced Hopsworks. See decision 15.
- **How we know it is fixed:** partly. The new service check passes against a local PostgreSQL. The real account still has to confirm it.

### 13. The secret scan did not know database addresses
- **What we saw:** before creating a database account, we scanned 280 files with random made-up passwords: two kinds of password, seven ways of writing them, 20 of each. In the four ways that show a full database address, the scan caught none.
- **Cause:** our rules covered the four key types of Day 1. A database address is a new kind of secret, because the password is in the middle of it.
- **Fix:** two new rules for the scan. The key removal for logs now hides the login in any address, and our own password even when it stands alone.
- **How we know it is fixed:** the scan now catches every made-up Neon password, and every full address. A password of another provider, alone in a sentence, still can't be recognised.
