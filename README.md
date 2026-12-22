# İlk Baskı — Otomatik Kişisel Sabah Gazetesi

Her sabah saat **07:30 (TSİ)** civarında ücretsiz ve güvenilir RSS kaynaklarından haber toplayıp, Gemini API ile **yorumlamalı haber + 3 köşe yazısı** formatına dönüştüren ve **GitHub Pages** üzerinde ücretsiz yayınlayan kişisel sabah gazetesi projesi.

## Klasör Yapısı

- `config/feeds.json`: RSS kaynakları ve öncelik anahtar kelimeleri
- `fetch_news.py`: Haber toplama, temizleme, tekilleştirme ve puanlama motoru
- `build_edition.py`: Gemini API ile editoryal özet + köşe yazısı üreten baskı oluşturucu
- `templates/gazete_template.html`: Modern dijital gazete arayüzü (koyu/açık mod, A-/A+, sesli dinleme, okuma listesi)
- `docs/index.html`: GitHub Pages üzerinden yayınlanan güncel sabah baskısı
- `docs/manifest.json`: Telefon ana ekranına uygulama gibi eklemek için PWA ayarları
- `.github/workflows/daily_edition.yml`: Her sabah otomatik çalışan GitHub Actions iş akışı

## Kurulum (5 Dakika)

### 1. Bilgisayarda Hızlı Test
Ek paket kurmaya gerek yoktur (Python 3.10+ yeterli):
```bash
python fetch_news.py
python build_edition.py
```
Oluşan `docs/index.html` dosyasını tarayıcıda açabilirsiniz.
*(API anahtarı olmadan da yedek modda çalışır; yorum ve köşe yazısı için `GEMINI_API_KEY` gerekir.)*

### 2. GitHub Üzerinde Her Sabah Otomatik Yayın (Ücretsiz)
1. GitHub'da yeni bir depo (ör. `ilk-baski`) oluşturup bu dosyaları yükleyin.
2. **Settings → Secrets and variables → Actions → New repository secret** bölümüne gidin:
   - Name: `GEMINI_API_KEY`
   - Value: [Google AI Studio](https://aistudio.google.com/) üzerinden aldığınız ücretsiz API anahtarı.
3. **Settings → Pages** bölümünde:
   - Source: **Deploy from a branch**
   - Branch: `main` / `/docs` klasörünü seçip kaydedin.
4. **Actions** sekmesinden `Günlük İlk Baskı Baskısı` akışını seçip ilk kez **Run workflow** ile manuel başlatabilirsiniz. Bundan sonra her sabah **07:30 TSİ**'de otomatik çalışır.

### 3. Telefonda Uygulama Gibi Kullanmak
GitHub Pages'in verdiği linki telefonunuzdaki Safari veya Chrome'da açıp **Paylaş → Ana Ekrana Ekle** dediğinizde **Şafak** simgesi ana ekranınıza gelir ve her sabah tek dokunuşla taze baskıyı açabilirsiniz.
