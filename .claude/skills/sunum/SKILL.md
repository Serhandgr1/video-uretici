---
name: sunum
description: Bir belgeyi (Word .docx, PDF, Markdown, .txt) animasyonlu, tasarlanmış bir sunum videosuna (MP4) çevirir. Kullanıcı "/sunum <dosya yolu>", "bu belgeyi sunuma çevir", "bu PDF'ten sunum videosu yap" gibi bir şey istediğinde kullan.
---

# /sunum: belgeden tasarlanmış sunum videosu

Amaç: belgeyi kelimesi kelimesine slayta dökmek değil, **tasarlanmış** bir sunum yapmak. Önemli olanı seç, uzun paragrafı tek cümleye indir, her bilgiye en uygun sahne türünü ver (tablo, kartlar, akış şeması, döngü, katmanlar, kod). Çizimi Remotion yapar (`remotion/src/SunumVeri.tsx`, kompozisyon `sunumveri`); sen sadece **sahne planını** (JSON) yazarsın.

Kalite örneği: `sunum/ORNEK_PLAN.json`. İşe başlamadan önce mutlaka oku: ton, uzunluk ve sahne türü seçimi oradaki gibi olmalı.

## Adımlar

1. **Kurulum kontrolü:** `remotion/node_modules/remotion` klasörü yoksa:
   ```
   cd remotion && npm install
   ```
   Python'da `pypdf` yoksa ve belge PDF ise: `python -m pip install pypdf`.

2. **Metni çıkar:**
   ```
   python -m uretici.sunum "<belge yolu>" --cikar
   ```
   Çıktı `sunum/<ad>/icerik.md` olur (`<ad>` = dosya adı). Bu dosyayı baştan sona oku. Dosya yolunda boşluk varsa tırnak içinde ver.

3. **Planı tasarla:** aşağıdaki kurallarla `sunum/<ad>/plan.json` dosyasını yaz.

4. **Kontrol kareleri:**
   ```
   python -m uretici.sunum "<belge yolu>" --plan sunum/<ad>/plan.json --kareler
   ```
   Her sahneden bir kare çizilir. `sunum/<ad>/kareler/kontrol.jpg` dosyasını Read ile aç ve bak:
   - Yazı taşıyor mu, ekranın altına inen bir şey var mı?
   - Sahne çok boş ya da çok kalabalık mı?
   - Tablolar okunuyor mu?

   Sorun varsa planı düzelt (metni kısalt, sahneyi böl, tür değiştir) ve tekrar çiz. **Kontrol etmeden videoya geçme.**

5. **Videoyu çiz:**
   ```
   python -m uretici.sunum "<belge yolu>" --plan sunum/<ad>/plan.json
   ```
   - Çıktı: `sunum/<ad>/<ad>.mp4`.
   - Video işlemcide çizilir; video süresinin yaklaşık 2 katı kadar sürer.
   - Uzun süreceği için arka planda çalıştır, bitince haber ver.

6. **Kullanıcıya bildir:**
   - videonun yolu ve süresi,
   - sahne sayısı ve ana akış (birkaç satır),
   - belgeden atladığın ya da kısalttığın önemli bir şey varsa onu dürüstçe söyle.

## Plan dosyası

```json
{"baslik": "Sunumun adı", "sahneler": [ {"tur": "kapak", ...}, ... ]}
```

