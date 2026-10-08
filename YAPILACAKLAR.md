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

- [x] GitHub: https://github.com/Serhandgr1/video-uretici (private). Kod değişince "GitHub'a gönder" denmesi yeterli.
- [x] `yenivideofikriserhan.mp4` üretildi (7:45, 1080p). Son kontrol ~20+ dk sürünce kullanıcı isteğiyle durduruldu
      (video sağlam). Kaynak listesi elle yeniden oluşturuldu: `yenivideofikriserhan_credits.txt`.
- [ ] Onaylanan klipler bu videoda kütüphaneye KAYDEDİLMEDİ (son kontrol kesildi) — `work\plan.txt`'den kaydet.
- [ ] Son kontrol çok yavaş (155 kare, düşük öncelikte 20+ dk): paralel + ekran kartı; onaylı modda daha hafif
      son kontrol seçeneği (klipleri kullanıcı zaten gördü).
- [ ] Windows Defender `work\` klasörünü taramasın mı? (4K indirmelerde ek yük) — kullanıcıya sorulacak.
- Not: kullanıcı videonun kendisini izleyip yorumlayacak.

## SIRADAKİ BÜYÜK İŞ: Parçalı yapı (kullanıcı onayladı, 8 Ekim)
Güvence: çalışan tek parça sürüm saklandı → git dalı `surum1-tek-parca`, tag `v1-tek-parca` (GitHub'da da),
kopya `eski_kod/v1_tek_parca/` (OKU.txt geri dönüşü anlatıyor). Yeni sürüm kötü giderse oradan devam.
Geliştirme ayrı klasörde (git worktree) yapılacak; kullanıcının çalışan klasörü bozulmayacak.

Parçalar (her biri tek başına da çalışır; ortak masa = `videolar/<ad>/` proje klasörü):
1. Seslendir: metin → bölüm sesleri + tam ses + bölüm süreleri + telaffuz raporu (`seslendir.bat`)
2. Görüntü bul: metin (+ süreler; yoksa tahmin; dışarıdan ses gelirse Whisper ile bölüm başlarını bul) →
   onay sayfası → seçilen klipler (`goruntu_bul.bat`)
3. Müzik: süre + kategori → fon müziği (ayrı parça, kullanıcı uygun dedi)
4. Montaj: ses + klipler + müzik → video + son kontrol + kaynaklar (`montaj.bat`)
5. Hepsi: bugünkü gibi (`video_yap.bat`, `onayli_video_yap.bat`), paralellik korunur.
Ayarlar: genel `ayarlar.txt` (anahtarlar, kaynak sırası, dil başına varsayılan ses) + metinde
`[SETTINGS | voice_engine: azure | voice: kadin_1 | language: en | sources: pexels, pixabay]`; ses kataloğu.
Kaynak arayüzü: her kaynak standart aday kartı döndürür (id, başlık, etiket, yazar, lisans, önizleme/küçük/tam
adres, boyut, süre, tür) → önizleme eleme, küçük kopya/4K, kartlar, kaynak listesi, önceliklendirme hepsi ortak.
İngilizce: ilk etapta İngilizce metni İngilizce okumak (dil ayarları: lead-in, sözlük, Whisper dili).
Otomatik çeviri sonra.

Aşamalar (her biri sonunda çalışan sistem + 3 test metniyle karşılaştırma + onay akışı gerçek tarayıcıda):
- [x] A1 Kodu parçalara böl: `uretici/` (ortak, metin, ses, analiz, kaynaklar, toplama, muzik, montaj); 180 tanım erişilebilir, 7 metinde plan birebir aynı, doğa metniyle uçtan uca video OK
- [ ] Belgesel tarzı için parlaklık/karartma ayarı (doğa kategorisi uyku için karartıyor, gün doğumu eleniyor)
- [ ] A2 Parçalar tek başına + .bat'lar + proje dosyası + kaldığı yerden devam
- [ ] A3 Kaynak/ses arayüzleri, ayarlar.txt, ses kataloğu (kadın/erkek), Azure
- [ ] A4 İngilizce desteği
- [ ] A5 Etiketle önceliklendirme (kategori listesi + metinde `expect:`; hafif bonus; kartta "kubbe ✓"), sonra yapay zekâ görselleri (yerel, ayrı kaynak olarak; YouTube riski: az ve sadece gerçeği olmayan sahnelerde)

## 8 Ekim (gündüz) — yapılanlar
- [x] Test metni: `misir_test.txt` (2 bölüm, `ancient`). Testler kısa tutuluyor.
- [x] Zaman raporu: her videonun yanında `<ad>_zaman_raporu.txt`.
- [x] Hızlandırma: her adaydan tek FFmpeg ile 8 kare (OCR/nesne/CLIP aynı kareleri kullanır), adaylar 4'er
      paralel kontrol, son kontrol paralel, telaffuz kontrolü görüntü toplamayla AYNI ANDA (arka planda).
- [x] Ekran kartı: `onnxruntime-directml` kuruldu. RT-DETR 235→64 ms, OCR 795→270 ms (ekran kartında).
      CLIP işlemcide kalır (quantize modeli DirectML'de çöküyor; işlemcide zaten 84 ms).
      Ekran kartı modelleri tek kilitle sırayla çalışır (aynı anda kullanım çökme yapıyordu).
      Video kodlama AMD `h264_amf`. Kapatmak için: `--no-gpu`.
- [x] Ölçüm: eski kod 1 bölüm ~33 dk (video dosyasına kadar 32.8 dk); yeni kod 15.3 dk (daha çok indirmeyle).
- [x] Her video kendi klasöründe: `videolar\<ad>\` (metin.txt, mp4, ses_final.m4a, raporlar, kaynaklar,
      `klipler\` = kütüphane/arşiv dosyalarına bağlantı). `--out` verilirse eski davranış.
- [x] Özgün içerik önce: önceki videolarda kullanılan klipler otomatik seçilmez (`work\arsiv.json` kullanım
      geçmişi). Onay sayfasında ayrı, kesik çizgili satır: "Daha önce kullandıklarımız". Tam otomatik modda
      sadece yeni içerik yetmezse kullanılır. Kütüphane artık aramada önce gelmiyor.
- [x] Kesin elenen klipler (yazı, bulanık, düşük çözünürlük) `work\rejected.json` → tekrar indirilmez.
- [x] Temizlik: video bitince ara dosyalar silinir, `work\footage` 15 GB sınırı (`--keep-work` ile kapatılır).
- [x] Kaldığı yerden devam: her bölümün klip seçimi `videolar\<ad>\bolumler.json`; Whisper sonuçları ve
      kontrol sonuçları anında kaydedilir; onay sayfasındaki seçim `secim.json` (sayfa yeniden açılırsa hazır gelir).
- [x] Commons 429: orijinal yerine standart küçük resim genişliği (3840/1920/1280/960) isteniyor — çözüldü.
- [x] Paralel indirme (4 aynı anda): 103 indirme 5.9 dk; 1 bölüm toplam 7.4 dk (sabah 33 dk idi).
- [x] 15 dk'dan uzun videolarda sahne 25 sn (klip ihtiyacı yarıya iner). Tahmin: 1 saatlik video ~2-3 saat.
- [x] Antik/tarih kategorilerinde modern yolcu gemisi yasak görünüm.
- [ ] Sıradaki: ilk uzun (20-30 dk) gerçek video denemesi; Azure seslendirme.
- [x] GitHub'a gönderildi (8 Ekim).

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
