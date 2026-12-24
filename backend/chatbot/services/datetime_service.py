from datetime import datetime, timedelta
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TIMEZONE_ALIASES = {
    "utc": "UTC",
    "gmt": "UTC",
    "india": "Asia/Kolkata",
    "ist": "Asia/Kolkata",
    "kolkata": "Asia/Kolkata",
    "chennai": "Asia/Kolkata",
    "mumbai": "Asia/Kolkata",
    "delhi": "Asia/Kolkata",
    "usa": "America/New_York",
    "us": "America/New_York",
    "new york": "America/New_York",
    "est": "America/New_York",
    "edt": "America/New_York",
    "pst": "America/Los_Angeles",
    "pdt": "America/Los_Angeles",
    "los angeles": "America/Los_Angeles",
    "chicago": "America/Chicago",
    "cst": "America/Chicago",
    "uk": "Europe/London",
    "london": "Europe/London",
    "britain": "Europe/London",
    "england": "Europe/London",
    "bst": "Europe/London",
    "france": "Europe/Paris",
    "paris": "Europe/Paris",
    "germany": "Europe/Berlin",
    "berlin": "Europe/Berlin",
    "japan": "Asia/Tokyo",
    "tokyo": "Asia/Tokyo",
    "jst": "Asia/Tokyo",
    "china": "Asia/Shanghai",
    "beijing": "Asia/Shanghai",
    "shanghai": "Asia/Shanghai",
    "singapore": "Asia/Singapore",
    "dubai": "Asia/Dubai",
    "uae": "Asia/Dubai",
    "australia": "Australia/Sydney",
    "sydney": "Australia/Sydney",
    "canada": "America/Toronto",
    "toronto": "America/Toronto",
}


def resolve_timezone(name):
    if not name:
        return ZoneInfo("UTC")
    cleaned = name.strip()
    mapped = TIMEZONE_ALIASES.get(cleaned.lower(), cleaned)
    try:
        return ZoneInfo(mapped)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def _parse_date_string(raw):
    raw = raw.strip().rstrip("?!.,")
    formats = [
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%B %d %Y",
        "%b %d, %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _extract_date_from_text(text):
    patterns = [
        r"\b\d{4}-\d{1,2}-\d{1,2}\b",
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b",
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4}\b",
        r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}\b",
    ]
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            parsed = _parse_date_string(match.group(0))
            if parsed:
                return parsed
    return None


def _format_dt(dt):
    return (
        f"{dt.strftime('%A, %B %d, %Y')} at "
        f"{dt.strftime('%I:%M:%S %p')} ({dt.strftime('%H:%M:%S')} 24h) "
        f"[{dt.tzname() or dt.key}]"
    )


