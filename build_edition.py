"""
İlk Baskı v2.0 — Otomatik Editör & HTML Baskı Üretici
- Çoklu model yedeği + üstel geri çekilmeli (retry/backoff) 503/404/429 koruması
- Nobel ödüllü iktisatçılar ve düşünce kuruluşları (Project Syndicate vb.) için ayrı makale bölümü
- X / Twitter tarzı şık alıntı kartları (config/quotes.json + haber içindeki gerçek açıklamalar)
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_NEWS_PATH = ROOT / "data" / "raw_news.json"
QUOTES_PATH = ROOT / "config" / "quotes.json"
TEMPLATE_PATH = ROOT / "templates" / "gazete_template.html"
OUT_HTML_PATH = ROOT / "docs" / "index.html"
OUT_JSON_PATH = ROOT / "data" / "latest_edition.json"

MONTHS_TR = [
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"
]
DAYS_TR = [
    "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"
]

DEFAULT_MODEL_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]


def format_tr_date(dt: datetime) -> str:
    return f"{dt.day} {MONTHS_TR[dt.month]} {dt.year}, {DAYS_TR[dt.weekday()]}"


def load_manual_quotes() -> list[dict]:
    if not QUOTES_PATH.exists():
        return []
    try:
        items = json.loads(QUOTES_PATH.read_text(encoding="utf-8"))
        return [q for q in items if q.get("active", True)]
    except Exception:
        return []


def request_gemini_with_fallback(prompt: str, api_key: str) -> dict | None:
    preferred = os.environ.get("GEMINI_MODEL", "").strip()
    chain = []
    if preferred:
        chain.append(preferred)
    for m in DEFAULT_MODEL_CHAIN:
        if m not in chain:
            chain.append(m)

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.45,
            "responseMimeType": "application/json",
        },
    }
    body_bytes = json.dumps(payload).encode("utf-8")

    for model in chain:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        for attempt in range(1, 3):
            try:
                print(f"[DENEME] Model: {model} (deneme {attempt}/2)")
                req = urllib.request.Request(
                    url,
                    data=body_bytes,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=110) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                text = re.sub(r"^```json\s*|\s*```$", "", text.strip())
                parsed = json.loads(text)
                print(f"[BAŞARILI] {model} ile baskı üretildi.")
                return parsed
            except urllib.error.HTTPError as exc:
                print(f"[UYARI] {model} HTTP {exc.code}: {exc.reason}")
                if exc.code == 404:
                    # Model adı mevcut değil -> bir sonraki modele geç
                    break
                if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                    wait_sec = 4 * attempt
                    print(f"[BEKLEME] {wait_sec} sn sonra tekrar denenecek...")
                    time.sleep(wait_sec)
                    continue
                break
            except Exception as exc:
                print(f"[UYARI] {model} hata: {exc}")
                if attempt < 2:
                    time.sleep(3)
                    continue
                break

    print("[HATA] Tüm Gemini modelleri başarısız oldu; yedek (fallback) baskıya geçiliyor.")
    return None


def call_gemini_editor(raw_items: list[dict], tr_date: str) -> dict | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[BİLGİ] GEMINI_API_KEY tanımlı değil; yedek (fallback) modda baskı üretilecek.")
        return None

    digest_input = json.dumps(raw_items[:65], ensure_ascii=False, indent=2)
    prompt = f"""
Sen "İlk Baskı" adlı bağımsız, sakin, tarafsız ve yorumlamalı dijital sabah gazetesinin genel yayın yönetmenisin.
Bugünün tarihi: {tr_date}.

Aşağıda güvenilir yerli ve yabancı RSS kaynaklarından (BBC, DW, AA, Bloomberg HT, Ekonomim, Project Syndicate, ECB vb.) çekilmiş güncel haberler ve iktisat makaleleri var:
{digest_input}

Görevlerin:
1. Kuru veri yığmak yerine en kritik gelişmeleri seç. Her haberde yalnızca anlamlı 1-2 rakamı koru.
2. İngilizce başlık ve makaleleri akıcı, doğal Türkçeye çevirerek harmanla.
3. "three_sentence_summary": Sabah kahvesi eşliğinde okunacak tam 3 kısa ve vurucu cümle üret.
4. "articles" listesinde şunlar olsun (her yazı okurken doyurucu ve bütünlüklü olsun, kısa 2 cümlelik özetler bırakma!):
   - 1 adet manşet (`isHero: true`) — en az 4 paragraf, olayın arka planı + rakamları + etkisiyle birlikte.
   - 8 ila 10 adet seçkin haber (`isHero: false`, `isColumn: false`, `isEssay: false`) — her biri en az 3 paragraf; ekonomi, merkez bankaları, altın/emtia, otomotiv, Türkiye ve dünya siyaseti dengeli dağılsın.
   - 5 ila 6 adet **İktisat & Makaleler** yazısı (`isEssay: true`, `category: "İktisat & Makaleler"` — özellikle Project Syndicate ve derinlikli analiz kaynaklarından; her biri en az 3-4 detaylı paragraf, gerçek yazar/kurum adını koru ve orijinal `url` alanını mutlaka ver, asla uydurma!).
   - 4 adet uzun ve doyurucu **Köşe Yazısı** (`isColumn: true`, `category: "Köşe Yazıları"` — her biri 5-6 paragraf / yaklaşık 400-500 kelime uzunluğunda, giriş-gelişme-sonuç bütünlüğü olan, sohbet tadında ama derinlikli analizler; `source` alanına "İlk Baskı Editoryal Yorumu" yaz).
