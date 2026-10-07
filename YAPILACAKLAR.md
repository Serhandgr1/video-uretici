# Video Üretim Projesi — Durum ve Yapılacaklar

_Son güncelleme: 7 Ekim 2026, gece_

## Projenin amacı
Bir metin dosyası ver → uygulama seslendirsin, uygun ücretsiz görüntüleri bulsun, kurgulasın, müziğini koysun →
YouTube'a yüklenebilir, telif sorunu olmayan, uyku tarzı bir video çıksın. Hedef: 40–50 dakikalık videolar.

## Şu an nasıl çalıştırılıyor
```
cd C:\Users\Gaming\Desktop\pykurulum
onayli_video_yap.bat metin.txt      <- önerilen: klipleri tarayıcıdaki onay sayfasında sen seçersin
video_yap.bat metin.txt             <- tam otomatik
```
Ayrıntılı kullanım: `KULLANIM.txt`

## Bugün (7 Ekim) yapılanlar — özet
- Metin formatı: `[SETTINGS | category: ... | look: ... | not_look: ... | forbid: ... | allow: ...]` ve
  `[SECTION n: BAŞLIK | video_queries: ... | look: ... | ambient_audio: ...]`
- Kategoriler: `sleep_space`, `nature`, `history`, `ancient`, `modern`, `prehistory` (her birinin kendi kuralları)
- Seslendirme: Giuseppe (edge-tts), hız -4%, pitch -2Hz; paragraf bütün okunur, "..." = 1.5 sn sessizlik;
  Whisper ile telaffuz kontrolü, bozuk paragraf yeniden kaydedilir; `telaffuz.txt` sözlüğü
- Görüntü kontrolleri: 1080p+ ve 16:9, önce 2K, bulanıklık, parlaklık, yazı/logo (OCR), nesne tespiti
  (RT-DETR: araba, uçak, telefon, insan...), görünüm uyumu (CLIP), en iyileri seçme, son kontrol + otomatik düzeltme
- Müzik: sakinlik testi yapılan Freesound müziği ya da uygulamanın bestelediği özgün parça
- Onaylı mod (`onayli_video.py`): seslendirmeyi dinle / yeniden seslendir, klip seç, ⤢ ile 4K izle,
  "Daha fazla klip bul", "Kendi videomu ekle"; adaylar küçük kopya iner, sadece seçilenler 4K iner
