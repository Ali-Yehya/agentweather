"""Run a command and save its real output as an image for the report.

Run:  uv run python scripts/capture_terminal.py day-01-tests.png uv run pytest

Nothing is edited: the image holds the command, everything it printed, its exit code and the time.
The command is refused if its output contains a value from .env, because the repo is public.
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values
from rich.console import Console
from rich.terminal_theme import MONOKAI
from rich.text import Text

from agentweather.config import ROOT, load_city

BROWSERS = [
    "google-chrome",
    "chromium",
    "msedge",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
COLUMNS = 118
NOT_SECRET = {"HOPSWORKS_HOST", "HOPSWORKS_PROJECT"}


def refuse_secrets(output: str, env: dict[str, str | None]) -> None:
    for name, value in env.items():
        if value and name not in NOT_SECRET and value in output:
            raise SystemExit(
                f"Refused: the output contains the value of {name}. No image was saved."
            )


def to_html(command: str, output: str, exit_code: int, taken_at: str) -> str:
    console = Console(record=True, width=COLUMNS, file=io.StringIO(), force_terminal=True)
    console.print(Text(f"$ {command}", style="bold cyan"))
    console.print(Text.from_ansi(output))
    console.print(Text(f"\nexit code {exit_code}  |  {taken_at}", style="dim"))
    return console.export_html(theme=MONOKAI, inline_styles=True)


def save_image(page: str, target: Path) -> None:
    browser = next((found for name in BROWSERS if (found := shutil.which(name))), None)
    if browser is None:
        raise SystemExit("No Chrome, Chromium or Edge was found to draw the image.")
    text_lines = page.partition("<code")[2].count("\n")
    height = 40 + 19 * text_lines
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        source = Path(folder) / "page.html"
        source.write_text(page, encoding="utf-8")
        subprocess.run(  # noqa: S603 - a fixed browser path and our own file, no shell
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--user-data-dir={folder}/profile",
                f"--window-size=1080,{height}",
                f"--screenshot={target}",
                source.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    name, *command = sys.argv[1:]
    done = subprocess.run(  # noqa: S603 - a local tool that runs the command its user typed
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "FORCE_COLOR": "1", "COLUMNS": str(COLUMNS), "PYTHONUTF8": "1"},
    )
    print(done.stdout)
    refuse_secrets(done.stdout, dotenv_values(ROOT / ".env"))
    taken_at = f"{datetime.now(load_city().tz):%Y-%m-%d %H:%M} PKT"
    target = ROOT / "reports" / "screenshots" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    save_image(to_html(" ".join(command), done.stdout, done.returncode, taken_at), target)
    print(f"saved {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