| tur | Alanlar | Ne zaman |
|---|---|---|
| `kapak` | `ust` (küçük üst yazı, BÜYÜK HARF), `baslik` (`\n` ile iki satır), `alt` (ana mesaj, italik altın), `not` (tarih/yazar) | İlk sahne, her zaman |
| `bolum` | `no`, `baslik`, `alt` | Yeni ana bölüm (uzun sunumlarda; kısa sunumda gerek yok) |
| `maddeler` | `ust`, `baslik`, `maddeler` (3–6 madde; `"Kalın kısım::açıklama"` biçimi önerilir), `numarali` (adım adımsa true), `not` | Sıralı adımlar, kısa liste |
| `kartlar` | `ust`, `baslik`, `kartlar` [{`baslik`, `metin`, `kod`?}], `sutun` (2/3/4), `not` | 2–8 eşdeğer kavram, karşılaştırma, özellikler |
| `tablo` | `ust`, `baslik`, `basliklar` [], `satirlar` [[...]], `genislik` ("1fr 2fr 1fr"), `kod_sutun` (komut/yol sütununun sırası, yoksa -1), `not` | Gerçekten satır/sütun olan bilgi; en fazla 6–8 satır, 3–4 sütun |
| `kod` | `ust`, `baslik`, `dosya` (pencere başlığı), `kod` (en fazla ~14 satır), `yan` [{`baslik`, `metin`}] (sağda 1–2 kart), `not` | Komut, yapılandırma, dosya örneği; harf harf yazılır |
| `akis` | `ust`, `baslik`, `dugumler` [{`baslik`, `metin`}] (2–5 kutu, soldan sağa oklarla), `not` | Bir sürecin ya da verinin yolu (A → B → C) |
| `dongu` | `ust`, `baslik`, `adimlar` [3–7 kısa kelime], `orta` (ortadaki kısa not) | Tekrarlayan iş akışı |
| `katmanlar` | `ust`, `baslik`, `katmanlar` [{`baslik`, `metin`}] (2–4), `not` | Kademeli yapı, öncelik sırası, "önce bunu, sonra bunu" |
| `kapanis` | `baslik` (ana mesaj, `\n` olabilir), `alt`, `kaynak` | Son sahne, her zaman |

Her sahneye `"sure": 20` gibi saniye yazılabilir. Yazılmazsa süre yazı miktarından otomatik hesaplanır (okuma hızı ~2,6 kelime/sn, en az 8, en fazla 45 sn).

## Tasarım kuralları (kaliteyi bunlar belirler)

- **Önce ana mesajı bul.** Belgenin tek cümlelik özü kapaktaki `alt`'ta ve kapanışta yer alsın (örnek: "Modeli değil, projeyi hazırlayın.").
- **Uzunluk:** genelde 12–25 sahne, 6–12 dakika. Belge kendi bir sunum akışı öneriyorsa ona uy.
- **Kısalt, ama uydurma.** Her cümle belgede olan bir bilgiye dayanmalı. Sayı, ad, komut belgeden birebir alınır. Belgede olmayan bir şey ekleme.
- **Yazı sınırları** (taşmaması için):
  - Sahne başlığı ≤ 45 karakter.
  - Madde ≤ 110 karakter.
  - Kart metni ≤ 110 karakter.
  - Tablo hücresi ≤ 60 karakter (komut hücresi ≤ 75).
  - `not` ≤ 160 karakter.
- **Türleri çeşitlendir.** Arka arkaya üç `maddeler` olmasın. Bir süreç anlatılıyorsa `akis`, kavramlar karşılaştırılıyorsa `kartlar`, gerçek tablo varsa `tablo`, kod ya da komut varsa `kod` kullan.
- **`ust`** sahnenin hangi bölüme ait olduğunu gösterir (ör. `"2 · VS CODE"`); izleyiciye yol haritası verir.
- **`not`** sahnenin altındaki altın renkli tek cümle: kilit uyarı, kaynak ya da "neden önemli".
- **Kapanışta** ana mesaj tekrar edilir, kaynaklar `kaynak` alanına tek satırda yazılır.
- **Türkçe karakterler** (ç, ğ, ı, ö, ş, ü) olduğu gibi yazılır. JSON'da çift tırnak içindeki tırnak `\"` ile yazılır.
- **Belgenin dilinde** yaz. İngilizce belge İngilizce sunum olur.

## Hızlı (otomatik) mod

Kullanıcı tasarım istemiyorsa ya da sadece bir taslak gerekiyorsa:
```
sunum_yap.bat "<belge yolu>"
```
Bu mod belgenin yapısını (başlık, liste, tablo, kod) olduğu gibi sahnelere çevirir, özetlemez. `--sadece-plan` ile üretilen `sunum/<ad>/plan.json` senin için iyi bir başlangıç taslağı da olabilir.

## Dikkat

- Çizim **işlemcide** yapılır; ekran kartını kullanma.
- Bu araç video üretim boru hattından bağımsızdır; `make_video.py`'ye ve Remotion sahne önbelleğine dokunmaz. `SunumVeri.tsx` ile `Sunum.tsx` önbellek anahtarının dışında tutulur.
- Ayrıntılı kullanım: `SUNUM_KILAVUZU.md`.