5. "quotes": Haber metinlerinde doğrudan geçen veya önde gelen iktisatçıların / merkez bankası yetkililerinin gerçekten ifade ettiği 3-4 kısa değerlendirmeyi X/Twitter alıntı kartı biçiminde çıkar. **ASLA uydurma alıntı veya sahte @handle yazma**; `handle` alanı yalnızca gerçekten biliniyorsa veya boş bırakılarak `role` alanında kurum/unvan yazılsın, `url` olarak orijinal haber linkini ver.
6. "calendar": Haberlerde geçen en önemli 3-4 takip maddesi (yoksa boş liste döndür, uydurma).

Yalnızca geçerli JSON döndür. Şema:
{{
  "date_label": "{tr_date}",
  "issue_note": "Sabah Baskısı",
  "three_sentence_summary": ["...", "...", "..."],
  "articles": [
    {{
      "id": "benzersiz-slug",
      "isHero": true,
      "isColumn": false,
      "isEssay": false,
      "category": "Ekonomi & Merkez Bankaları | Türkiye | Otomotiv | Dünya & Jeopolitik | İktisat & Makaleler | Köşe Yazıları",
      "title": "...",
      "excerpt": "...",
      "author": "...",
      "source": "Kaynak adı",
      "readTime": "Gerçek kelime sayısına uygun okuma süresi (ör. 4 dk okuma)",
      "url": "Varsa orijinal bağlantı, yoksa boş string",
      "body": ["Paragraf 1", "Paragraf 2"],
      "commentary": "Bu gelişme ne anlama geliyor?"
    }}
  ],
  "quotes": [
    {{
      "author": "Kişi veya Kurum",
      "handle": "",
      "role": "Unvan / Kurum",
      "text": "Kısa ve net alıntı/özet cümle",
      "date": "{tr_date}",
      "url": "Kaynak linki"
    }}
  ],
  "calendar": [
    {{"time": "Gün içi", "region": "TR", "title": "...", "importance": "Yüksek"}}
  ]
}}
""".strip()

    return request_gemini_with_fallback(prompt, api_key)


def build_fallback_edition(raw_items: list[dict], tr_date: str) -> dict:
    selected = raw_items[:6]
    articles = []
    for idx, item in enumerate(selected):
        is_essay = item.get("category_hint") == "İktisat & Makaleler"
        articles.append({
            "id": f"rss-{idx+1}",
            "isHero": idx == 0,
            "isColumn": False,
            "isEssay": is_essay,
            "category": item.get("category_hint", "Dünya & Jeopolitik"),
            "title": item["title"],
            "excerpt": item.get("summary") or "Günün öne çıkan gelişmelerinden biri.",
            "author": item.get("source", "Haber Servisi"),
            "source": item.get("source", "RSS Kaynağı"),
            "readTime": "2 dk okuma",
            "url": item.get("url", ""),
            "body": [
                item.get("summary") or item["title"],
                "API servisleri geçici olarak yanıt veremediğinde bu haber yedek (fallback) modda ham RSS özetiyle gösterilir."
            ],
            "commentary": "Bir sonraki otomatik veya manuel çalıştırmada yorumlu özet tekrar üretilecektir."
        })

    return {
        "date_label": tr_date,
        "issue_note": "Otomatik RSS Yedek Baskısı",
        "three_sentence_summary": [
            "Günün güncel RSS başlıkları başarıyla toplandı.",
            "Yapay zekâ editörü anlık yoğunluk nedeniyle yedek modda çalıştı; ham başlık ve kaynak linkleri hazır.",
            "Bir sonraki sabah baskısında tam yorumlu özet ve köşe yazıları otomatik olarak güncellenecektir."
        ],
        "articles": articles,
        "quotes": [],
        "calendar": []
    }


def render_html(edition: dict) -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    safe_json = json.dumps(edition, ensure_ascii=False).replace("</script>", "<\\/script>")
    return template.replace("__EDITION_DATA__", safe_json)


def main() -> None:
    tr_now = datetime.now(timezone.utc) + timedelta(hours=3)
    tr_date = format_tr_date(tr_now)

    raw_items: list[dict] = []
    if RAW_NEWS_PATH.exists():
        raw_payload = json.loads(RAW_NEWS_PATH.read_text(encoding="utf-8"))
        raw_items = raw_payload.get("items", [])

    edition = call_gemini_editor(raw_items, tr_date)
    if edition is None:
        edition = build_fallback_edition(raw_items, tr_date)

    # Manuel X/Twitter alıntıları varsa üste ekle
    manual_quotes = load_manual_quotes()
    if manual_quotes:
        existing_quotes = edition.get("quotes") or []
        edition["quotes"] = manual_quotes + existing_quotes

    OUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON_PATH.write_text(json.dumps(edition, ensure_ascii=False, indent=2), encoding="utf-8")

    html_output = render_html(edition)
    OUT_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML_PATH.write_text(html_output, encoding="utf-8")
    print(f"Sabah baskısı hazır: {OUT_HTML_PATH}")


if __name__ == "__main__":
    main()
