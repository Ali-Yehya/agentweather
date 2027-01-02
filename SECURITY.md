# Security

AgentWeather is a student project. The code, the workflow logs and the dashboard are all public, so
everything here is built on the assumption that strangers can read it.

## What is protected
- **API keys** for OpenWeather, AQICN and Groq, and the **database address**, which holds its
  password. They live in a local `.env` file that git ignores, and in GitHub Actions secrets. They are
  never in the code.
- **The `main` branch.** Changes arrive through a pull request, and the checks below must pass first.

## What checks it
| Check | When |
|---|---|
| Secret scan (`gitleaks`, with extra rules for our four key types) | Before every commit, and in CI over the full history |
| GitHub secret scanning with push protection | On every push |
| Security lint rules (`ruff`, the `S` set) | Before every commit, and in CI |
| Dependency audit (`pip-audit`) against the lockfile | In CI |
| CodeQL for the Python code and the workflows | On pull requests, on `main` and weekly |
| Dependabot | Weekly, and when a vulnerability is published |

Workflows run with the lowest permissions they need, third-party actions are pinned to a commit, and
pull requests from forks never receive secrets.

## Reporting a problem
Please use **Security > Report a vulnerability** on the GitHub page of this repo. That opens a private
report. Please don't open a public issue for a leaked key or a vulnerability.

If a key is ever exposed, it is replaced at the provider first. Deleting the commit is not enough.
