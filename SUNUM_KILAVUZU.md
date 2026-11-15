# Belgeden Sunum Videosu — Kılavuz

Word (`.docx`), PDF, Markdown (`.md`) ya da düz metin (`.txt`) bir belgeyi **animasyonlu sunum videosuna** (MP4, 1920×1080) çevirir.

- Başlıklar süzülerek gelir, maddeler sırayla belirir.
- Tablolar satır satır açılır, kod örnekleri harf harf yazılır.
- Süreçler kutu-ok şemasıyla gösterilir.

Örnek video: `sunum\claude_code_kilavuzu.mp4` (Claude Code kılavuzundan, 10 dk).

İki kullanım şekli var:

| | Nasıl | Sonuç | Ne gerekir |
|---|---|---|---|
| **A. Otomatik** | `sunum_yap.bat belge.docx` | Belgenin yapısı olduğu gibi sahnelere çevrilir: başlık → bölüm kartı, liste → madde sahnesi, tablo → tablo, kod → kod. Özetlemez, uzun belgede uzun video çıkar. | Sadece bu proje |
| **B. Tasarlanmış (önerilen)** | Claude Code'da `/sunum belge.pdf` | Claude belgeyi okur, ana mesajı bulur, kısaltır ve her bilgiye uygun sahneyi seçer (kartlar, akış şeması, döngü...). Kareleri kontrol edip videoyu çizer. Örnek videonun kalitesi. | Bu proje + Claude Code |

İkisi de aynı tasarımı kullanır, **ekran kartını kullanmaz**, video üretim (YouTube) tarafını etkilemez.

---

## 1. Kurulum (her bilgisayarda bir kez)

### 1.1 Gerekli programlar

| Program | Nereden | Kontrol |
|---|---|---|
| **Git** | https://git-scm.com | `git --version` |
| **Python 3.11+** | https://www.python.org (kurarken "Add to PATH" işaretli) | `python --version` |
| **Node.js 20+** (LTS) | https://nodejs.org | `node -v` |
| **VS Code** | https://code.visualstudio.com | — |
| **Claude Code** (B için) | VS Code'da Eklentiler (Ctrl+Shift+X) → "Claude Code" → Yükle. Ücretli bir Claude aboneliği (Pro/Max/Team/Enterprise) ya da Claude Console hesabıyla giriş yapılır. | VS Code'un yan çubuğunda Claude simgesi |

### 1.2 Projeyi indir

Depo özel (private): GitHub hesabının depoya erişimi olmalı. Komut penceresinde (cmd ya da VS Code terminali):

```bat
cd C:\Users\<kullanıcı>\Desktop
git clone -b surum2-parcali https://github.com/Serhandgr1/video-uretici.git pykurulum_v2
cd pykurulum_v2
```

Proje zaten varsa güncel hâlini almak için:

```bat
cd C:\Users\<kullanıcı>\Desktop\pykurulum_v2
git pull
```

### 1.3 Paketleri kur

```bat
cd remotion
npm install
cd ..
python -m pip install pypdf opencv-python numpy
```

- `npm install` Remotion'u ve videoyu çizen tarayıcı motorunu kurar (birkaç dakika, ~700 MB).
- `pypdf` PDF okur.
- `opencv-python` ve `numpy` sadece kontrol sayfasını (karelerin tek resimde toplanmasını) yapar; yoksa her kare yine ayrı ayrı kaydedilir.

### 1.4 VS Code'da aç

