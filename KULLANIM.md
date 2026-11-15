# Derin Zaman — Kullanım Kılavuzu

Bu kılavuz her komutun ne yaptığını, nereye ne ürettiğini, hangi dosyayı okuduğunu ve bir sorun çıkınca ne yapılacağını anlatıyor.

- Metin nasıl yazılır: `METIN_YAZIM_REHBERI.md`.
- Teknik ayrıntı (kod, önbellek, mimari): `PROJE_REHBERI.md`.

_Son güncelleme: 13 Kasım 2026. Eski `KULLANIM.txt` artık buraya yönlendiriyor._

---

## 0. Başlamadan

- Komutlar **proje klasöründe** çalıştırılır. Komut penceresini (cmd ya da VS Code terminali) açıp:
  ```bat
  cd C:\Users\Gaming\Desktop\pykurulum_v2
  ```
- Metin dosyası proje klasöründe durur (örnek: `mars_cocuk.txt`), UTF-8 kaydedilir.
- Her video kendi klasörüne çıkar: `videolar\<metin_adı>\` (metin `mars_cocuk.txt` ise `videolar\mars_cocuk\`).
- Ekran kartını kullanan adımlar:
  - seslendirme (klon ses),
  - yapay zekâ görselleri.

  Bunlar çalışırken oyun oynama. Hemen durdurmak için `ai_durdur.bat`.
- Uzun işler bilgisayarı yavaşlatmasın diye düşük öncelikle çalışır.
- Bir iş yarıda kalırsa **aynı komutu yeniden çalıştır**: biten kısımlar atlanır.

---

## 1. Yeni video: önerilen yol

```bat
onayli_paket_yap.bat yeni_metin.txt
```

Sırasıyla şunlar olur (her adım bitince `videolar\<ad>\paket_durum.json`'a yazılır):

| Adım | Ne olur | Süre (40 dk video) | Ekran kartı |
|---|---|---|---|
| 1. Seslendirme | Metin senin klon sesinle okunur. Arka planda Whisper telaffuzu dinler. | 1–2,5 saat | Evet |
| 2. Görüntü | Klipler aranır ve kontrol edilir; zayıf paragraflar için yapay zekâ görseli çizilir; **tarayıcıda onay sayfası açılır** | Arama 30–60 dk + senin seçimin | Görsel çizerken evet |
| 3. Montaj | Ses + seçtiğin görüntüler + müzik + (varsa) Remotion sahneleri ve kurgu katmanı; son kontrol | 40–90 dk | Hayır |
| 4. Shorts | `[PAKET short:]` satırlarından ya da en çarpıcı cümlelerden dikey Shorts | 10–20 dk | Hayır |
| 5. Kapak ve YUKLEME.txt | Kapak resmi + başlık, açıklama, etiketler, ayarlar | 1 dk | Hayır |

**Bitince yapılacaklar:**
- `videolar\<ad>\` klasöründe videoya, kapağa ve `shorts\` klasörüne bak.
- `YUKLEME.txt`'yi aç; başlık, açıklama ve etiketleri oradan kopyala.
- `kontrol_sayfasi.html` videonun her 3 saniyesinden bir kare gösterir; hızlı göz atmak için iyi.

**Seslendirme sürerken görüntü aramasını önden yapmak** (zaman kazandırır, ekran kartı kullanmaz):
```bat
python -m uretici.on_arama --script yeni_metin.txt
```
Görüntü adımı başlayınca kendi durur; bulduklarını hazır bırakır.

**Tam otomatik** (onay sayfası açılmaz, klipleri program seçer):
```bat
paket_yap.bat yeni_metin.txt
```

---

## 2. Onay sayfası (görüntü seçimi)

Görüntü adımında tarayıcıda açılır. Kapatırsan seçimin kaybolmaz; komut yeniden çalışınca kaldığı yerden açılır.

**Sayfada yapabildiklerin:**
- **Bölüm sesi:**
  - Her bölümün sesini dinleyebilirsin.
  - Beğenmezsen **"Bu bölümü yeniden seslendir"**.
- **Kartlar:**
  - **Yeşil** = videoda, **gri** = yedek. Karta tıkla: ekle/çıkar. Üzerine gelince önizleme oynar.
  - **⤢** = klibi gerçek çözünürlükte büyük izle (Esc ile kapat).
  - Uzun kliplerde **"goster:"** menüsü: 15 / 20 / 30 / 45 / 60 sn ya da tamamı.
- **Paragraflar:**
  - Her paragrafın altında `[gorsel:]` notu ve **o paragrafa ait seçilen görseller** var. Seçtiğin sıra = videodaki sıra (◀ ▶ ile değiştir).
  - Paragrafın süresine yetecek kadar görüntü yoksa uyarı çıkar.
  - **"Bu paragraf için bul"**: paragrafın `ara:` terimleriyle yeni adaylar arar.
  - **"Yapay zeka ile üret"**: paragrafın notundan FLUX ile görsel çizer. Ekran kartında görsel başına yaklaşık 1 dk.
    - Çizilen yazı: paragrafın `[gorsel:]` notu + videonun kategorisine göre bir tarz cümlesi (uzayda bilim belgeseli, Mısır'da yağ lambası ışığı...). Tarzı değiştirmek için metne `[SETTINGS | ai_style: ...]` yazılır; ayrıntı `METIN_YAZIM_REHBERI.md` §7.1.
    - Beğenmediğin görseli (yüz görünüyor, yanlış dönem) aynı düğmeyle yeniden çizdir; her basışta farklı bir görsel çıkar.
  - **"Paragrafa ata"**: bölümün genel adaylarından birini bir paragrafa bağlar.
- **Bölüme ekleme:**
  - **"Daha fazla klip bul"**: bölüm terimleriyle ya da kutuya yazdığın İngilizce terimle (`crab nebula hubble`) arar.
  - **"Kendi videomu / fotoğrafımı ekle"**: bilgisayarından dosya. Lisansı senin sorumluluğunda; son kontrol onu değiştirmez.
- **Müzik:** en üstte dinlenir. "Müzik olsun" işaretini kaldırırsan müziksiz olur.
- **Önceki videolardan klipler:** kesik çizgili "Daha önce kullandıklarımız" satırında çıkar. HDD takılıysa arşivdekiler de görünür.
- **"Onayla ve videoyu üret"**: seçim `secim.json`'a yazılır, montaj başlar.

---

## 3. Komutların hepsi

### Üretim

| Komut | Ne yapar | Ne üretir | Okuduğu |
|---|---|---|---|
| `onayli_paket_yap.bat metin.txt` | Her şey, onay sayfalı | Video + Shorts + kapak + YUKLEME.txt | Metin, `[PAKET]` satırları |
| `paket_yap.bat metin.txt` | Her şey, otomatik seçimle | Aynı | Aynı |
| `onayli_video_yap.bat metin.txt` | Ses + onay sayfası + montaj (Shorts ve kapak yok) | `videolar\<ad>\<ad>.mp4` | Metin |
| `video_yap.bat metin.txt` | Tam otomatik video (eski yol) | Aynı | Metin |
| `seslendir.bat metin.txt` | **Sadece ses** + telaffuz kontrolü | `ses\ses_tam.wav`, `ses\bolum_NN.wav`, `telaffuz_raporu.txt` | Metin, `telaffuz.txt` |
| `goruntu_bul.bat metin.txt` | **Sadece görüntü** seçimi (onay sayfası), video yapmaz | `secim.json`, `bolumler.json` | Metin, ses süreleri |
| `muzik_yap.bat metin.txt` | İsteğe bağlı; müziği önceden hazırlar | `muzik\muzik.m4a` (kendi müziğini de buraya koyabilirsin) | — |
| `montaj.bat metin.txt` | **Sadece montaj**: kayıtlı ses + seçim + müzik → video (arama ve sayfa yok) | Video, açıklama, raporlar | Ses önbelleği, `secim.json` |

`paket` adımları yeniden çalıştırınca atlanır. Hepsini baştan yapmak için: `paket_yap.bat metin.txt --yeniden`. Metin değişirse paket kendiliğinden baştan başlar.

### Shorts, kapak, yardımcılar

| Komut | Ne yapar |
|---|---|
| `shorts_yap.bat metin.txt` | Bitmiş videodan dikey Shorts. `--count 6` (kaç tane), `--pick 2,5,9` (`shorts\adaylar.txt`'teki numaralar). Çıktı: `videolar\<ad>\shorts\` |
| `kisa_yap.bat kisalar\kisa_X.txt` | Kendi kısa metninden Short. Önce `seslendir.bat` ve `goruntu_bul.bat` aynı dosyayla çalışmalı. |
| `kapak_yap.bat <video_klasörü> --clip <dosya> --at <sn> --text "Kelime\|Kelime"` | Videodaki bir kareden kapak (+ telefon önizlemesi). |
| `gorsel_yap.bat "an ancient Egyptian cat statue at night"` | Tek yapay zekâ görseli → `benim_uretimlerim\` |
| `ses_yap.bat "metin"` ya da `ses_yap.bat dosya.txt` | Kendi sesinle tek bir ses dosyası → `benim_uretimlerim\` |
| `sunum_yap.bat "belge.docx"` | Word/PDF/Markdown belgeden animasyonlu sunum videosu (video üretiminden bağımsız). Tasarlanmış sunum için Claude Code'da `/sunum belge.pdf`. Ayrıntı: `SUNUM_KILAVUZU.md` |
| `ai_durdur.bat` | Yapay zekâ görsel üretimini hemen durdurur (ekran kartı boşalır). Çizilenler kalır. |
| `temizle.bat` / `temizle.bat --hepsi` | Disk temizliği (bkz. §7) |
| `arsivle.bat <video_adı> ...` | Yayınlanmış videoyu HDD'ye taşır (bkz. §7) |

**Çizim kapaklar** (FLUX ile çizilmiş, altın serif yazılı; Firavun, Nefertiti, Güneş Sistemi): `uretici\kapak_tarih\` içinde elle hazırlanır. `ciz.py` çizer, `kapak_tarih.py` yazıyı basar. Her yeni video için oraya bir blok eklenir; bunu Claude'a yaptır.

---

## 4. Sık kullanılan ek ayarlar

Komuttan sonra yazılır, örnek: `montaj.bat metin.txt --sections 1`. Aynı ayarlar metindeki `[SETTINGS]` satırına da yazılabilir (tire yerine alt çizgiyle).

| Ayar | Ne yapar |
|---|---|
| `--plan-only` | Video yapmaz: bölümleri, terimleri, tahmini süreyi gösterir. **Yeni metinde ilk iş.** |
| `--sections 1` / `1-3` / `2,5` | Sadece bu bölümler (deneme için). Çıkan video sadece o bölümlerden oluşur. |
| `--kurgu remotion` | Kurgu katmanı: fotoğraflarda 2.5D derinlik, toz/kenar karartma, ışık geçişleri |
| `--ses-hazir videolar\<ad>` | Bitmiş bir videonun sesini olduğu gibi kullan, hiçbir cümleyi yeniden okutma (yeniden kurgu) |
| `--tts yerel` | Klon ses (şu anki standart; metinde `tts: yerel`) |
| `--music none` / `--music-dir <klasör>` | Müziksiz / kendi müziğin |
| `--music-db -16` | Müzik seviyesi (klon seste otomatik 8 dB daha kısık: -24) |
| `--extend 3` | Ayrıca 3 saatlik uzun sürüm (anlatım bitince görüntü ve müzik döner) |
| `--max-clip 20` | Bir çekimin en uzun süresi (sn) |
| `--xfade 1.5` | Geçiş süresi (0 = sert kesme) |
| `--no-final-check` | Son kontrolü atla (hızlı deneme) |
| `--check-voice` | Sadece telaffuz raporu |
| `--fix-voice` | Telaffuz sorunlarını bulup `telaffuz.txt`'ye ekler |
| `--no-voice-check` | Telaffuz kontrolünü atla (tek seferde yapılmış bir videoyu yeniden montajlarken onaylı sesin yeniden okunmaması için) |
| `--keep-work` | Montajdan sonra `work\` temizlenmesin |
| `--category history` | Kategoriyi zorla |
| `--out dosya.mp4` | Çıktı adı |

---

## 5. Remotion (grafikler ve kurgu)

- **Grafik sahnesi:** metinde paragrafın üstüne `[remotion: ...]` yazılır. Şablonlar ve yazım için bkz. `METIN_YAZIM_REHBERI.md` §8.
  - Montaj o paragrafı Remotion sahnesine çevirir.
  - Sahneler işlemcide çizilir: 25 sn'lik bir sahne yaklaşık 1–1,5 dk sürer.
  - Bir kez çizilen sahne `work\footage\rm_*.mp4` olarak saklanır, tekrar çizilmez.
- **Kurgu katmanı:** metinde `[SETTINGS | ... | kurgu: remotion]`. Bkz. `METIN_YAZIM_REHBERI.md` §9.
- **Şablon deneme videosu:** `videolar\sablon_deneme\yeni_sablonlar.mp4`.
- **Kod yerleri:**
  - `remotion\src\Sahneler.tsx` (eski şablonlar), `Sablonlar.tsx` (yeni şablonlar), `Kurgu.tsx` (kurgu parçaları), `Root.tsx` (kayıt).
  - Python tarafı: `uretici\remotion_sahne.py`, `uretici\kurgu.py`.
- **Remotion yeni bir bilgisayara kurulacaksa:**
  ```bat
  cd remotion
  npm install
  ```
  Node.js kurulu olmalı. `node_modules` git'te yok.

---

## 6. Bitmiş bir videoyu düzeltmek

| İstek | Ne yap |
|---|---|
| Bir bölümün yazısını değiştir | Metni düzelt → `seslendir.bat` (sadece değişen cümleler okunur) → `montaj.bat` |
| Bir bölümün görüntülerini değiştir | `goruntu_bul.bat metin.txt --sections 3` (sayfa eski seçimle açılır) → `montaj.bat` |
| Bir klibi hiç kullanmama | Adını (ya da bir parçasını, ör. `pixabay_372997`) `blocklist.txt`'ye yaz → `montaj.bat`. İsimler `<ad>_credits.txt`'te. |
| Kötü okunan bir kelime | Metinde kelimeyi değiştir (klon ses için en güvenlisi) ya da `telaffuz.txt`'ye `kelime = okunuş` ekle → `seslendir.bat` |
| Bölüm ekle/sil/taşı | Bölümler `id:` ile tanınır, numara önemli değil. Ekleme: `seslendir.bat` → `goruntu_bul.bat --sections <yeni>` → `montaj.bat` |
| Sesi aynı bırakıp kurguyu yenile (grafik eklemek gibi) | Metni kopyala (`ad_v2.txt`), `[remotion:]` satırlarını ekle, `videolar\ad\secim.json`'u `videolar\ad_v2\`'ye kopyala → `montaj.bat ad_v2.txt --ses-hazir videolar\ad` |
| Bölüm saatleri | Her montajda `<ad>_youtube_aciklama.txt` yenilenir, elle hesaplama gerekmez |

---

## 7. Disk, arşiv, temizlik

- **Montaj sonunda** `work\` kendiliğinden temizlenir:
  - geçici dosyalar,
  - seçilmeyen önizlemeler,
  - indirme önbelleği (en fazla 15 GB).

  Diskte 40 GB'tan az boş yer varsa kurgu parçaları da (`work\segs`, `work\sections`) silinir; bir sonraki montaj daha uzun sürer.
- **`temizle.bat`:** yarım kalan işlerin geçici dosyaları + hiçbir videoda seçilmemiş klipler. `--hepsi`: sadece videolar, sesler ve seçilen klipler kalır.
- **Hiç silinmeyenler:** `videolar\`, herhangi bir videoda seçilen klipler, `kutuphane\`, `ses_referans\`.
- **Arşiv HDD** (`D:\DerinZaman`, USB): yayınlanan videoları SSD'den taşımak için.
  ```bat
  arsivle.bat --deneme bilim_100_gizem      (ne olacağını gösterir, hiçbir şey değişmez)
  arsivle.bat bilim_100_gizem gunes_sistemi_100
  arsivle.bat --klipler                     (sadece klip önbelleği)
  ```
  Önce kopyalar, kopyayı kontrol eder, ancak sonra SSD'den siler. HDD takılıyken arşivdeki klipler onay sayfasında yine önerilir.
- ⚠ **`ses_referans\ulker-iyileştirilmiş-v2.wav` dosyasını asla taşıma, silme, yeniden adlandırma.** Klon ses bu dosyadan çalışır; adı ya da boyutu değişirse bütün ses önbelleği geçersiz olur.

---

## 8. Sorun çıkarsa

| Belirti | Sebep | Çözüm |
|---|---|---|
| Komut yarıda kaldı / bilgisayar kapandı | — | Aynı komutu yeniden çalıştır; biten kısımlar atlanır |
| Arka plandaki iş "bellek az olduğu için durduruldu" | 16 GB RAM doldu (ses modeli + montaj aynı anda, ya da oyun/tarayıcı açık) | Büyük programları kapat, işi tekrar başlat. Seslendirme ile montajı aynı anda çalıştırma. |
| Ekran kartı / oyun için hemen boşaltmak | — | `ai_durdur.bat` |
| Ses adımı hemen hata verip duruyor (referans ses dosyası bulunamadı) | `ses_referans\` içindeki kayıt yok | Dosyayı geri koy (arşivden `D:\DerinZaman\videolar_arsiv\ulker\` içinde de var) |
| Sesin hepsi yeniden okunuyor (çok uzun sürüyor) | Cümle önbelleği silinmiş ya da referans değişmiş | Bitmiş videonun sesi lazımsa `--ses-hazir videolar\<ad>` kullan |
| `--ses-hazir`: "paragraph pauses ... not used" | Metnin paragraf sayısı sesle tutmuyor | Metni sesin okunduğu hâline döndür. Program hiçbir şeyi yeniden okutmadan durur. |
| Yanlış okunan kelime | Klon ses | Kelimeyi metinde değiştir → `seslendir.bat`. Kendi kulağınla dinle; Whisper raporu yanılabilir. |
| Montaj sırasında "your voice: N paragraph(s) ... again" yazıyor, onayladığın ses yeniden okunuyor | Video `video_yap.bat` / `onayli_video_yap.bat` ile tek seferde yapılmıştı; ses ayrı adım olmadığı için montaj telaffuz kontrolünü bir kez daha yapıyor | Yeniden montajda `montaj.bat metin.txt --no-voice-check`. `onayli_paket_yap.bat` ya da `seslendir.bat` → `montaj.bat` yolunda bu olmaz. |
| Videoda istenmeyen görüntü (UFO, yazı, modern araç) | Stok klip | Adını `blocklist.txt`'ye yaz, istersen `[SETTINGS] not_look`'a ekle → `montaj.bat` |
| Bir paragrafta aynı klip tekrar tekrar dönüyor | O paragrafa az görüntü seçilmiş | Onay sayfasında o paragrafa görsel ekle ("Paragrafa ata" / "Bu paragraf için bul" / "Yapay zeka ile üret") |
| Remotion sahnesi çıkmadı, paragraf normal görüntüyle geldi | Remotion hata verdi (log'da `remotion: FAILED`) ya da `[remotion:]` yazımı yanlış (`unknown scene`) | Yazımı kontrol et; `cd remotion && npm install`; tekrar `montaj.bat` |
| Grafik yanlış bilgide görünüyor | (9 Kasım'da düzeltildi) | Kodu güncelle (`git pull`) |
| "Disk dolu" / yer az | — | `temizle.bat`, yayınlananları `arsivle.bat` |
| Onay sayfası açılmadı | Tarayıcı engelledi | Komut penceresindeki `http://127.0.0.1:...` adresini tarayıcıya yapıştır |
| Yapay zekâ görselleri yanlış dönemde/tarzda (ör. Mars videosunda mum, piramit) | Tarz kategoriye göre seçilir; 13 Kasım'dan önce hep Mısır tarzıydı | `git pull` ile güncel kodu al; metinde `category:` doğru mu bak; gerekirse `ai_style:` yaz |
| Yapay zekâ görseli çizilmiyor | ComfyUI açılamadı / ekran kartı meşgul | Oyunu kapat, `ai_durdur.bat`, sayfada tekrar dene |
| Müzik çok kısık/yüksek | — | `--music-db` ile ayarla (klon seste varsayılan -24 dB) |

