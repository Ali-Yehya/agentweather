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
- **How we know it is fixed:** not confirmed yet. It needs a real write with an account.
