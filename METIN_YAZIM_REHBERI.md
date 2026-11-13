# Derin Zaman — Metin Yazım Rehberi

Bu rehber bir videonun metninin (`.txt`) baştan sona nasıl yazıldığını anlatıyor:
- kanalın dili,
- hikâyenin iskeleti,
- seslendirme kuralları,
- metindeki her işaretin (`[SETTINGS]`, `[SECTION]`, `[gorsel:]`, `[remotion:]`, `§N / 100§`, `[PAKET]`) ne işe yaradığı ve kodun onu nerede okuduğu.

Metin aynı anda iki iş görüyor:
1. Seslendirilecek anlatım.
2. Görüntü, kurgu ve YouTube paketi için talimatlar.

Köşeli parantez içindeki satırlar **asla okunmaz**. Onları kod okur.

> Kısa yol: yeni bir metne başlarken `mars_cocuk.txt` (hikâye) ya da `bilim_100_gizem_v2.txt` (100 bilgi) dosyasını kopyalayıp üzerinden yazmak en güvenlisi.

---

## 1. Kanalın dili ve tonu

**Kanal:** Derin Zaman Belgeselleri (@derinzamanli). Uyku belgeseli kanalı: izleyici çoğu zaman yatakta, ışık kapalı, düşük seste dinliyor. Ama herkes uyumak için gelmiyor; bir kısmı sadece merak ediyor.

