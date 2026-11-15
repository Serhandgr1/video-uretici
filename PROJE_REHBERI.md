# Derin Zaman Video Üreticisi — Proje Rehberi (devir belgesi)

Bu belge, projeye yeni başlayan bir yapay zekâ oturumunun ya da bir geliştiricinin kodu, kullanıcıyı ve kuralları hızla öğrenmesi için yazıldı.

- Metnin nasıl yazıldığı: `METIN_YAZIM_REHBERI.md`.
- Komutların kullanımı: `KULLANIM.md`.
- Bu dosya: mimari, veri akışı, önbellekler, tuzaklar ve çalışma kuralları.

_Son güncelleme: 13 Kasım 2026_

---

## 1. Proje ne yapıyor

Türkçe bir anlatım metninden (`.txt`) YouTube'a yüklenmeye hazır, telif sorunu olmayan, **uyku belgeseli** tarzında video üretiyor:

1. Metni kullanıcının **klonlanmış kendi sesiyle** seslendirir (yerel Chatterbox modeli).
2. Ücretsiz kaynaklardan (Pixabay, Pexels, NASA, ESA/Hubble, ESA/Webb, ESO, Wikimedia Commons) görüntü bulur. Kalite, uygunluk ve lisans kontrolü yapar.
3. Stok görüntünün gösteremediği sahneler için yerelde **yapay zekâ görseli** çizer (FLUX.1 schnell, ComfyUI).
4. Tarayıcıda bir **onay sayfası** açar; kullanıcı klipleri paragraf paragraf seçer.
5. Müzik bulur ya da besteler.
6. **Montaj** yapar. Seçime bağlı olarak:
   - Remotion grafik sahneleri,
   - 2.5D derinlik hareketi, atmosfer katmanı ve ışık geçişleri.
7. Bitmiş videoyu 3 saniyede bir otomatik kontrol eder (yazı/logo, yasak nesne, görünüm).
8. Shorts, kapak ve YouTube açıklamasını (`YUKLEME.txt`) hazırlar.

**Kanal:** Derin Zaman Belgeselleri (@derinzamanli).
- Seriler: uzay/bilim (100 bilgi formatı en iyi gideni), tarih (Antik Mısır), hikâye (Mars çocuğu).
- Hedef: 1000 abone + 4000 saat; sonra kullanıcı kendi sesi ve yüzüyle gizem içeriklerine geçmek istiyor.

---

## 2. Kullanıcı ve çalışma kuralları (ÖNEMLİ)

- **İletişim:**
  - Türkçe, samimi ("kral", "kanka"), kısa ve net.
  - Kullanıcı teknik değil. Ne olduğunu sade anlat, dosya yollarını tam ver.
  - "Mantıksızsa mantıksız de": dürüst değerlendirme istiyor.
- **Silmeden önce sor.** Silme ve process kapatma için açık onay gerekir. Kendi başlattığın işler hariç.
- **Hardlink dikkati:**
  - `videolar\<ad>\klipler\*` dosyaları `work\footage\*` dosyalarının hardlink'i.
  - `remotion\public\bg\*` de hardlink olabilir.
  - Silmeden önce bağlantıları kontrol et. 13 Ekim'de junction yüzünden `work\footage` kaybedildi.
- **Donanım güvenliği her şeyden önce:**
  - Aynı anda tek ekran kartı işi.
  - Büyütme (upscale) ekran kartında yapılmaz, `uretici/buyut_cpu.py` ile işlemcide.
  - FLUX bellekten çıkmadan başka ekran kartı işi başlatma. 24 Ekim'de mavi ekran (0x0A) oldu.
  - Remotion ve derinlik modeli işlemcide.
- **Bellek:** 16 GB RAM. Claude Code arka plan işlerini bellek azalınca kendi durdurabiliyor; sistem durdurduysa sormadan yeniden başlatma. Ses modeli ile montajı aynı anda çalıştırma.
- **Git:**
  - Dal `surum2-parcali`. Her tamamlanan işten sonra `git push origin surum2-parcali`.
  - Commit mesajları İngilizce, ne ve neden.
- **İleriye düzelt:**
  - Bitmiş videolarda bulunan bir hata için kodu sonraki üretimler için düzelt.
  - Bitmiş dosyaları, kullanıcı istemedikçe yeniden üretme.
  - Onaylanmış ve yayınlanmış videolara dokunma.
