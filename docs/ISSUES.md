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
