"""Remove API keys from text before it is logged, raised or saved.

OpenWeather and AQICN take their key in the web address, and network errors often print the address.
"""

import logging
import os
import re
import sys
import traceback
from urllib.parse import quote, quote_plus

from agentweather.config import SECRET_NAMES

HIDDEN = "[key-hidden]"  # without a space, so that the patterns below see it as one piece

# Keys we don't hold ourselves, found by where they stand in the text.
PATTERNS = [
    re.compile(r"(?i)(?<=appid=)[^&\s\"'<>]+"),
    re.compile(r"(?i)(?<=token=)[^&\s\"'<>]+"),
    re.compile(r"(?i)(?<=bearer )[^\s\"'<>]+"),
    re.compile(r"(?i)(?<=apikey )[^\s\"'<>]+"),
    re.compile(r"\bgsk_\w+"),
]


def redact(text: str) -> str:
    for name in SECRET_NAMES:
        key = os.environ.get(name, "").strip()
        if key:
            for written in (key, quote(key, safe=""), quote_plus(key)):
                text = text.replace(written, HIDDEN)
    for pattern in PATTERNS:
        text = pattern.sub(HIDDEN, text)
    return text


def hide_keys_in_logs() -> None:
    """Clean every log line of every library, and the error that stops the program."""
    make_record = logging.getLogRecordFactory()

    def make_clean_record(*args, **kwargs) -> logging.LogRecord:
        record = make_record(*args, **kwargs)
        try:
            message = record.getMessage()
        except (TypeError, ValueError):
            # Logging would only complain about such a line, so it may not stop the program here.
            message = f"{record.msg} {record.args}"
        record.msg, record.args = redact(message), ()
        if record.exc_info:
            # Formatters use this text, when it is there, in place of the original error.
            record.exc_text = redact("".join(traceback.format_exception(*record.exc_info)).rstrip())
        return record

    def print_clean_error(kind, error, trace) -> None:
        print(redact("".join(traceback.format_exception(kind, error, trace))), file=sys.stderr)

    logging.setLogRecordFactory(make_clean_record)
    sys.excepthook = print_clean_error
