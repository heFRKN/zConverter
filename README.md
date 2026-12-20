<p align="center">
  <img src="assets/icon.png" width="88" alt="zConverter">
</p>

<h1 align="center">zConverter</h1>

<p align="center">
  Video, müzik ve profil görsellerini tek yerden indir; kendi video, ses ve fotoğraflarını her biçime dönüştür.<br>
  Sade bir Windows uygulaması. Hesap yok, reklam yok, telemetri yok.
</p>

<p align="center">
  <a href="LICENSE">MIT Lisansı</a> ·
  <a href="TERMS.md">Kullanım koşulları</a> ·
  <a href="PRIVACY.md">Gizlilik ve KVKK</a> ·
  <a href="#english">English</a>
</p>

<p align="center"><img src="docs/download.png" width="860" alt="İndir ekranı"></p>

## Özellikler

- **Video ve ses indirme:** YouTube, Spotify, SoundCloud, Instagram, TikTok, X, Reddit, Threads, Facebook
- **Biçimler:** MP4 / MKV video (360p'den 4K'ya), MP3 / M4A / OPUS / FLAC / WAV ses (128 - 320 kbps)
- **Görsel kırpma:** bağlantıyı yapıştırınca önizleme gelir; başlangıç ve bitiş karelerini görerek, zaman şeridindeki tutamaklarla (seste dalga formuyla) aralığı seç, kesim noktalarını dinle. Kesim kare hassasiyetinde
- **Kapak ve etiketler:** MP3 / M4A dosyalarına başlık, sanatçı, albüm ve kapak görseli otomatik eklenir
- **Oynatma listeleri:** tüm listeyi tek seferde indir
- **Dönüştürücü:** bilgisayarındaki video, ses ve fotoğrafları başka biçimlere çevir ([ayrıntılar](#dönüştürücü))
- **Profil görselleri:** YouTube, Instagram, X, Threads, Reddit ve Facebook hesaplarının profil fotoğrafı ve kapak (banner) görseli, en yüksek çözünürlükte
- **Görsel düzenleme:** piksel cinsinden boyutlandırma (oran kilidiyle), kare / daire / 16:9 kırpma, PNG / JPG / WEBP dönüştürme, kalite ayarı, canlı önizleme
- **Kuyruk:** aynı anda 1 - 4 indirme, iptal ve tekrar deneme
- Bağlantıyı pencereye sürükle bırak, ya da tek tıkla panodan yapıştır

<p align="center"><img src="docs/profile.png" width="860" alt="Profil görselleri ekranı"></p>

<a id="dönüştürücü"></a>

## Dönüştürücü

Dosya ya da klasör ekle (veya pencereye sürükle), neye dönüşeceğini seç. Her şey bilgisayarında yapılır, asıl dosyana dokunulmaz.

<p align="center"><img src="docs/convert.png" width="860" alt="Dönüştür ekranı"></p>

| Kaynak | Çıktı |
|---|---|
| **Video** | MP4, MKV, WEBM, MOV, AVI, WMV, M4V, FLV, MPG, TS, OGV, 3GP · H.264, H.265, AV1, VP9, VP8, ProRes ve diğerleri |
| **Video** | aşağıdaki tüm ses biçimleri · GIF, hareketli WEBP / PNG · JPG / PNG / WEBP kareler |
| **Ses** | MP3, M4A (AAC ya da ALAC), WAV, FLAC, OGG, OPUS, AAC, AIFF, WMA, M4R, AC3, MP2, WV, CAF, AU, AMR |
| **Görsel** (HEIC ve PSD dahil) | JPG, PNG, WEBP, AVIF, GIF, BMP, TIFF, ICO, ICNS, PDF, JP2, TGA, PPM, PCX, DDS, QOI, MP4 |

- **Video:** kalite ya da MB olarak hedef boyut, çözünürlük, kare hızı, hazır ayarlar (WhatsApp, Discord, e-posta, Reels / TikTok, YouTube), en boy oranı (kırparak, bulanık ya da siyah kenarla), döndürme, aynalama, hız, yavaşça başlama / bitme, renk, filigran, sarsıntı giderme, gürültü azaltma, tarama çizgisi giderme, kayıpsız kopyalama, isteğe bağlı ekran kartı hızlandırması
- **Ses:** bit hızı, örnekleme, bit derinliği, kanal, ses düzeyi, hız, perde, bas / tiz, yavaşça başlama / bitme, ses eşitleme, gürültü azaltma, sessizlik atma, tersten çalma; etiketler ve kapak korunur
- **Görsel:** boyut, kalite ya da KB sınırı, kırpma oranı ya da daire, döndürme, aynalama, renk, keskinleştirme, bulanıklık, filigran, meta veri (konum) silme; birden çok görseli tek PDF, TIFF, GIF, WEBP ya da videoda birleştirme; hareketli görseller hareketli kalır
- Tek bir video ya da seste görsel kırpma, toplu dönüştürme, her dosya türü için ayrı ayar

HDR videolar standart (SDR) renklere çevrilir. Altyazılar ve ikinci ses parçaları aktarılmaz.

## Platform desteği

| Platform | Video | Ses | Profil fotoğrafı | Kapak / banner |
|---|:---:|:---:|:---:|:---:|
| YouTube | ✓ | ✓ | ✓ | ✓ |
| Spotify | – | ✓ ¹ | – | – |
| SoundCloud | – | ✓ | – | – |
| Instagram | ✓ | ✓ | ✓ ² | platformda yok |
| TikTok | ✓ ⁵ | ✓ ⁵ | – | – |
| X (Twitter) | ✓ | ✓ | ✓ | ✓ |
| Reddit | ✓ | ✓ | ✓ ³ | ✓ ³ |
| Threads | ✓ ⁴ | ✓ ⁴ | ✓ | platformda yok |
| Facebook | ✓ | ✓ | ✓ | ✓ ³ |

1. Spotify DRM korumalıdır; ses Spotify'dan **indirilmez**. Parça bilgisi okunur ve aynı şarkı YouTube'da bulunur. Etiketler ve albüm kapağı Spotify'dakiyle aynı olur.
2. Giriş yapmadan küçük boyut gelir. Tam çözünürlük için Instagram'a giriş yap.
3. Platform girişsiz erişime izin vermiyor; bir kez giriş yapman gerekir.
4. Sınırlı destek: herkese açık gönderilerde çalışır.
5. Filigransız iner. TikTok tarayıcı dışı bağlantıları kabul etmediği için yt-dlp'nin tarayıcı uyumluluk modu kullanılır; bu TikTok'un hizmet koşullarına aykırı olabilir, risk kullanıcıya aittir.

Giriş isteyen içeriklerde **Giriş yap** düğmesi çıkar: platformun kendi giriş sayfası uygulamanın içinde açılır, bir kez giriş yaparsın, oturum bilgisayarında Windows şifrelemesiyle saklanır. Şifren uygulamaya geçmez. Hesapları **Ayarlar → Hesaplar**'dan yönetebilirsin. Ayrıntılar: [PRIVACY.md](PRIVACY.md).

## Kurulum

1. [Releases](https://github.com/heFRKN/zConverter/releases) sayfasından `zConverter-x.y.z-windows-x64.zip` dosyasını indir.
2. Zip'i bir klasöre çıkar ve `zConverter.exe`'yi çalıştır.
3. Windows SmartScreen "tanınmayan uygulama" uyarısı verirse: **Ek bilgi → Yine de çalıştır**. (Uygulama imzasız olduğu için bu uyarı normaldir; kaynak kodun tamamı bu depoda.)

**İsteğe bağlı:** YouTube'un tüm kalite seçenekleri için bir JavaScript çalışma ortamı önerilir:

```powershell
winget install DenoLand.Deno
```

FFmpeg uygulamanın içinde gelir, ayrıca kurman gerekmez.

## Kaynaktan çalıştırma ve derleme

Python 3.12+ gerekir.

```powershell
git clone https://github.com/heFRKN/zConverter.git
cd zConverter
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python run.py
```

Exe ve dağıtım zip'i üretmek için:

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

Çıktı: `dist\zConverter\zConverter.exe` ve `dist\zConverter-x.y.z-windows-x64.zip`.

## Proje yapısı

```
zconverter/
  core/        indirme motoru, dönüştürücü, Spotify eşleştirme, profil görselleri, medya işleme (arayüzden bağımsız)
  ui/          PySide6 arayüzü: tema, bileşenler, sayfalar
tools/         ikon üretici, ekran görüntüsü aracı, çeviri ve dönüştürücü denetimi
```

Dönüştürücüde değişiklik yaptıysan `python tools/check_convert.py` çalıştır: örnek dosyaları her biçime çevirip sonucu denetler.

## Yasal

zConverter yalnızca **hakkın olan ya da kişisel kullanımına izin verilen** içerikler içindir. İndirdiğin içerikten ve onu nasıl kullandığından sen sorumlusun; telif hakkı mevzuatı (FSEK, DMCA vb.), KVKK ve platformların hizmet koşulları geçerlidir. Uygulama DRM'yi aşmaz, hiçbir içerik barındırmaz ve hiçbir veri toplamaz.

- [Kullanım koşulları ve yasal uyarı](TERMS.md)
- [Gizlilik politikası ve KVKK aydınlatma metni](PRIVACY.md)
- [Üçüncü taraf lisansları](THIRD_PARTY_NOTICES.md)

YouTube, Spotify, SoundCloud, Instagram, TikTok, X, Reddit, Threads ve Facebook sahiplerinin ticari markalarıdır. zConverter bunların hiçbiriyle bağlantılı değildir, onlar tarafından desteklenmez veya onaylanmaz.

## Lisans

[MIT](LICENSE) © 2026 heFRKN. Derlenmiş sürümlerdeki üçüncü taraf bileşenler (FFmpeg: GPL-3.0, Qt: LGPL-3.0 vb.) kendi lisanslarına tabidir.

---

<a id="english"></a>

## English

**zConverter** is a simple Windows app to download video and audio from YouTube, Spotify, SoundCloud, Instagram, TikTok, X, Reddit, Threads and Facebook, and to grab profile pictures and banners from YouTube, Instagram, X, Threads, Reddit and Facebook. You can trim audio/video and resize, crop or convert images right before saving.

- MP4 / MKV video up to 4K, MP3 / M4A / OPUS / FLAC / WAV audio with tags and cover art
- Visual trimming: frames at both cut points, filmstrip / waveform timeline, listen to the cuts
- Converter for your own files: 12 video, 17 audio and 17 image formats (reads HEIC), video to audio / GIF / frames, pictures into one PDF, GIF or video; target file size, presets, resolution, speed, watermark, colours, stabilising, loudness and more. Runs entirely on your computer and never changes the originals
- Turkish and English interface
- Profile images at full resolution with resize, square/circle/16:9 crop and PNG/JPG/WEBP export
- Spotify: no audio is ever downloaded from Spotify (DRM); public track metadata is read and the song is matched on YouTube
- No accounts, no telemetry, no servers. Never circumvents DRM
- TikTok downloads without watermark (uses yt-dlp's browser compatibility mode; may conflict with TikTok's terms, at your own risk)

**Install:** download the zip from [Releases](https://github.com/heFRKN/zConverter/releases), extract, run `zConverter.exe`. **Build:** `powershell -ExecutionPolicy Bypass -File build.ps1`.

**Legal:** for content you own or are allowed to save for personal use only. You are responsible for complying with copyright law and each platform's terms. See [TERMS.md](TERMS.md), [PRIVACY.md](PRIVACY.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Not affiliated with any of the platforms named above.

**License:** [MIT](LICENSE) © 2026 heFRKN.

---

## Destek · Support

zConverter ücretsiz ve açık kaynak. İşine yaradıysa destek olabilirsin.<br>
<sub>zConverter is free and open source. If it helped you, you can support its development.</sub>

[![Kreosus](https://img.shields.io/badge/Kreosus-furkantiril-990033?style=flat-square)](https://kreosus.com/furkantiril)
