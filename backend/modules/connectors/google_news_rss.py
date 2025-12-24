from __future__ import annotations

from email.utils import parsedate_to_datetime
from datetime import timezone
from typing import Any, Dict, List, Tuple
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import requests

from .common import utcnow_iso, err


def fetch_google_news_headlines(
    query: str,
    limit: int = 12,
    user_agent: str = "AlphaEdgeV2",
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    q = quote_plus(query)
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"

    sources = [{
        "type": "news",
        "provider": "Google News RSS",
        "as_of_utc": utcnow_iso(),
        "url": url,
    }]
    errors: List[Dict[str, Any]] = []
    headlines: List[Dict[str, Any]] = []

    try:
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=20)
        r.raise_for_status()

        root = ET.fromstring(r.text)
        channel = root.find("channel")
        if channel is None:
            errors.append(err("NEWS_RSS_PARSE_FAILED", "RSS missing channel element.", True))
            return [], sources, errors

        items = channel.findall("item") or []
        for item in items[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()

            source_el = item.find("source")
            source_name = (source_el.text or "").strip() if source_el is not None and source_el.text else ""
            source_url = source_el.attrib.get("url") if source_el is not None else None

            published_at_utc = None
            if pub:
                try:
                    dt = parsedate_to_datetime(pub)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    published_at_utc = dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
                except Exception:
                    published_at_utc = None

            if not title and not link:
                continue

            headlines.append({
                "title": title,
                "url": link,
                "source": source_name or None,
                "source_url": source_url,
                "published_at_utc": published_at_utc,
            })

        return headlines, sources, errors

    except Exception as e:
        errors.append(err("NEWS_RSS_FETCH_FAILED", f"Google News RSS fetch failed: {e}", True))
        return [], sources, errors
