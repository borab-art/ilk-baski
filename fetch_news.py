"""
İlk Baskı — Aşama 2: RSS Haber Toplama Motoru
Ücretsiz ve güvenilir yerli/yabancı RSS kaynaklarından haberleri çeker,
mükerrer başlıkları temizler, öncelik konularına göre puanlar ve
data/raw_news.json dosyasına yazar.
"""

from __future__ import annotations

import email.utils
import html
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config" / "feeds.json"
OUT_PATH = ROOT / "data" / "raw_news.json"

USER_AGENT = "IlkBaskiBot/1.0 (+https://github.com/)"


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"[^a-zçğıöşü0-9\s]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_pub_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        cleaned = date_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def local_name(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def fetch_feed_xml(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_feed_items(xml_bytes: bytes, source_name: str, category_hint: str, lang: str, max_items: int) -> list[dict]:
    items: list[dict] = []
    root = ET.fromstring(xml_bytes)

    # RSS 2.0 (<item>) veya Atom (<entry>) desteği
    candidates = [el for el in root.iter() if local_name(el.tag) in ("item", "entry")]
    for el in candidates[:max_items]:
        title = ""
        summary = ""
        link = ""
        pub_raw = ""

        for child in el:
            name = local_name(child.tag)
            if name == "title" and not title:
                title = clean_text("".join(child.itertext()))
            elif name in ("description", "summary", "content") and not summary:
                summary = clean_text("".join(child.itertext()))
            elif name == "link" and not link:
                link = (child.attrib.get("href") or "".join(child.itertext()) or "").strip()
            elif name in ("pubDate", "published", "updated", "date") and not pub_raw:
                pub_raw = ("".join(child.itertext()) or "").strip()

        if not title:
            continue

        pub_dt = parse_pub_date(pub_raw)
        items.append({
            "source": source_name,
            "lang": lang,
            "category_hint": category_hint,
            "title": title,
            "summary": summary[:2500],
            "url": link,
            "published_at": pub_dt.isoformat() if pub_dt else None,
        })
    return items


def score_item(item: dict, keywords: list[str]) -> int:
    haystack = f"{item['title']} {item['summary']}".lower()
    score = 0
    for kw in keywords:
        if kw.lower() in haystack:
            score += 2
    if item.get("lang") == "tr":
        score += 1
    return score


def main() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    keywords = config.get("priority_keywords", [])
    max_per_feed = int(config.get("max_items_per_feed", 20))
    lookback_hours = int(config.get("lookback_hours", 36))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)

    all_items: list[dict] = []
    errors: list[dict] = []

    for feed in config.get("feeds", []):
        name = feed["name"]
        url = feed["url"]
        try:
            xml_bytes = fetch_feed_xml(url)
            parsed = parse_feed_items(
                xml_bytes,
                source_name=name,
                category_hint=feed.get("category_hint", "Genel"),
                lang=feed.get("lang", "tr"),
                max_items=max_per_feed,
            )
            all_items.extend(parsed)
            print(f"[OK] {name}: {len(parsed)} haber")
        except (urllib.error.URLError, ET.ParseError, TimeoutError, Exception) as exc:
            errors.append({"source": name, "error": str(exc)})
            print(f"[UYARI] {name} okunamadı: {exc}")

    # Zaman filtresi + başlık bazlı tekilleştirme
    seen_titles: set[str] = set()
    unique_items: list[dict] = []
    for item in all_items:
        pub = parse_pub_date(item.get("published_at"))
        if pub and pub < cutoff:
            continue
        key = normalize_title(item["title"])
        if not key or key in seen_titles:
            continue
        seen_titles.add(key)
        item["score"] = score_item(item, keywords)
        unique_items.append(item)

    unique_items.sort(key=lambda x: (x["score"], x.get("published_at") or ""), reverse=True)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_collected": len(unique_items),
        "errors": errors,
        "items": unique_items[:80],
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Kaydedildi: {OUT_PATH} ({len(payload['items'])} seçkin haber)")


if __name__ == "__main__":
    main()