**Kayıtlar ve raporlar:**
- `videolar\<ad>\paket_log.txt`
- `<ad>_kalite_raporu.txt`
- `<ad>_zaman_raporu.txt`
- `telaffuz_raporu.txt`
- `work\plan.txt` (hangi bölümde hangi klipler)

---

## 9. Dosyalar nerede

| Dosya / klasör | Ne |
|---|---|
| `videolar\<ad>\` | Video, ses, seçim, raporlar, Shorts, kapak, YUKLEME.txt |
| `work\footage\` | İndirilen klipler (önbellek). `videolar\<ad>\klipler\` bunların bağlantısıdır; elle silme. |
| `work\voice\` | Cümle sesleri önbelleği. Silinirse ses baştan okunur. |
| `kutuphane\<kategori>\` | Onayladığın klipler; sonraki videolarda önce önerilir. Kendi kliplerini de koyabilirsin (dosya adına konuyu yaz). |
| `benim_uretimlerim\` | `gorsel_yap.bat`, `ses_yap.bat` çıktıları |
| `telaffuz.txt` | Telaffuz sözlüğü |
| `blocklist.txt` | Bir daha kullanılmayacak klipler |
| `remotion\` | Grafik ve kurgu şablonları |
| `ses_referans\` | Klon sesin referans kaydı |
| `kisalar\` | Shorts için kısa metinler |
| `D:\DerinZaman\` | Arşiv HDD |

---

## 10. Anahtarlar (yeni bilgisayarda bir kez)

```bat
setx PIXABAY_API_KEY "..."
setx FREESOUND_API_KEY "..."
```

İsteğe bağlı Azure (eski Giuseppe sesi): `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`. Anahtarlar dosyaya yazılmaz; ortam değişkenlerinde durur.

---

## 11. Kodu GitHub'a göndermek

Değişiklikler `surum2-parcali` dalında. Claude her iş bitince gönderir. Elle göndermek için:

```bat
git add -A
git commit -m "ne değişti"
git push origin surum2-parcali
```

`work\`, `videolar\`, modeller ve medya dosyaları `.gitignore` sayesinde gönderilmez.