| Kural | Neden |
|---|---|
| **Sakin, sıcak, akan bir anlatım.** Cümleler orta uzunlukta, ritmi yavaş. | Uykuya geçişi bozmamak. |
| **"Siz" dili** (Mars'ta "siz", 100 bilgide "biz/siz"). | İzleyiciyi hikâyenin içine almak. |
| **Merak var, gerilim yok.** Korku, şiddet, felaket betimlemesi yok. | Uyku kanalı; ani heyecan uyandırır. |
| **Somut benzetmeler:** "Kıtalar tırnaklarımızın uzadığı hızla hareket eder", "Dünya'nın tarihi bir güne sığsaydı". | Büyük sayıları hissettirmek. |
| **Bilinmeyeni dürüstçe söylemek:** "Bunu kimse bilmiyor", "bu bir tahmin". | Bilim kanalı güvenilir olmalı. Mars metninde bu kural özellikle uygulandı. |
| **Nefes egzersizi, beden taraması, "rahatlayın" komutları yok.** | Kullanıcı kararı (13 Ekim): "Konuya geçelim, her gelen uyumak için gelmiyor." |
| **Kapanışta özet yok.** Video karanlığa, yıldızlara, iyi uykulara doğru erir. | Özet dinleyeni uyandırır. |

---

## 2. Videonun iskeleti

### 2.1 İlk dakika (en önemli kısım)
- **İlk cümle kanca:** izleyicinin kendi hayatına dokunan şaşırtıcı bir bilgi ya da sahne. Videonun vaadi ilk 15 saniyede söylenir.
  - Örnek: *"Bir gün Mars'ta bir bebek doğacak. Gözlerini açtığında göreceği ilk ışık kızıl bir çölün üstünden süzülen soluk bir güneş ışığı olacak."*
  - Örnek: *"Şu anda bu sesi duyan beyninizde seksen altı milyar sinir hücresi çalışıyor..."*
- **"Hoş geldiniz" karşılaması yok.** (29 Ekim kararı: izleyicilerin %70'i ilk dakikada çıkıyordu; rakip doğrudan hikâyeyle açıyor.)
- **Abone ve yorum cümlesi ilk dakikada yok.** Bir kez, yumuşakça **2. bölümün başında** söylenir:
  > *Bu tür sakin yolculukları seviyorsanız kanala abone olabilirsiniz. Bu gece bizi nereden dinlediğinizi de yorumlara yazabilirsiniz. Sabah hepsini okuyacağım.*
- İlk görüntü başlığın ve kapağın vaadiyle aynı olmalı (Nefertiti'de büst, Mars'ta kubbe).

### 2.2 Gövde
- **Bölümler:** 8–10 bölüm. Her bölüm 4–5 dakika, kendi başlığı (`chapter:`) var. YouTube'da bölüm olarak görünür.
- **Paragraflar:** her paragraf yaklaşık 60–95 kelime, tek bir fikir. Paragraf = görüntü birimi (bkz. `[gorsel:]`).
- **100 bilgi formatı:**
  - Her bilgi bir paragraf.
  - Başında ekranda görünen ama okunmayan `§N / 100§` sayacı var.
  - Bilgi şu sırayla yazılır: önce şaşırtıcı gerçek, sonra açıklama, en sonda **sakin bir betimleme cümlesi**. Örnek: *"...Belki şu anda bile, bu görünmez madde odanızın içinden sessizce geçip gidiyor."*
- **Hikâye formatı (Mars, Nefertiti):** kronolojik akış, her bölüm bir hayat evresi ya da olay.

### 2.3 Kapanış
- Son bölümün son 2–3 paragrafı yavaşlar: gece, yıldızlar, sessizlik, *"İyi uykular. İyi geceler."*
- Özet, "bu gece neler öğrendik" ya da abone çağrısı yok.

### 2.4 Uzunluk
- Klon sesimiz duraklamalarla birlikte **dakikada yaklaşık 105 kelime** okuyor (Firavun 2752 kelime = 27 dk, Nefertiti 5097 kelime = 47:51).

| Hedef süre | Kelime |
|---|---|
| 30 dk | ~3.200 |
| 35 dk | ~3.700 |
| 45 dk | ~4.700 |

- Kelime sayısını yazdıktan sonra ölç, tahmin etme. Köşeli parantezli satırları sayma.

---

## 3. Seslendirme kuralları (klon ses için yazmak)

Ses, kullanıcının kendi sesinden klonlanmış yerel bir model (Chatterbox) ile okunuyor. Model **her cümleyi ayrı okur** ve bazı şeyleri bozar. Bu kurallar dinleyerek bulundu; **kullanıcının kulağı Whisper'dan önce gelir.**

| Yapma | Yap | Neden |
|---|---|---|
| Rakam: `1977`, `690.000` | Yazıyla: *bin dokuz yüz yetmiş yedi* | Model rakamları yanlış ya da İngilizce okuyor. |
| Üç nokta `...` | Nokta, yeni cümle | Kod `...` için ayrı sessizlik koyar; klon seste tuhaf duruyor. |
| Bol virgül | Az virgül | Ses virgülde de cümle sonundaki kadar duruyor (~0,45 sn), cümle kopuk geliyor. |
| Kısa tekrar: *"an an"* | *"an be an"*, *"yavaş yavaş"* | "an an" → "anan" okundu (Bilim, 3 Kasım). |
| Cümleye *"Ve"* ile başlamak | Bağlacı at ya da cümleyi birleştir | Ritim bozuluyor. |
| *"paylaş-"* kelimeleri | Başka kelime | Eski ses hep bozuk okudu. |
| Yabancı isim (Borchardt, Oumuamua) | Türkçe okunuşla ya da tarifle: *"yıldızlararası bir cisim"* | Model yabancı telaffuza kayıyor. |
| Çok soru cümlesi | Az soru, gerekirse bildirme cümlesine çevir | Soru tonu düz çıkabiliyor. Daha yüksek vurgu (0,65) Bilim'de tek cümlede elle denendi ve beğenildi, ama **otomatik değil**. |
| Çok kısa cümle parçaları (*"Sessizce."*) | Tam cümle | Tek kelimelik cümleyi model bozuyor ya da yutuyor. |

- **Telaffuz sözlüğü:** `telaffuz.txt` (`kelime = okunuş`). Seslendirme sonrası Whisper kontrolü yanlış duyduğu kelimeleri raporlar (`videolar\<ad>\telaffuz_raporu.txt`). Klon seste heceleme otomatik uygulanmaz; sorunlu kelimeyi metinde değiştirmek daha güvenli.
- **Paragraf arası** 2,5 sn, **bölüm sonu** 3 sn sessizlik otomatik eklenir. Elle boşluk koymaya gerek yok.

---

## 4. Dosyanın yapısı (baştan sona)

```text
MARS'TA DOĞAN İLK ÇOCUK DÜNYA'YI NEDEN HİÇ GÖREMEYECEK?          ← 1. satır: başlık (okunmaz)
(Uyku dostu seslendirme. ... notlar ...)                            ← parantezli satır: not (okunmaz)

[PAKET baslik: ... ]                                                ← YouTube paketi (okunmaz)
[PAKET kapak: Asla / Dönemez]
...

[SETTINGS | category: sleep_space | source: nasa,esa,pixabay,images | look: ... | tts: yerel]

[SECTION 1: THE FIRST BREATH | chapter: İlk Nefes | id: mars-dogum | video_queries: mars surface, ... | look: ... | ambient_audio: soft cosmic drone]

[gorsel: a small glowing habitat dome alone on the red plains of Mars at dawn | ara: mars habitat, mars base]
Bir gün Mars'ta bir bebek doğacak. ...                              ← OKUNAN PARAGRAF

[gorsel: ... | ara: ...]
[remotion: karakter yas=34 kask=evet konum=sag hareket=dur]          ← bu paragraf bir Remotion sahnesi olur
Sizin hikâyeniz doğmadan çok önce başlıyor. ...

[SECTION 2: ...]
...
```

**Genel kurallar** (kod: `uretici/metin.py` → `parse_script`):
- Dosya **UTF-8** kaydedilir.
- **Boş satır = yeni paragraf.** Paragrafın içinde satır kırılabilir ama boş satır bırakma.
- Köşeli parantez tek satırda açılıp kapanmalı: `[ ... ]`.
- İlk `[SECTION]` satırından önceki her şey (başlık, notlar) okunmaz.
- `(...)` ile başlayıp biten satır her yerde okunmaz (sahne notu).
- `**kalın**` gibi Markdown işaretleri temizlenir, sorun değil.

---

## 5. `[SETTINGS | ...]` — videonun genel ayarları

Bir kez, ilk bölümden önce yazılır. `anahtar: değer` çiftleri `|` ile ayrılır. **Her komut satırı seçeneği burada da yazılabilir**: tire yerine alt çizgi kullanılır (`max-stills` → `max_stills`). Komut satırında verilen değer metindekini ezer.

| Anahtar | Örnek | Ne yapar |
|---|---|---|
| `category` | `sleep_space` | Hazır kural seti. Seçenekler: `sleep_space` (uzay/bilim), `nature`, `history`, `ancient`, `egypt`, `prehistory`, `modern`. Arama terimleri, yasak nesneler, parlaklık, müzik tarzı, Shorts etiketleri buna göre gelir. Yazmazsan metinden tahmin edilir. |
| `source` | `pixabay,nasa,esa,webb,eso,images` | Görüntü kaynakları. `images` = NASA fotoğrafları, `commons_images` = Wikimedia Commons (tarih/sanat), `esa/webb/eso` = uzay ajansı videoları (ekranda kaynak yazısı ister). |
| `look` | `a planet glowing softly in deep space, ...` | Görüntüler **nasıl görünmeli**. İngilizce. CLIP her klibi buna göre puanlar. |
| `not_look` | `cities, cars, text, ufo, people` | **Nasıl görünmemeli.** İngilizce. Görülen bir hatayı buraya eklemek en hızlı çözüm (Güneş Sistemi'nde UFO çıktıktan sonra `ufo, flying saucer` eklendi). |
| `forbid` / `allow` | `forbid: ucak, araba` | Nesne tespiti (RT-DETR) ile ekranda olmaması gerekenler; `allow` kategori yasağını kaldırır. |
| `people` | `none` / `crowd` / `allow` | İnsan görüntüsü kuralı. |
| `max_stills` | `6` | Bir bölümde en fazla kaç fotoğraf (geri kalanı video). |
| `mix_stills` | `yes` | Videolarla fotoğrafları karıştır. |
| `max_brightness`, `max_highlights` | `130`, `250` | Çok parlak klipleri eleme sınırları (uyku için karanlık tercih edilir). |
| `tts` | `yerel` | Ses motoru. `yerel` = klon ses (şu anki standart). `edge`/`azure` eski Giuseppe sesi. |
| `kurgu` | `remotion` | Kurgu katmanını açar (bkz. §8). |
| `ai_style` | `cinematic film still, photorealistic, 1970s NASA photograph, ...` | Yapay zekâ görsellerinin tarzını bu video için elle belirler (bkz. §7.1). Yazmazsan kategorinin tarzı kullanılır. |
| `rate`, `para_pause`, `music_db` ... | | Herhangi bir `make_video.py` seçeneği. |

---

## 6. `[SECTION n: BAŞLIK | ...]` — bölüm başlığı

```text
[SECTION 3: A DAY ON MARS | chapter: Mars'ta Bir Gün | id: mars-gun | video_queries: mars sunset, mars blue sunset, mars sky | look: a blue sunset over the hills of Mars | ambient_audio: soft cosmic drone]
```

| Alan | Ne yapar | Not |
|---|---|---|
| `SECTION n: BAŞLIK` | İngilizce iç başlık. Numara sırayı etkilemez. | |
| `chapter:` | **YouTube bölüm adı** (Türkçe). Açıklamadaki `0:00 İlk Nefes` satırları buradan gelir. | 100 bilgide `(Gizem 1-10)` gibi aralık eklenir. |
| `id:` | Bölümün sabit kimliği. Klip seçimin (`secim.json`) bu kimlikle hatırlanır. | Başlığı sonradan değiştirsen bile seçim kaybolmaz. Her zaman yaz. |
| `video_queries:` | Bölüm için stok sitelerde aranacak İngilizce terimler. | Kısa, sitelerin kullandığı kelimeler: `mars surface`, `solar flare`. |
| `look:` | Bu bölüme özel görünüm tarifi. | `[SETTINGS] look`'un üstüne eklenir. |
| `ambient_audio:` | Ortam sesi arama terimi. | Klon seste varsayılan olarak kapalı (`--ambient-db 0`). Yazmak zararsız. |

---

## 7. `[gorsel: ... | ara: ...]` — paragrafın görüntü notu

```text
[gorsel: the earth as a tiny bright dot in the night sky of Mars above the horizon | ara: earth from mars, earth seen from mars, mars night sky]
O ilk gece anneniz sizi kucağına alıp küçük pencerenin önüne götürüyor. ...
```

**Okunmaz.** Altındaki paragrafa ait. Her paragrafın üstüne bir tane yazılır.

- **`gorsel:` kısmı:** İngilizce, tam bir sahne tarifi.
  - Montajda CLIP modeli seçilen klipleri bu nota göre paragraflara dağıtır (`montaj.match_paragraphs`).
  - Onay sayfasında paragrafın altında gösterilir; "Bu paragraf için bul" ve "Yapay zeka ile üret" düğmeleri bu notu kullanır.
  - Paragrafta Remotion sahnesi varsa, arka plan olarak bu nota en çok benzeyen seçili görsel kullanılır.
- **`ara:` kısmı:** stok sitelerde aranacak 2–4 kısa İngilizce terim (`parker solar probe, solar probe`).
- Notu olmayan paragraf bir öncekinin notunu devralır.
- 8 saniyeden kısa paragraf görüntü bakımından bir öncekiyle birleştirilir (`MIN_PARA`).
- **İpucu:** yapay zekâ görseli gerekecek sahnelerde (antik göz makyajı, Mars'ta bir çocuk) notu ayrıntılı yaz; FLUX bu notu çizer.

### 7.1 Yapay zekâ görselleri: not + tarz

Bir paragraf için yapay zekâ görseli çizilirken FLUX'a giden yazı iki parçadır (kod: `uretici/ai_gorsel.py`, `use_style`):

1. **Sahne:** paragrafın `[gorsel:]` notu (ne çizilecek).
2. **Tarz:** bütün videoda aynı kalan görünüş cümlesi (ışık, renk, film havası). Bütün görseller aynı filmden çıkmış gibi durur.

Tarz `[SETTINGS] category`'ye göre seçilir:

| Kategori | Tarz |
|---|---|
| `sleep_space` | Bilim belgeseli, gerçekçi uzay giysileri ve yaşam alanları, doğal ışık, pas kırmızısı ve derin mavi |
| `egypt` | Antik Mısır (MÖ 1300), yağ lambası ve gün batımı ışığı, toprak renkleri |
| `ancient` | Antik dünya, yağ lambası ışığı |
| `history` | Tarihi dönem, mum ve pencere ışığı |
| `nature` | Doğa belgeseli, doğal ışık |
| `prehistory` | Tarih öncesi Dünya, sisli hava |
| `modern` | Günümüz, doğal ışık |

Hepsinin sonunda "yumuşak gölge, ayrıntı, yazı yok, filigran yok" var. Tek bir video için `[SETTINGS | ai_style: ...]` ile değiştirilebilir.

**Not yazarken:**
- **Sahneyi** anlat (ne, nerede, hangi açıdan). Işığı ve rengi tekrar yazmaya gerek yok, tarz ekliyor.
- **Tekrar eden karakter** her notta aynı tarifle yazılır: Mars çocuğu = `a child in an orange jumpsuit ..., seen from behind, face not visible`.
- **Yüz istemiyorsan** "seen from behind, face not visible" yaz. FLUX bazen yine yüz çizer; o zaman onay sayfasında yeniden çizdir.
- **İnsan içeren yapay zekâ görselleri için** `[SETTINGS] people: crowd` olmalı.

⚠ 13 Kasım'a kadar her videoya Mısır tarzı ekleniyordu. Mars denemesinde mum ve piramit çizilmesinin sebebi buydu.

---

## 8. `[remotion: ...]` — hareketli grafik sahnesi

```text
[gorsel: the sun corona glowing during a total solar eclipse | ara: solar eclipse corona]
[remotion: karsilastirma baslik="Taç yüzeyden sıcak" a="Güneş'in yüzeyi" a_deger=5500 a_metin="yaklaşık 5.500 °C" b="Taç" b_deger=1000000 b_metin="1 milyon °C üstü" log=evet not="Nedeni tam bilinmiyor."]
§30 / 100§ Güneş'in yüzeyinin sıcaklığı yaklaşık beş bin beş yüz derecedir. ...
```

**Ne olur:**
- Bu satırın altındaki paragraf, video boyunca **tek bir Remotion sahnesi** olur.
- Sahnenin arka planı o paragraf için seçtiğin görsellerden `[gorsel:]` notuna en çok benzeyeni olur. O paragrafın diğer görselleri gösterilmez.
- Sahne paragraf süresi kadar sürer ve sesle eşleşir.
- Bölümün kısa giriş cümlesi bu paragrafla birleşirse, giriş okunurken sadece arka plan görünür; grafik bilgiyle birlikte başlar (`bas`).

**Teknik:**
- Kod: `make_video.py` (sahne bölümü), `uretici/remotion_sahne.py`, `remotion/src/`.
- Sahne işlemcide çizilir, ekran kartı kullanılmaz.
- Çıktı `work/footage/rm_<hash>.mp4` olarak saklanır; aynı sahne bir daha çizilmez.

**Yazım:**
- `tür anahtar=değer anahtar="boşluklu metin"`.
- Metinler çift tırnakta. Kesme işareti (`Güneş'in`) tırnak içinde sorunsuz.
- Sayılar tırnaksız. Evet/hayır için `evet`.
- `stil=0|1|2` renk ve yerleşimi değiştirir (yeni şablonlar).

### 8.1 Şablonlar

| Tür | Ne görünür | Anahtarlar | Ne zaman |
|---|---|---|---|
| `sayac` | Büyük sayı sıfırdan sayar | `deger`, `birim`, `on` (ön ek, ör. `%`), `ondalik`, `baslik`, `not` | Tek çarpıcı sayı: 13,8 milyar yıl, 690.000 km/saat |
| `karsilastirma` | İki çubuk büyür | `a`, `a_deger`, `a_metin`, `b`, `b_deger`, `b_metin`, `log=evet` (çok farklı büyüklükler), `figur=evet`, `baslik`, `not` | İki değer kıyası |
| `dalga` | Bir noktadan yayılan halkalar | `baslik`, `not`, `x`, `y` (0–1) | Titreşim, sinyal, bağlantı |
| `karakter` | Yüzsüz, tombul, tek renkli figür; arka plan bulanık ve koyu | `yas` (0–18), `hareket=dur/yuru/zipla/bak/el`, `kask=evet`, `ince=evet`, `konum=sol/orta/sag`, `boyut`, `renk=turuncu/mavi/altin/beyaz/yesil`, `etiket="..."`, `net=evet` (arka planı bulanıklaştırma) | Hikâye videolarında kişi (Mars çocuğu turuncu, Dünya'dakiler mavi). Örnek: `videolar\sablon_deneme\figur_deneme.mp4` |
| `yorunge` | İki gezegen yörüngede, aralarında çizgi | `baslik`, `not` | Mesafe, gecikme |
| `baslik` | Ortada bölüm kartı | `baslik`, `ust` | Bölüm açılışı (az kullan) |
| `boyut` | İki şekil gerçek oranında büyür | `a`, `a_deger`, `a_metin`, `b`, `b_deger`, `b_metin`, `alan=evet`, `stil` | Boyut kıyası: Kırmızı Leke ve Dünya |
| `halka` | Halka bir yüzdeye kadar dolar | `deger` (0–100), `metin`, `not`, `stil` | Oranlar: %70 karanlık enerji |
| `noktalar` | 100 nokta, bir kısmı yanar | `toplam`, `vurgu`, `metin`, `stil` | "Her 10 kişiden 1'i solak" |
| `zaman` | Zaman çizgisi, işaretler sırayla gelir | `olaylar="1977:Vay! sinyali\|2017:Yıldızlararası cisim"`, `stil` | Tarihler, sıralı olaylar |
| `isaret` | Görselin bir noktasına halka ve not kartı | `x`, `y` (0–1), `etiket`, `alt`, `stil` | Görüntüdeki bir şeyi göstermek (grafik gibi durmaz) |
| `sinyal` | Akan çizgi, ortada ani sıçrama | `metin`, `not`, `stil` | Radyo patlamaları, sinyaller |
| `daktilo` | Not harf harf yazılır | `metin`, `alt`, `stil` (1 = kâğıt) | Kısa alıntı, not |
| `rota` | Görselin üstünde A'dan B'ye yol çizilir | `x1`, `y1`, `x2`, `y2`, `egri`, `bas_etiket`, `son_etiket`, `mesafe`, `stil` | Göç, yolculuk |

Yeni şablonların örnekleri: `videolar\sablon_deneme\yeni_sablonlar.mp4`. Kod: `remotion/src/Sablonlar.tsx`. Eski şablonlar: `remotion/src/Sahneler.tsx`.

### 8.2 Ne kadar, nerede kullanılır? (kullanıcı geri bildirimleri)
- **100 bilgi videosu:** sahne sadece sayı, oran ya da kıyas içeren bilgilerde; 100 bilgiden en fazla 30–40'ında.
- **Hikâye videosu:** grafik çok az. **Çizim figür (`karakter`) kullanılmaz**: kullanıcı 13 Kasım'da hikâyenin içinde "saçma" buldu.
  - Kişiler (Mars çocuğu, aile) **yapay zekâ görselleriyle** gösterilir.
  - Her sahnede aynı karakter tarifi: `a child in an orange jumpsuit ..., seen from behind, face not visible`.
  - Metinde `people: crowd` olmalı, yoksa insan içeren görseller elenir.
  - `karakter` sadece bilgi grafiklerinde düşünülebilir; karşılaştırma çubuklarının yanındaki küçük figürler (`figur=evet`) gibi.
- **Aynı türü arka arkaya iki bilgide kullanma.** Bilim'de 31 sahnenin 28'i sayaç ya da çubuktu ve kullanıcı "hep aynı kalıp" dedi. Türleri dağıt, `stil` değiştir.
- **Sahne yazısında "BİLGİ 12" yazma** (`ust=`). Sağ alttaki `12 / 100` sayacı zaten görünüyor.
- **Sayılar doğru olmalı.** Grafik metindeki bilgiyi tekrar eder ya da doğru bir ek bilgi verir; uydurma sayı yok.
- Ekrandaki yazılar kısa olsun (başlık 2–5 kelime, not tek cümle).

---

## 9. `kurgu: remotion` — bütün videonun kurgu katmanı

`[SETTINGS | ... | kurgu: remotion]` yazınca (ya da `--kurgu remotion`) grafik sahnelerinden bağımsız olarak bütün videoya şunlar uygulanır. Kod: `uretici/kurgu.py`, `remotion/src/Kurgu.tsx`.

- **2.5D derinlik hareketi** (sadece fotoğraflarda):
  - Fotoğrafın derinlik haritası çıkarılır (Depth Anything V2 Small, işlemcide, `modeller\derinlik\`).
  - Kamera süzülürken yakındaki şeyler uzaktakilerden daha çok kayar.
  - Video kliplere uygulanmaz.
- **Atmosfer:** bütün videonun üstünde çok hafif uçuşan toz ve kenar karartması (Remotion'un çizdiği 20 sn'lik döngü).
- **Işık sızması:** her iki bilgide bir (ya da her 4 kesmede bir), geçişin üstünde yumuşak sıcak bir ışık.

Ne zaman açılır: istenen her videoda. Maliyeti: kurgu adımı biraz uzar (Bilim, 43 dk: bölümler yaklaşık 28 dk).

---

## 10. `§N / 100§` — ekrandaki bilgi sayacı

```text
§28 / 100§ Venüs, Güneş sistemindeki gezegenlerin çoğunun aksine ters yönde döner. ...
```

- Paragrafın **en başına** yazılır.
- **Okunmaz.** Paragraf başladığında sağ altta 4 saniye görünür (`montaj.MARK_SECS`).
- 100 bilgi formatında her bilgide kullanılır. Kurgu katmanındaki ışık sızmaları da bu işaretlere göre yerleşir.

---

## 11. `[PAKET ...]` — YouTube paketi

Dosyanın başına yazılır. `paket_yap.bat` / `onayli_paket_yap.bat` okur (`uretici/paket.py`). Hepsi isteğe bağlı.

| Satır | Örnek | Ne olur |
|---|---|---|
| `[PAKET baslik: ...]` | `Mars'ta Doğan İlk Çocuk Dünya'yı Neden Hiç Göremeyecek? \| Uyurken Dinle Uzay Belgeseli 🌙` | YouTube başlığı (`YUKLEME.txt`). İlk 40 karakter telefonda görünür; kanca orada olmalı. Arama kelimeleri: uyku, uyurken dinle, belgesel. |
| `[PAKET kapak: Asla / Dönemez]` | | Kapak yazısı: en fazla 3 kelime, `/` = alt satır, başlığı tekrar etmez. |
| `[PAKET kapak_klip: nasa_xxx.mp4 @ 24]` | | Kapak resmi için klip ve saniye. |
| `[PAKET giris: ...]` | | Açıklamanın ilk paragrafı. Kanca + "bu gece..." + 🌙. |
| `[PAKET short: İlk kelimeler @38 = Short başlığı 🔴]` | | Her satır bir Short: o kelimelerle başlayan cümleden kesilir. `@38` = süre (sn). |
| `[PAKET etiketler: ...]` | | YouTube etiketleri. |
| `[PAKET yorum: ...]` | | Sabitlenecek yorum sorusu. |
| `[PAKET liste: Uzay Serisi]` | | Oynatma listesi. |

**Kapak kuralları** (kanal deneyimi):
- Sol tarafta büyük beyaz serif yazı, sağda büyük net bir obje, koyu sakin arka plan.
- Telefonda okunur olmalı.
- Bilim kapaklarına "UYKU BELGESELİ" yazılmaz.
- 100 bilgi serisinde kapakta "100" olur.

---

## 12. Shorts için ayrı kısa metin (`kisalar\`)

`kisa_yap.bat` ile yapılan Shorts kendi kısa metninden üretilir (`kisalar\kisa_X.txt`):
- Her `[SECTION]` tek cümle ve kendi görüntüsü.
- İlk bölüm soru (ekranın ortasında büyük).
- 30–35 sn, soru önce, duraklama yok, canlı ton.
- Sarı vurgulanacak kelimeler: `[SETTINGS | vurgu: ahududu, molekül]`.

Bitmiş uzun videodan otomatik kesilen Shorts için ayrı metin gerekmez (`[PAKET short:]`).

---

## 13. Seslendirmeden önce kontrol listesi

- [ ] İlk cümle kanca mı? Karşılama yok mu? Vaat ilk 15 saniyede mi?
- [ ] Abone/yorum cümlesi 2. bölümün başında, bir kez mi?
- [ ] Rakam kalmadı mı? `grep -n "[0-9]"` ile ara (köşeli parantezler ve `§` hariç).
- [ ] `...`, "Ve" ile başlayan cümle, "an an" gibi kısa tekrar, "paylaş" yok mu?
- [ ] Yabancı isimler Türkçe okunuşla mı?
- [ ] Her paragrafın üstünde `[gorsel: ... | ara: ...]` var mı?
- [ ] Her bölümde `chapter:` ve `id:` var mı?
- [ ] `[remotion:]` sayısı makul mü? Aynı tür arka arkaya geliyor mu? Sayılar doğru mu?
- [ ] Kelime sayısı hedef süreye uygun mu (~105 kelime/dk)?
- [ ] Kapanışta özet yok mu?
- [ ] Dosya UTF-8 mi?
- [ ] `--plan-only` ile bölümler ve paragraflar doğru okunuyor mu?

```text
video_yap.bat yeni_metin.txt --plan-only
```

---

## 14. Örnek dosyalar

| Dosya | Ne için örnek |
|---|---|
| `mars_cocuk.txt` | Hikâye formatı, `karakter` sahneleri, "siz" dili, bilinmeyenleri dürüst söyleme |
| `bilim_100_gizem_v2.txt` | 100 bilgi, `§N / 100§`, 31 grafik sahnesi, `kurgu: remotion` |
| `gunes_sistemi_100.txt` | 100 bilgi, uzay kaynakları, `not_look` ile UFO engeli |
| `nefertiti_35dk.txt` | Tarih biyografisi, Commons görselleri, yapay zekâ canlandırmaları |
| `remotion_deneme.txt` | En küçük Remotion denemesi (giriş + 3 bilgi) |