- **Kullanıcının kulağı Whisper'dan önce gelir** (telaffuz, ton).
- **Kalite kontrolü:** bitmiş videoyu her ~3 saniyede bir kare çıkarıp bak; videoyu görmeden "iyi" deme. Yöntem için bkz. §11.
- **Üretim SSD'de**, `D:\DerinZaman` (USB HDD) sadece arşiv.
- Azure anahtarını sohbete yapıştırma. Anahtarlar Windows ortam değişkenlerinde.
- Kullanıcı bir seçimi açıkça yapmadıysa "birlikte seçtik" deme; öneriyi öneri olarak sun.

---

## 3. Ortam

| Şey | Değer |
|---|---|
| İşletim sistemi | Windows 11 Pro, 12 çekirdekli işlemci, 16 GB RAM, AMD ekran kartı (ROCm) |
| Proje (çalışan) | `C:\Users\Gaming\Desktop\pykurulum_v2` (git worktree, dal `surum2-parcali`) |
| Eski sürüm | `C:\Users\Gaming\Desktop\pykurulum` (`surum1-tek-parca`, artık kullanılmıyor) |
| GitHub | `Serhandgr1/video-uretici` (private) |
| Ana Python | `%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe` (.bat'lar bunu bulur, Store kısayolunu değil) |
| ComfyUI Python | `ai_gorsel\ComfyUI_windows_portable\python_embeded\python.exe`: torch (ROCm) ve transformers burada. Klon ses, FLUX ve derinlik modeli bununla çalışır. |
| Node / Remotion | `remotion\` (Remotion 4, React/TSX), `node_modules` gitte yok |
| Araçlar | ffmpeg/ffprobe PATH'te, yt-dlp, faster-whisper (CPU int8) |
| Anahtarlar | `PIXABAY_API_KEY`, `FREESOUND_API_KEY`, (isteğe bağlı) `AZURE_SPEECH_KEY/REGION`: `setx` ile kayıtlı |
| Disk | C: SSD 931 GB (genelde 25–45 GB boş, sıkışık). D: USB HDD 460 GB arşiv: `D:\DerinZaman\videolar_arsiv`, `klip_arsiv` |

---

## 4. Klasör haritası

```text
pykurulum_v2/
  make_video.py            ana boru hattı: ses → görüntü → müzik → montaj → son kontrol (--stage ile parça parça)
  onayli_video.py          onay sayfası (yerel HTTP sunucu + tarayıcı); make_video'yu modül olarak kullanır
  *.bat                    kullanıcı komutları (KULLANIM.md)
  uretici/                 modüller (§5)
  remotion/                Remotion projesi: src/ (sahneler), toplu.mjs (toplu çizim), public/bg/ (arka planlar)
  ai_gorsel/               ComfyUI portable + FLUX modelleri
  modeller/derinlik/       Depth Anything V2 Small (git dışı)
  models/                  CLIP, RT-DETR, OCR, Whisper (ilk çalıştırmada iner, git dışı)
  ses_referans/            klon sesin referans kaydı: ulker-iyileştirilmiş-v2.wav (SİLME, TAŞIMA)
  kutuphane/<kategori>/    onaylanmış klipler (sonraki videolarda önce bunlar önerilir)
  work/                    önbellek: footage/ (klipler), voice/ (cümle sesleri), segs/, sections/, kurgu/, arsiv.json
  videolar/<metin_adi>/    her videonun klasörü (§6)
  kisalar/                 Shorts için kısa metinler
  benim_uretimlerim/       gorsel_yap.bat / ses_yap.bat çıktıları
  telaffuz.txt             telaffuz sözlüğü     blocklist.txt  yasaklı klip/ses adları
  youtube_kanal/           kanal görselleri ve metinleri
  eski_kod/                v1 yedeği
  *.txt (kökte)            video metinleri
```

---

## 5. Modüller (`uretici/`)

| Modül | Görevi | Önemli parçalar |
|---|---|---|
| `ortak.py` | Ortak yardımcılar ve global durum | `HERE`, `FPS=30`, `run()`, `short_hash()`, `duration()`, `frames()`, `venc()`, `TRUSTED`, `PROBES`, `ARCHIVE` (work/arsiv.json), `LIBRARY` |
| `metin.py` | Metni okur | `parse_script()` → bölümler: `text`, `marks` (§N§), `cues` ([gorsel]), `cue_terms` (ara:), `remotion` ({paragraf: spec}), `id`, `chapter`. `SETTINGS`, `PROFILES` (kategori kuralları), `section_style()` |
| `ses.py` | Seslendirme | `synth_section()` (yerel/azure/edge), `ready_section()` (--ses-hazir), `PARA_START` (paragraf başlangıçları), `yerel_batch()`, `yerel_ref()`, `YEREL_REF_KEY()`, `STUDIO_CHAIN`, `level_match()`, Whisper kontrolü (`check_voice`) |
| `yerel_ses*.py` | Chatterbox (ComfyUI Python'u ile ayrı süreçte) | `speak(text, ref, out, exaggeration=0.4)`. Batch: model bir kez yüklenir. |
| `kaynaklar.py` | Görüntü/müzik kaynakları | `footage_iter()`: pixabay, pexels, nasa, images (NASA foto), esa/webb/eso, commons(_images), library. Kütüphane: `save_to_library`, `previously_used` |
| `toplama.py` | Aday toplama, eleme, sıralama | CLIP, OCR, RT-DETR kontrolleri; `--preview-first` (küçük kopya, sonra 4K) |
| `analiz.py` | Görüntü analizi | `STYLE` (CLIP), `picture_vec()`, `clip_frames()`, `brightness`, `forbidden_objects`, `ocr_engine` |
| `on_arama.py` | Seslendirme sürerken ön arama (elle) | `python -m uretici.on_arama --script metin.txt` |
| `ai_gorsel.py` | FLUX ile görsel | `Comfy()` bağlamı (ComfyUI'yi açar/kapatır), `make_all()`; prompt = not + `STYLE`; `STYLES` (kategori başına tarz), `use_style(category)` ([SETTINGS] `ai_style` önce; onay sayfası çizmeden önce çağırır); `buyut_cpu.py` işlemcide 2× Real-ESRGAN |
| `muzik.py` | Fon müziği | Freesound + sakinlik testi (LU aralığı, dalgalanma) ya da üretilmiş müzik |
| `montaj.py` | Kurgu | `match_paragraphs()` (CLIP ile klip→paragraf, `forced`), `para_span()`, `plan_matched()`, `plan_section()`, `render_still_seg()` (OpenCV zoom + derinlik paralaksı), `render_video_seg()`, `build_section()` (xfade, §N§ etiketleri, atmosfer/ışık katmanı), `final_check()`, `cleanup()` |
| `remotion_sahne.py` | `[remotion:]` sahneleri | `parse()`, `render()` (npx remotion render, `bas`), `_code_key(kind)`, `TYPES`, `NEW_TYPES` |
| `kurgu.py` | `kurgu: remotion` katmanı | `on(a)`, `depth_maps()`, `overlays()` (atmosfer/ışık .mov), `leak_times()`, `render_jobs()` (toplu.mjs) |
| `derinlik_cli.py` | Derinlik haritası (ComfyUI Python, CPU) | 16-bit PNG, yakın = beyaz |
| `paket.py` | Uçtan uca paket | Adımlar: ses → görüntü → montaj → shorts → kapak → YUKLEME.txt. `paket_durum.json` ile kaldığı yerden devam. |
| `shorts.py` | Uzun videodan dikey Shorts | Whisper kelime zamanları, kanca puanı, `--from`, `--pick`, `@süre` |
| `kisa.py` | Kendi metninden Shorts | `kisalar\*.txt` |
| `kapak.py` | Kapak (klipten) | En fazla 3 kelime, telefon önizlemesi |
| `kapak_tarih/` | Çizim kapaklar (FLUX) | `ciz.py` çizer, `kapak_tarih.py` yazıyı basar (her video için elle eklenen bloklar) |
| `arsivle.py` | HDD'ye arşiv | Kopyala → doğrula (boyut + ilk/son MB) → SSD'den sil; `work/arsiv.json` arşivi gösterir |
| `temizle.py` | Disk temizliği |
| `sunum.py` | Belgeden sunum videosu (video üretiminden bağımsız) | docx/pdf/md okuma, `auto_plan()`, `render_video()` / `render_stills()` → Remotion `sunumveri` (`remotion/src/SunumVeri.tsx`); `/sunum` skill: `.claude/skills/sunum/SKILL.md`; kılavuz `SUNUM_KILAVUZU.md` | Seçilmemiş klipler, geçici dosyalar |

`make_video.py` içindeki önemli yerler:
- `apply_profile()` (ayar sırası: komut satırı > `[SETTINGS]` > kategori).
- Seçenek listesi (`add_argument`).
- `assemble` döngüsü: Remotion sahnelerinin yerleştirilmesi, `match_paragraphs`, `build_section`.
- Son kontrol turları.

---

## 6. Bir videonun klasörü (`videolar/<metin_adi>/`)

| Dosya | Ne |
|---|---|
| `<ad>.mp4` | Video |
| `metin.txt` | O anki metnin kopyası |
| `ses/bolum_NN.wav`, `ses/ses_tam.wav` | Seslendirme (müziksiz). ⚠ 5 Kasım öncesi videolarda montajda yeniden okunan cümleler buraya yansımamış olabilir (Bilim). |
| `ses_final.m4a` | Son ses miksajı (ses + müzik) = videodaki ses |
| `secim.json` | Onay sayfası seçimi (§7) |
| `bolumler.json` | Bölüm adayları ve durumları (onay sayfası verisi) |
| `proje.json` | Hangi adım ne zaman bitti |
| `klipler/` | Kullanılan kliplerin hardlink'leri |
| `<ad>_youtube_aciklama.txt` | Bölüm saatleri + kaynaklar (her montajda güncellenir) |
| `<ad>_credits.txt` | Bütün kaynaklar ve lisanslar |
| `<ad>_kalite_raporu.txt` | Son kontrolde bulunanlar |
| `<ad>_zaman_raporu.txt` | Adım süreleri |
| `telaffuz_raporu.txt` | Whisper'ın farklı duyduğu kelimeler |
| `kontrol_sayfasi.html` | 3 sn'de bir karelerden oluşan kontrol sayfası |
| `YUKLEME.txt`, `paket_log.txt`, `paket_durum.json` | Paket |
| `kapak_*.jpg`, `*_telefon_onizleme.png` | Kapaklar |
| `shorts/` | Shorts videoları, `adaylar.txt`, `kelimeler.json`, `shorts_metinleri.txt` |

---

## 7. Önemli veri dosyaları ve önbellekler

- **`secim.json`:**
  - `{"<bolum-id>": [klip id'leri], ...}` — bölüm başına seçilen klipler.
  - `"_para": {"<bolum-id>": {"<klip id>": paragraf_no}}` — kullanıcının paragrafa atadığı klipler, tıklama sırasıyla.
  - `"_lens"` — klip başına gösterim süresi.
  - `"_music"` — müzik seçimi.
  - `"_keys"` — bölüm metni anahtarı. Varsa ve metin değiştiyse uyarı verir.
  - Bölümler `id` ile eşleşir; numara önemli değil.
- **Ses önbelleği** `work/voice/`:
  - Cümle başına `yr_<short_hash(YEREL_REF_KEY(), cümle)>.wav`.
  - `YEREL_REF_KEY` = referans dosyanın "adı|boyutu". Referansı yeniden adlandırma ya da değiştirme: bütün önbellek geçersiz olur.
  - Paragraf dosyaları `ylw2_*.wav`. Cümle metni `telaffuz.txt` uygulandıktan sonra anahtarlanır.
  - `temizle.bat` ya da elle silme önbelleği götürür. Bilim'in önbelleği 3 Kasım temizliğinde gitti.
- **Kurgu önbelleği:**
  - `work/segs/` (çekim parçaları), `work/sections/` (bölüm videoları). Dosya adları içerik hash'i; aynı plan yeniden kullanılır.
  - ⚠ Montaj sonunda `cleanup()` diskte 40 GB'tan az boş yer varsa `segs/` ve `sections/`'ı siler. Tek bölümü düzeltip yeniden çalıştıracaksan önce bu iki klasörü yedekle, sonra geri koy.
  - `build_section` eksik `segs`'i yeniden üretir, `sections` dosyası olsa bile.
- **Remotion önbelleği:**
  - `work/footage/rm_<hash>.mp4`. Hash = tür + props + `_code_key(kind)`.
  - `_code_key` `remotion/src/*.ts*` dosyalarını hash'ler, ama:
    - `Root.tsx` yerine `remotion/root_anahtar.txt` (Root'un 9 Kasım hâli) kullanılır.
    - `Sablonlar.tsx` sadece yeni türler için sayılır.
  - Böylece Root'a kayıt eklemek eski sahneleri yeniden çizdirmez. `Sahneler.tsx` ya da `ortak.tsx` değişirse **bütün** sahneler yeniden çizilir; bilerek yap.
  - `root_anahtar.txt` `.gitattributes`'ta `-text` (bayt bayt sabit kalmalı).
- **Kurgu katmanı:** `work/kurgu/atmosfer_<key>.mov`, `isik_<key>.mov` (ProRes 4444 alfa), `work/kurgu/derinlik/d_*.png`.
- **`work/arsiv.json`:** HDD'ye arşivlenmiş klipler. HDD takılıyken onay sayfası onları da önerir.
- **`kutuphane/<kategori>/`:** onaylanan klipler.
- **`telaffuz.txt`:** `kelime = okunuş`. `--fix-voice` yeni satırlar ekler.
- **`blocklist.txt`:** bir daha kullanılmayacak klip adları (bir parçası yeter).

---

## 8. Boru hattı akışı (`make_video.py --stage ...`)

1. **voice:**
   - Metin → paragraflar → (yerel) cümleler.
   - `yerel_batch` ile eksik cümleler ComfyUI Python'unda tek süreçte okunur (ekran kartı).
   - Kelime kırpma → seviye eşitleme → nefes (0,35 sn) ile paragraf → 2,5 sn paragraf arası → bölüm → `STUDIO_CHAIN` → `ses/`.
   - Arka planda Whisper telaffuz kontrolü (CPU).
   - `PARA_START[bölüm] = {paragraf: saniye}` (montaj ve §N§ etiketleri bunu kullanır).
2. **footage:**
   - Bölüm ve paragraf terimleriyle arama → önizleme indir → kontrol (çözünürlük, bulanıklık, parlaklık, OCR yazı/logo, RT-DETR nesne, CLIP görünüm) → sıralama.
   - Zayıf paragraflar için FLUX görseli (bölüm başına en fazla 5).
   - Onay sayfası → `secim.json` → seçilenlerin 4K'sı.
3. **music:** isteğe bağlı ayrı adım; yoksa montaj kendi hazırlar.
4. **assemble:**
   - Ses (önbellekten).
   - `[remotion:]` sahneleri: arka plan seçilir (paragrafın notuna en yakın seçili görsel), `para_span` ile süre ve `bas` hesaplanır, `rm_*.mp4` çizilir, `TRUSTED`'a eklenir.
   - `match_paragraphs` (forced = kullanıcının paragraf ataması; eksik paragraflar başka paragraflardan ödünç alır, ama **rm_ sahneleri asla ödünç verilmez**).
   - `plan_matched` (bir paragrafın ilk klibi rm_ ise bütün paragraf o sahne).
   - `build_section`: çekimler (fotoğraf: OpenCV zoom + derinlik; video: ffmpeg), xfade 1,5 sn, §N§ etiketi, atmosfer ve ışık katmanı.
   - Bölümler `-c copy` ile birleşir. Bölüm sınırları keyframe'dir, bu yüzden tek bölüm değiştirilip ötekiler kopyalanabilir.
   - Ses miksajı: ses + müzik (klon seste müzik sesin 24 dB altında).
   - Son kontrol (2 tur; sorunlu klip değiştirilir, TRUSTED olanlar sadece raporlanır).
   - YouTube açıklaması, kaynaklar, temizlik.
5. **Paket** (`uretici/paket.py`): yukarıdaki adımlar + Shorts + kapak + `YUKLEME.txt`.

**Remotion'un iki yolu:**
- Sahneler `npx remotion render` ile tek tek çizilir (`remotion_sahne.render`); her çağrı yaklaşık 20 sn paketleme yapar.
- Kurgu parçaları (atmosfer, ışık) ve denemeler `remotion/toplu.mjs` ile tek paketle toplu çizilir (build/<hash>; `public/` junction ile bağlı). Eşzamanlılık `KURGU_CONC`, varsayılan 4 (bellek).

---

## 9. Ses ayrıntıları

- **Motor:** `tts: yerel` (Chatterbox, klon ses).
  - Referans: `ses_referans\ulker-iyileştirilmiş-v2.wav` (`ses_ornegi.wav` varsa o öncelikli).
  - `exaggeration=0.4` varsayılan. Soru cümleleri için 0,65 kullanıcının beğendiği ton, ama **otomatik değil**. Mars metniyle örnek okutup onay alınacak.
- **"Yumuşak" birleştirme** (cümle arası 0,85 sn, yumuşak sönme) denendi, kullanıcı fark duymadı, uygulanmadı.
- **Düzeltilen cümleler** montaj sırasında yeniden okunursa `ses/` 5 Kasım'dan beri güncelleniyor (`fd9f2a7`).
- **`--ses-hazir <video klasörü>`:**
  - Bitmiş videonun `ses/bolum_NN.wav` dosyaları olduğu gibi kullanılır.
  - Paragraf başları 2,5 sn'lik paragraf boşluklarından ölçülür.
  - Sayı tutmazsa durur, hiçbir şeyi yeniden okutmaz.
  - Yeniden kurgu için.
- **Bilim v2 özel durumu:**
  - Onaylı ses sadece `ses_final.m4a` içinde vardı (müzikle).
  - Görüntü `videolar/bilim_100_gizem_v2/ses_kaynak/` zamanlamasıyla kuruldu.
  - Sonra `ses_final.m4a` videoya `-c:v copy` ile takıldı (`_YAYIN.mp4`).
  - Kayma çapraz korelasyonla ölçüldü (≤ 0,07 sn).

---

## 10. Bilinen tuzaklar ve geçmiş hatalar (tekrarlama)

| Tarih | Ne oldu | Ders / düzeltme |
|---|---|---|
| 13 Eki | v2'deki junction'lar v1'e bağlıydı, `work\footage` silindi | Silmeden önce link kontrolü |
| 21 Eki | Paragraf sınırı iki kare arasında → 0 sn parça → MemoryError | `plan_matched` tam kareye yuvarlar |
| 24 Eki | FLUX bellekteyken GPU büyütme → mavi ekran | Büyütme işlemcide, ComfyUI tek iş |
| 3 Kas | 4K'da bulanıklık eşiği yanlış, seçilen 30 klip sessizce düştü | Düzeltildi |
| 3 Kas | Temizlikte `work/voice` silindi | Bilim'in cümle önbelleği yok; `--ses-hazir` yazıldı |
| 9 Kas | HDD arşivi klon ses referansını da götürdü | Referans `ses_referans/`'ta, taşınmaz |
| 13 Kas | Yapay zekâ görsellerine her videoda Mısır tarzı ekleniyordu (Mars'ta mum, piramit) | `ai_gorsel.STYLES` + `use_style()` |
| 13 Kas | Kodla çizilen `karakter` figürü hikâyede "saçma" bulundu | Hikâye videolarında kişiler yapay zekâ görseli, tek karakter tarifiyle |
| 9 Kas | Remotion sahneleri ödünç dolgu olarak başka bilgilerde çıktı | `match_paragraphs` rm_ ödünç vermez |
| 9 Kas | Kısa bölüm girişi ile birleşen bilgide sahne kısa kaldı, karardı | `para_span` + `bas` |
| 9 Kas | Bellek dolunca arka plan işi durduruldu | Ses modeli ile montajı aynı anda çalıştırma; overlay girişleri 1–2 thread |
| 9 Kas | ffmpeg `tile` ile yapılan kontrol sayfaları bazı aralıkları iki kez yazdı, bazılarını atladı | §11'deki yöntemi kullan |
| — | Güneş Sistemi 9:27–9:36'da UFO görüntüsü | `not_look: ufo, flying saucer` eklendi; video yeniden kesilmedi (kullanıcı kararı bekliyor) |

---

## 11. Kalite kontrol yöntemi (bitmiş videoyu tarama)

**Doğru yöntem:** kareleri tek tek çıkar, zaman damgasını kare numarasından hesapla, Python ile döşe.

```bash
ffmpeg -i video.mp4 -vf "select='not(mod(n\,90))',scale=320:-2" -fps_mode vfr -frame_pts 1 kare/f_%06d.jpg
# dosya adındaki sayı = kare no; saniye = no/30. 48'erli sayfalara OpenCV ile döşe, köşeye mm:ss yaz.
```

- ⚠ `fps=1/3,tile=8x6` ile doğrudan sayfa üretme: bazı sayfaları iki kez yazıp aralık atlıyor.
- Bakılacaklar:
  - grafiklerin doğru bilgide çıkması (sağ alttaki N/100 ile karşılaştır),
  - siyah ya da donuk kareler,
  - yazı/logo, modern nesne, UFO, insan yüzü,
  - aynı klibin arka arkaya tekrarı,
  - giriş dakikasının parlak ve hareketli olması.
- Ses ile görüntü uyumu: sahne değişimleri §N§ ile aynı anda mı.
- İki ses dosyası arasındaki kayma: 8 sn'lik pencerelerde FFT çapraz korelasyonu (bkz. 9 Kasım oturumu).

---

## 12. Durum (13 Kasım 2026)

**Yayınlananlar:**
- Firavun, Nefertiti, Tutankamon, Evren, Yıldızlar, Güneş'imiz.
- **Bilim 100 Gizem v2**: 9 Kasım, Remotion kurgulu; 3 kapaklı A/B testi, başlık "Bilimin Açıklayamadığı 100 Gizem | Uyku Belgeseli 🌙".

**Bekleyenler:**
- **A/B test sonuçları** (7 video). Kapak ve başlık eşleşmeleri hafıza notlarında.
- **Yeni grafik şablonları:** kullanıcının deneme videosuyla ilgili notları var; önce notları al, sonra düzelt.
- **Mars videosu** (`mars_cocuk.txt`, ~31 dk):
  - Önce soru tonu (0,4 / 0,65) örnekleri.
  - Sonra seslendirme, görüntü (yapay zekâ ağırlıklı), `kurgu: remotion`.
  - Yeni şablonlar az, figür ağırlıklı.
- **Güneş Sistemi 100:** UFO kararı; yükleme.
- **Arşiv:** yayınlanan videoları HDD'ye taşı (`arsivle.bat <ad>`).
- **Disk temizliği (onay iste):** `videolar/bilim_100_gizem_v2` ara videoları (`_onceki`, `_eski_zamanlama`, `dinle_dogru_sesli`), `videolar/kurgu_deneme`, kökteki `remotion_deneme/` klasörü.
- **Fikirler:**
  - Uyku için gizem şablonları (harita, zaman çizgisi, dava kartı).
  - Videonun ilk 3,3 sn'sindeki siyah açılış.
  - Kahraman görseller için FLUX 1344×768.
  - Antik Mısır derlemesi.

**Kanal verisi** (9 Kasım analizi):
- Beğeni ve yorum oranları uyku nişi için normal.
- Büyüme kolları: 1,5–2 saatlik süre, ilk 30 saniye (%42 çıkıyor), ana sayfa tıklama oranı.
- 100 bilgi konuları en iyi gidenler.

---

## 13. Yeni oturumda ilk yapılacaklar

1. Bu dosyayı, `METIN_YAZIM_REHBERI.md` ve `KULLANIM.md` dosyalarını oku.
2. `git status` ve `git log --oneline -15` ile durumu gör. Dal `surum2-parcali` olmalı.
3. Hafıza notlarını oku: `~\.claude\projects\C--Users-Gaming-Desktop-pykurulum\memory\MEMORY.md`. Hafızadaki dosya ya da fonksiyon adlarını kullanmadan önce kodda hâlâ var mı bak.
4. Disk ve bellek durumuna bak:
   ```powershell
   Get-PSDrive C
   (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory
   ```
   Çalışan `python`, `node`, `ffmpeg` var mı? Varsa kullanıcıya sor.
5. Kod değiştirirken:
   - küçük bir parçayla dene (`--sections 1` ya da birkaç paragraflık deneme metni),
   - karelere bak,
   - commit + push.
