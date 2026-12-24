import re
import httpx


_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    80: "Rain showers",
    95: "Thunderstorm",
}


def fetch_weather(location):
    """Fetch live weather for a city using Open-Meteo (no API key required)."""
    try:
        geo = httpx.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": location, "count": 1, "language": "en", "format": "json"},
            timeout=6.0,
        )
        geo.raise_for_status()
        results = geo.json().get("results") or []
        if not results:
            return None
        place = results[0]
        lat, lon = place["latitude"], place["longitude"]
        label = ", ".join(
            p for p in [place.get("name"), place.get("admin1"), place.get("country")] if p
        )
        wx = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
            },
            timeout=6.0,
        )
        wx.raise_for_status()
        current = wx.json().get("current") or {}
        temp = current.get("temperature_2m")
        humidity = current.get("relative_humidity_2m")
        wind = current.get("wind_speed_10m")
        desc = _WEATHER_CODES.get(current.get("weather_code"), "Live conditions")
        return (
            f"**Live Weather for {label}:**\n"
            f"- **Condition:** {desc}\n"
            f"- **Temperature:** {temp}°C\n"
            f"- **Humidity:** {humidity}%\n"
            f"- **Wind Speed:** {wind} km/h"
        )
    except Exception:
        return None


def live_web_search(query):
    """Perform a live web/knowledge lookup via DuckDuckGo & Wikipedia APIs."""
    q_lower = query.strip().lower()

    # Check weather intent first
    wx_match = re.search(
        r"(?:weather|temperature|forecast)\s+(?:in|at|for)\s+([a-zA-Z\s,]+?)(?:\?|$)",
        q_lower,
    )
    if wx_match:
        wx_res = fetch_weather(wx_match.group(1).strip())
        if wx_res:
            return wx_res

    # DuckDuckGo Instant Answer API
    try:
        ddg = httpx.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=6.0,
        )
        ddg.raise_for_status()
        data = ddg.json()
        abstract = (data.get("AbstractText") or "").strip()
        source_url = (data.get("AbstractURL") or "").strip()
        if abstract:
            cite = f"\n\nSource: {source_url}" if source_url else ""
            return f"**Live Search Result:**\n\n{abstract}{cite}"
        related = [
            item.get("Text")
            for item in (data.get("RelatedTopics") or [])
            if isinstance(item, dict) and item.get("Text")
        ][:3]
        if related:
            bullets = "\n".join(f"- {item}" for item in related)
            return f"**Live Search Results:**\n\n{bullets}"
    except Exception:
        pass

    # Wikipedia REST summary fallback
    try:
        topic = re.sub(r"^(?:who is|what is|tell me about|latest on)\s+", "", q_lower).strip(" ?.")
        if topic:
            wiki = httpx.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{topic.replace(' ', '_')}",
                timeout=6.0,
                follow_redirects=True,
            )
            if wiki.status_code == 200:
                wdata = wiki.json()
                extract = (wdata.get("extract") or "").strip()
                url = (wdata.get("content_urls") or {}).get("desktop", {}).get("page", "")
                if extract:
                    cite = f"\n\nSource: {url}" if url else ""
                    return f"**Live Knowledge Result:**\n\n{extract}{cite}"
    except Exception:
        pass

    return None


def should_search_web(question):
    q_lower = question.strip().lower()
    triggers = [
        "latest",
        "today's news",
        "todays news",
        "news",
        "weather",
        "temperature in",
        "stock",
        "price of",
        "current",
        "live",
        "who won",
        "recent",
    ]
    return any(t in q_lower for t in triggers)
