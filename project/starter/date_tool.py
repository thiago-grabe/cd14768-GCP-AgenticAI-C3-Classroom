import datetime
import logging
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Definition of a tool that gives the agent the current date and time at the store,
# so it can answer questions such as "Are you open today?" with the store hours.

logger = logging.getLogger(__name__)

# The store is in Portland, Oregon (see the store location document).
DEFAULT_STORE_TIMEZONE = "America/Los_Angeles"


def get_current_date() -> dict:
    """Returns today's date, the day of the week and the current time at the store.

    Use it when the customer asks about "today", "tomorrow", "tonight", "now" or
    "this weekend", and combine it with the store hours from the store documents.

    Returns:
        A dict with the ISO date ("date"), the day of the week ("weekday"), the
        local time in 24-hour format ("time") and the store's time zone ("timezone").
    """
    timezone_name = os.environ.get("STORE_TIMEZONE", DEFAULT_STORE_TIMEZONE)
    try:
        timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        logger.warning("Unknown STORE_TIMEZONE %r; using %s", timezone_name, DEFAULT_STORE_TIMEZONE)
        timezone_name = DEFAULT_STORE_TIMEZONE
        timezone = ZoneInfo(timezone_name)
    now = datetime.datetime.now(timezone)
    return {
        "date": now.date().isoformat(),
        "weekday": now.strftime("%A"),
        "time": now.strftime("%H:%M"),
        "timezone": timezone_name,
    }