- Eski test videoları → `videolar\eski_testler\`, eski kod → `eski_kod\`
- API anahtarları Windows'ta kayıtlı: Pixabay, Freesound (Pexels yeni anahtar vermiyor)

## 8 Ekim
- [x] Seslendirme daha doğal: cümle sonundaki "..." nokta + 1.2 sn duraklama, cümle içindeki "..." kesilmeden
      virgül (A/B örnekleri: `ses_deneme\`). Kullanıcı yeni yöntemi daha doğal buldu; varsayılan yapıldı.
- Not: bir bölüme fazla klip seçilirse fazlasının kullanılmaması sorun değil (kullanıcı onayladı).
- [ ] GitHub: proje private repo'ya konacak (aşağıya bak).

## Çalışan / son durum
- `yenivideofikriserhan.txt` (kategori `prehistory`, 7 bölüm, ~8 dk) onaylı modda üretiliyordu.
  Sonucu izleyip değerlendir: özellikle 3. bölüm (lav/kanyon) ve 5. bölüm (fosiller).
- Telaffuzda hâlâ zayıf kelimeler: "el değmemiş", "eğrelti", "sisli" (gerekirse `telaffuz.txt`'ye karşılık yaz).

## YAPILACAKLAR (bu sırayla)

### 1. Klasör düzeni, özgün içerik, temizlik
- [ ] Her video için klasör: `videolar\<video_adı>\`
      `metin.txt`, final `.mp4`, `ses_final.wav`, `kaynaklar.txt`, kalite/telaffuz/zaman raporları,
      `klipler\` (kütüphanedeki dosyalara bağlantı — ek yer kaplamaz)
- [ ] **Özgün içerik önce:** her videoda önce YENİ içerik aranır; daha önce bir videoda kullanılmış klipler
      "yeni" sayılmaz, otomatik seçilmez.
- [ ] **Onay sayfasında ayrı satır:** "Daha önce kullandıklarımız (bu bölümle ilgili)" — kütüphane
      (`kutuphane\<kategori>\`) ve yerel arşivden uygun klipler, farklı renkte, seçili DEĞİL, hangi videoda
      kullanıldığı yazılı. İstersen eklersin.
- [ ] Tam otomatik modda eski klipler sadece yeni içerik yetmezse (raporda yazar).
- [ ] Yerel arşiv `work\arsiv.json`: indirilen + kontrol edilen her klip (etiketler, sonuçlar, hangi videolarda
      kullanıldığı). Görevi: tekrar indirmemek + "yeni mi / kullanılmış mı" ayrımı.
- [ ] Video bitince ara dosyaları sil (segs, sections, ara ses/video, kontrol kareleri, önizlemeler).
- [ ] `work\footage` için üst sınır (~15 GB), en eski kullanılmayanlar silinir; kesin elenenlerin (bulanık,
      yazılı, düşük çözünürlük) numaraları hatırlanır, tekrar indirilmez.
- [ ] Test: davranışı ekranda göster (yeni içerik önce, eskiler ayrı satırda).
- [ ] Sor: `project\` klasörü (eski voice.py çıktısı) `eski_kod\` içine taşınsın mı?

### 2. Zaman raporu
- [ ] Her aşamanın süresi ölçülsün (seslendirme, telaffuz, görüntü toplama, onay, 4K indirme, kurgu, son kontrol)
      ve `zaman_raporu.txt` olarak yazılsın.

### 3. Hızlandırma: kareleri bir kere çıkar + paralel kontrol
- [ ] Ölçüm (7 Ekim): aday başına ~16 sn, bölüm başına ~10 dk → 45 dk'lık video 5–6 saat sürerdi.
- [ ] Her adaydan tek FFmpeg çalıştırmasıyla 8 kare; OCR, nesne, CLIP, parlaklık aynı kareleri kullansın.
- [ ] Aynı anda ~4 aday işlensin (indirme + kontrol paralel), bölümler arası tekrar seçim engellensin.

### 4. Telaffuz kontrolü ile görüntü toplama aynı anda
- [ ] Önce hızlı seslendirme (bölüm süreleri belli olur) → sonra Whisper (işlemci) ve görüntü toplama
      (ekran kartı + internet) paralel.
- [ ] Telaffuz kontrolü ilerleme yazsın ("bölüm 3/7 dinleniyor...") — şu an uzun süre sessiz kalıyor.
- [ ] "Build the video again to use them" mesajını düzelt (yazımlar aynı çalıştırmada zaten kullanılıyor).

### 5. Ekran kartı (AMD Radeon RX 7700 XT)
- [ ] Video kodlama → FFmpeg `h264_amf` (kalite için biraz yüksek bit hızı).
- [ ] CLIP / RT-DETR / OCR → `onnxruntime-directml` (mevcut `onnxruntime` yerine).
- [ ] Whisper işlemcide kalır, `small` model (kullanıcı kararı: daha düşük kaliteli model YOK).
- [ ] Her adımda süre ölç, öncesi/sonrası karşılaştır.

### 6. Kaldığı yerden devam
- [ ] Kontrol sonuçları her klipten sonra kaydedilsin (şu an bölüm sonunda).
- [ ] Whisper dinleme sonuçları kaydedilsin.
- [ ] Biten bölümlerin klip seçimi kaydedilsin, yeniden başlatınca atlansın.
- [ ] Onay sayfasındaki seçim kaydedilsin ("önceki seçimini kullanayım mı?").

### Daha sonra
- [ ] Azure Speech (ücretsiz F0) — YouTube'da para kazanmak için yasal seslendirme, aynı Giuseppe sesi,
      SSML ile Türkçe. Kullanıcının Azure hesabı açması gerekiyor.
- [ ] Referans video ile "buna benzesin" (CLIP görüntü benzerliği) — fikir aşamasında.
- [ ] Ekranda kısa süre beliren "giriş/doğrulama" penceresi: kullanıcı ekran görüntüsü alacak.

## Önemli dosyalar
| Dosya / klasör | Ne |
|---|---|
| `make_video.py` | Motor (tam otomatik mod) |
| `onayli_video.py` | Onay sayfası (onaylı mod) |
| `video_yap.bat`, `onayli_video_yap.bat` | Başlatıcılar (düşük öncelikte çalışır) |
| `KULLANIM.txt` | Kullanım kılavuzu |
| `blocklist.txt` | Asla kullanılmayacak klipler |
| `telaffuz.txt` | Telaffuz sözlüğü |
| `kutuphane\<kategori>\` | Onaylanmış klipler |
| `models\` | CLIP ve RT-DETR modelleri |
| `work\` | Önbellek (şu an ~16 GB, temizlenecek) |