def answer_datetime_question(question, user_timezone="UTC", now_utc=None):
    """Answer real-time date, time, day-of-week, countdown, and timezone conversion queries."""
    q_lower = question.strip().lower()
    tz = resolve_timezone(user_timezone)
    utc_now = now_utc or datetime.now(ZoneInfo("UTC"))
    local_now = utc_now.astimezone(tz)

    # 1. Timezone conversion: e.g. "convert 3:30 PM EST to IST" or "convert 14:00 UTC to Tokyo"
    conv = re.search(
        r"convert\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s+([a-zA-Z_/ ]+?)\s+to\s+([a-zA-Z_/ ]+?)(?:\?|$)",
        q_lower,
    )
    if conv:
        time_str, src_tz_name, dst_tz_name = conv.groups()
        src_clean = src_tz_name.strip().lower()
        dst_clean = dst_tz_name.strip().lower()
        if (src_clean in TIMEZONE_ALIASES or "/" in src_clean) and (
            dst_clean in TIMEZONE_ALIASES or "/" in dst_clean
        ):
            src_tz = resolve_timezone(src_tz_name)
            dst_tz = resolve_timezone(dst_tz_name)
            parsed_time = None
            for fmt in ("%I:%M %p", "%I %p", "%H:%M", "%H"):
                try:
                    parsed_time = datetime.strptime(time_str.strip().upper(), fmt).time()
                    break
                except ValueError:
                    continue
            if parsed_time:
                src_dt = datetime.combine(
                    utc_now.astimezone(src_tz).date(), parsed_time, tzinfo=src_tz
                )
                dst_dt = src_dt.astimezone(dst_tz)
                return (
                    f"**Time Zone Conversion:**\n"
                    f"- **From:** {src_dt.strftime('%I:%M %p (%H:%M)')} `{src_dt.tzname()}`\n"
                    f"- **To:** **{dst_dt.strftime('%I:%M %p (%H:%M)')}** `{dst_dt.tzname()}` "
                    f"({dst_dt.strftime('%A, %B %d, %Y')})"
                )

    # 2. Current time in another country/city: e.g. "what is the current time in Tokyo?"
    tz_query = re.search(
        r"(?:time|date and time)\s+in\s+([a-zA-Z_/ ]+?)(?:\?|$)",
        q_lower,
    )
    if tz_query:
        target_name = tz_query.group(1).strip()
        if target_name.lower() in TIMEZONE_ALIASES or "/" in target_name:
            target_tz = resolve_timezone(target_name)
            target_dt = utc_now.astimezone(target_tz)
            return f"The current date and time in **{target_name.title()}** is **{_format_dt(target_dt)}**."

    # 3. Days until / days since a specific date
    target_date = _extract_date_from_text(question)
    if target_date:
        today_date = local_now.date()
        delta = (target_date - today_date).days
        if any(w in q_lower for w in ["days left", "days until", "how many days to", "how long until"]):
            if delta >= 0:
                return f"There are **{delta} day(s)** left until **{target_date.strftime('%A, %B %d, %Y')}**."
            return f"**{target_date.strftime('%A, %B %d, %Y')}** was **{-delta} day(s)** ago."
        if any(w in q_lower for w in ["days have passed", "days since", "how many days ago"]):
            if delta <= 0:
                return f"**{-delta} day(s)** have passed since **{target_date.strftime('%A, %B %d, %Y')}**."
            return f"**{target_date.strftime('%A, %B %d, %Y')}** is still **{delta} day(s)** in the future."
        if any(w in q_lower for w in ["what day", "which day", "day of the week", "fall on"]):
            return f"**{target_date.strftime('%B %d, %Y')}** falls on a **{target_date.strftime('%A')}**."

    # 4. Relative & current date/time queries
    if "tomorrow" in q_lower and "date" in q_lower:
        tomorrow = local_now.date() + timedelta(days=1)
        return f"Tomorrow's date is **{tomorrow.strftime('%A, %B %d, %Y')}**."

    if "yesterday" in q_lower and "date" in q_lower:
        yesterday = local_now.date() - timedelta(days=1)
        return f"Yesterday's date was **{yesterday.strftime('%A, %B %d, %Y')}**."

    if any(p in q_lower for p in ["current date and time", "date and time", "time and date"]):
        return f"The current date and time is **{_format_dt(local_now)}**."

    if any(p in q_lower for p in ["today's date", "todays date", "current date", "what is the date", "date today"]):
        return f"Today's date is **{local_now.strftime('%A, %B %d, %Y')}**."

    if any(p in q_lower for p in ["what day is today", "what day is it", "day today"]):
        return f"Today is **{local_now.strftime('%A')}** ({local_now.strftime('%B %d, %Y')})."

    if any(p in q_lower for p in ["current year", "what year is it", "which year"]):
        return f"The current year is **{local_now.year}**."

    if any(p in q_lower for p in ["current time", "what time is it", "time now", "live time"]):
        return (
            f"The current time is **{local_now.strftime('%I:%M:%S %p')}** "
            f"(`{local_now.strftime('%H:%M:%S')}` 24-hour) [{local_now.tzname() or local_now.key}]."
        )

    return None