VS Code → **File → Open Folder** → `pykurulum_v2` klasörü. **Claude Code paneli bu klasörde açılmalı**: `/sunum` komutu bu projenin içindeki `.claude\skills\sunum\` klasöründen gelir.

---

## 2. Kullanım B: tasarlanmış sunum (önerilen)

1. VS Code'da `pykurulum_v2` klasörü açıkken Claude Code panelini aç.
2. Yaz:
   ```
   /sunum "C:\Users\<kullanıcı>\Downloads\Belgem.docx"
   ```
   ya da düz cümleyle: *"Downloads'taki Belgem.pdf dosyasını sunuma çevir."*
3. Claude sırasıyla:
   - Belgenin metnini çıkarır (`sunum\<ad>\icerik.md`).
   - Sahne planını yazar (`sunum\<ad>\plan.json`).
   - Her sahneden bir kontrol karesi çizer ve bakar. Taşan ya da kalabalık sahne varsa düzeltir.
   - Videoyu çizer (işlemcide, video süresinin ~2 katı sürer) ve sana haber verir.
4. Sonuç: `sunum\<ad>\<ad>.mp4`.

**İstek ekleyebilirsin:** *"10 dakikayı geçmesin"*, *"giriş seviyesi ekibe anlatılacak, teknik ayrıntıları azalt"*, *"İngilizce olsun"*, *"son sahnede şirket adı geçsin"* gibi.

**Sonradan değişiklik:** *"5. sahneyi kısalt"*, *"tabloyu iki sahneye böl"*, *"süreyi 7 dakikaya indir"*. Claude planı düzeltip tekrar çizer.

**Kalite neden korunur:** Claude'un ne yapacağı oturumda değil, dosyalarda yazılı. Bu dosyalar git'te; hangi bilgisayar, hangi oturum ya da hangi Claude hesabı açarsa aynı tarifi izler.

| Dosya | Görevi |
|---|---|
| `.claude\skills\sunum\SKILL.md` | Adımlar ve tasarım kuralları |
| `sunum\ORNEK_PLAN.json` | Kalite örneği |
| `remotion\src\SunumVeri.tsx` | Tasarım ve animasyonlar |

---

## 3. Kullanım A: otomatik (Claude'suz)

```bat
cd C:\Users\<kullanıcı>\Desktop\pykurulum_v2
sunum_yap.bat "C:\Users\<kullanıcı>\Downloads\Belgem.docx"
```

| Komut | Ne yapar |
|---|---|
| `sunum_yap.bat "belge.docx"` | Otomatik plan + video → `sunum\<ad>\<ad>.mp4` |
| `sunum_yap.bat "belge.pdf" --sadece-plan` | Sadece `sunum\<ad>\plan.json` yazılır; elle düzeltebilirsin |
| `sunum_yap.bat "belge.pdf" --plan sunum\<ad>\plan.json --kareler` | Plan için her sahneden bir kare + `kareler\kontrol.jpg` (video yok, hızlı) |
| `sunum_yap.bat "belge.pdf" --plan sunum\<ad>\plan.json` | O plandan video |
| `sunum_yap.bat "belge.pdf" --cikar` | Sadece belgenin metni → `sunum\<ad>\icerik.md` |

Otomatik mod belgedeki her bölümü korumaya çalışır; yoğun bir belgeden 20+ dakikalık video çıkabilir. Kısa ve tasarlanmış sunum için B'yi kullan ya da `--sadece-plan` ile üretilen planı kısaltıp `--plan` ile çiz.

---

## 4. Planı elle düzenlemek

`plan.json` düz bir metin dosyasıdır (VS Code'da açılır). Her sahne bir satır grubu:

```json
{"tur": "kartlar", "ust": "2 · VS CODE", "baslik": "Eklentinin avantajları",
 "kartlar": [{"baslik": "Diff ile inceleme", "metin": "Her düzenleme yan yana; kabul et, reddet."}]}
```

- **Sahne türleri:** `kapak`, `bolum`, `maddeler`, `kartlar`, `tablo`, `kod`, `akis`, `dongu`, `katmanlar`, `kapanis`.
  - Alanların tam listesi: `.claude\skills\sunum\SKILL.md`.
  - Örnekleri: `sunum\ORNEK_PLAN.json`.
- **Süre:** bir sahnenin süresini sabitlemek için `"sure": 20` (saniye) ekle.
- Düzenledikten sonra önce `--kareler` ile kontrol et, sonra videoyu çiz.

---

## 5. Sorun çıkarsa

| Belirti | Çözüm |
|---|---|
| `/sunum` komutu görünmüyor | Claude Code panelini `pykurulum_v2` klasörü açıkken başlat; `git pull` ile `.claude\skills\sunum\` klasörünün geldiğinden emin ol. |
| "Video çizilemedi ... npm install" | `cd remotion` → `npm install` |
| PDF okunamıyor (`No module named pypdf`) | `python -m pip install pypdf` |
| PDF'ten başlıklar doğru çıkmıyor | PDF'lerde başlık bilgisi yoktur, program tahmin eder. Mümkünse Word ya da Markdown hâlini ver, ya da B modunu kullan. |
| Taranmış (resim) PDF'ten metin çıkmıyor | İçinde yazı katmanı yok; önce bir OCR aracıyla metne çevirilmeli. |
| Yazı ekrandan taşıyor | Planda o sahnenin metnini kısalt ya da sahneyi ikiye böl; `--kareler` ile kontrol et. |
| Bilgisayar yavaşladı | Çizim işlemciyi kullanır; bitmesini bekle. Ekran kartı kullanılmaz. |
| Bilinmeyen sahne türü hatası | `tur` alanı yukarıdaki 10 türden biri olmalı. |

---

## 6. Dosyalar

| Dosya | Ne |
|---|---|
| `sunum_yap.bat` | Otomatik mod komutu |
| `uretici\sunum.py` | Belge okuma (docx/pdf/md), otomatik plan, kare ve video çizimi |
| `remotion\src\SunumVeri.tsx` | Plana göre çizen şablon (kompozisyon `sunumveri`) |
| `remotion\src\Sunum.tsx` | İlk örnek sunum ve ortak parçalar (kart, tablo, kod penceresi, şema) |
| `remotion\toplu.mjs`, `remotion\kareler.mjs` | Video ve kontrol karesi çizicileri |
| `.claude\skills\sunum\SKILL.md` | `/sunum` komutunun tarifi |
| `sunum\ORNEK_PLAN.json` | Örnek plan |
| `sunum\<ad>\` | Her belgenin çıktıları: `icerik.md`, `plan.json`, `kareler\`, video (git'e gitmez) |

**İleride:** bu aracı başka projelerde de kullanmak için Claude Code eklentisi (plugin) olarak paketlenebilir. O zaman herhangi bir klasörde tek komutla kurulur.
