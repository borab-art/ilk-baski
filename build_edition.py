"""
İlk Baskı — Aşama 3: Otomatik Editör & HTML Baskı Üretici
data/raw_news.json içindeki haberleri Gemini API (GEMINI_API_KEY) ile
yorumlamalı bir sabah gazetesi sayısına (3 cümlede özet, manşet, seçkin haberler,
"Bu ne anlama geliyor?" kutuları ve 3 köşe yazısı) dönüştürür.
Anahtar tanımlı değilse mevcut haberlerle yedek (fallback) baskı üretir.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_NEWS_PATH = ROOT / "data" / "raw_news.json"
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


def format_tr_date(dt: datetime) -> str:
    return f"{dt.day} {MONTHS_TR[dt.month]} {dt.year}, {DAYS_TR[dt.weekday()]}"


def call_gemini_editor(raw_items: list[dict], tr_date: str) -> dict | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[BİLGİ] GEMINI_API_KEY tanımlı değil; yedek (fallback) modda baskı üretilecek.")
        return None

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    digest_input = json.dumps(raw_items[:28], ensure_ascii=False, indent=2)
    prompt = f"""
Sen "İlk Baskı" adlı bağımsız, sakin, tarafsız ve yorumlamalı dijital sabah gazetesinin genel yayın yönetmenisin.
Bugünün tarihi: {tr_date}.

Aşağıda güvenilir yerli ve yabancı RSS kaynaklarından çekilmiş güncel haberler var:
{digest_input}

Görevlerin:
1. Kuru veri yığmak yerine en kritik gelişmeleri seç. Her haberde sadece gerçekten anlamlı 1-2 rakamı koru.
2. Ekonomi, merkez bankaları (TCMB, Fed, ECB), IMF/Dünya Bankası, altın/döviz, otomotiv ve Türkiye/dünya siyaseti dengesini gözet.
3. Yabancı dildeki (İngilizce) önemli haberleri doğal ve akıcı Türkçeye çevirerek harmanla.
4. "three_sentence_summary": Sabah kahvesi eşliğinde okunacak tam 3 kısa ve vurucu cümle üret.
5. "articles": 1 adet manşet (`isHero: true`) ve 4-5 adet seçkin haber (`isHero: false`, `isColumn: false`). Her birinde `commentary` ("Bu gelişme ne anlama geliyor?") alanı olsun.
6. "articles" listesine 3 adet köşe yazısı ekle (`isColumn: true`, `category: "Köşe Yazıları"`). Bunlar doğrudan bugünün haberlerinden beslenen, sohbet tadında ama derinlikli analizler olsun; `source` alanına "İlk Baskı Editoryal Yorumu" yaz.
7. "calendar": O güne dair haberlerde geçen en önemli 3-5 takip maddesi/beklentisi (yoksa boş liste döndür, asla veri uydurma).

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
      "category": "Ekonomi & Merkez Bankaları | Türkiye | Otomotiv | Dünya & Jeopolitik | Köşe Yazıları",
      "title": "...",
      "excerpt": "...",
      "author": "...",
      "source": "Kaynak adı",
      "readTime": "2 dk okuma",
      "url": "Varsa orijinal bağlantı, yoksa boş string",
      "body": ["Paragraf 1", "Paragraf 2"],
      "commentary": "Bu gelişme ne anlama geliyor?"
    }}
  ],
  "calendar": [
    {{"time": "Gün içi", "region": "TR", "title": "...", "importance": "Yüksek"}}
  ]
}}
""".strip()

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    text = data["candidates"][0]["content"]["parts"][0]["text"]
    text = re.sub(r"^```json\s*|\s*```$", "", text.strip())
    return json.loads(text)


def build_fallback_edition(raw_items: list[dict], tr_date: str) -> dict:
    selected = raw_items[:6]
    articles = []
    for idx, item in enumerate(selected):
        articles.append({
            "id": f"rss-{idx+1}",
            "isHero": idx == 0,
            "isColumn": False,
            "category": item.get("category_hint", "Dünya & Jeopolitik"),
            "title": item["title"],
            "excerpt": item.get("summary") or "Günün öne çıkan gelişmelerinden biri.",
            "author": item.get("source", "Haber Servisi"),
            "source": item.get("source", "RSS Kaynağı"),
            "readTime": "2 dk okuma",
            "url": item.get("url", ""),
            "body": [
                item.get("summary") or item["title"],
                "Bu başlığın tam editoryal yorumu ve köşe yazısı sentezi için GitHub Secrets veya yerel ortamınızda GEMINI_API_KEY tanımlayabilirsiniz."
            ],
            "commentary": "Otomatik özet modu: API anahtarı eklendiğinde bu kutuda haberin piyasa ve gündem etkisi sakin bir dille yorumlanacaktır."
        })

    if not articles:
        articles.append({
            "id": "bos-baski",
            "isHero": True,
            "isColumn": False,
            "category": "Ekonomi & Merkez Bankaları",
            "title": "Bugün için henüz yeni RSS verisi çekilemedi",
            "excerpt": "Önce `python fetch_news.py` komutunu çalıştırarak güncel haberleri toplayın.",
            "author": "Editör",
            "source": "Sistem Mesajı",
            "readTime": "1 dk okuma",
            "url": "",
            "body": ["RSS kaynaklarından veri toplandığında bu sayfa otomatik olarak günün başlıklarıyla dolacaktır."],
            "commentary": "İnternet bağlantısı veya RSS akış adreslerini config/feeds.json dosyasından kontrol edebilirsiniz."
        })

    articles.append({
        "id": "kose-otomatik",
        "isHero": False,
        "isColumn": True,
        "category": "Köşe Yazıları",
        "title": "Sabah Okumasında Gürültüyü Azaltmak",
        "excerpt": "GEMINI_API_KEY tanımlandığında bu bölüm her sabah günün en kritik 3 temasına odaklanan özgün köşe yazılarıyla otomatik güncellenir.",
        "author": "İlk Baskı · Editoryal",
        "source": "İlk Baskı Editoryal Yorumu",
        "readTime": "2 dk okuma",
        "url": "",
        "body": [
            "Bu alan otomatik olarak günün ekonomi, merkez bankaları ve jeopolitik başlıklarını sakin bir üslupla yorumlayan köşe yazıları için ayrılmıştır.",
            "Ücretsiz bir Gemini API anahtarı ekleyip otomasyonu çalıştırdığınızda, her sabah 3 farklı perspektif yazısı burada hazır olacaktır."
        ],
        "commentary": "Kurulum adımları için README.md dosyasına göz atabilirsiniz."
    })

    return {
        "date_label": tr_date,
        "issue_note": "Otomatik RSS Baskısı",
        "three_sentence_summary": [
            "RSS kaynaklarından günün en güncel başlıkları başarıyla toplandı.",
            "Aşağıdaki kartlara tıklayarak kaynak bağlantısına ve özet metne ulaşabilirsiniz.",
            "GEMINI_API_KEY eklendiğinde her sabah tam yorumlu manşet ve köşe yazıları otomatik üretilir."
        ],
        "articles": articles,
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

    OUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON_PATH.write_text(json.dumps(edition, ensure_ascii=False, indent=2), encoding="utf-8")

    html_output = render_html(edition)
    OUT_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML_PATH.write_text(html_output, encoding="utf-8")
    print(f"Sabah baskısı hazır: {OUT_HTML_PATH}")


if __name__ == "__main__":
    main()
