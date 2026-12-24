<div align="center">
  <img src="assets/lightning.png" alt="DS Downloader logosu" width="90" />
  <h1>DS Downloader</h1>
  <p><strong>Çok parçalı indirme. Tek bir sade arayüz.</strong></p>
  <p>Windows için ücretsiz, açık kaynaklı ve aria2 tabanlı indirme yöneticisi.</p>
  <a href="https://github.com/doganersrm/DS-Downloader/releases/latest"><img alt="Son sürüm" src="https://img.shields.io/github/v/release/doganersrm/DS-Downloader?label=s%C3%BCr%C3%BCm&style=flat-square&color=38BDF8" /></a>
  <img alt="Platform: Windows 10/11" src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078D4?style=flat-square&logo=windows" />
  <img alt="Python" src="https://img.shields.io/badge/Python-Tkinter-3776AB?style=flat-square&logo=python&logoColor=white" />
  <a href="LICENSE"><img alt="MIT lisansı" src="https://img.shields.io/badge/license-MIT-2EA043?style=flat-square" /></a>
  <br /><br />
  <a href="https://github.com/doganersrm/DS-Downloader/releases/latest"><img alt="Windows için indir" src="https://img.shields.io/badge/Windows%20için%20indir-En%20son%20sürüm-0E7490?style=for-the-badge" /></a>
  <p><a href="https://github.com/doganersrm/DS-Downloader/releases">Sürümler</a> · <a href="#kurulum">Kurulum</a> · <a href="#tarayıcı-entegrasyonu">Tarayıcı entegrasyonu</a> · <a href="README.en.md">English</a></p>
</div>

---

## Neden DS Downloader?

1 Gbit/s internet bağlantısına rağmen bir Ubuntu ISO dosyasının indirilmesinin bir saat süreceğini söyleyen bir arkadaşım, bu projenin çıkış noktası oldu. Kendisine `aria2` ile çok parçalı indirme yöntemini gösterdim. Terminal komutlarını her seferinde çalıştırmak istemediğini söyleyince, GPT desteğiyle bu yöntemi herkesin kullanabileceği bir masaüstü uygulamasına dönüştürmeye başladım.

DS Downloader, güçlü bir açık kaynak indirme motorunu sade bir arayüzle birleştirir. Terminal komutlarıyla uğraşmadan bağlantıları ekleyebilir, indirmelerini yönetebilir ve tarayıcından doğrudan programa aktarabilirsin.

## Ekran görüntüleri

### Ana pencere

<p align="center"><img src="docs/screenshots/main-window.png" alt="DS Downloader ana penceresi, Ubuntu ISO indirmesi ve 16 bağlantı" width="900" /></p>

Dosya adı, indirme durumu, ilerleme, boyut, hız, kalan süre ve gerçek bağlantı sayısı tek ekranda. Üstte canlı toplam hız grafiği, altta çok parçalı indirme ilerlemesi bulunur.

### Hızlı görünüm ve tarayıcı eklentisi

<table>
  <tr>
    <th width="50%">Sistem tepsisi · DS / LIVE</th>
    <th width="50%">Chrome / Edge · DS Download Capture</th>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/quick-view.png" alt="Sistem tepsisi hızlı görünümü ve canlı hız grafiği" width="270" /></td>
    <td align="center"><img src="docs/screenshots/browser-extension.png" alt="Tarayıcı eklentisi, otomatik yakalama ayarları ve yinelenen bağlantı uyarısı" width="309" /></td>
  </tr>
  <tr>
    <td>Arka plandaki indirmeleri ana pencereyi açmadan takip et, duraklat, sürdür veya iptal et.</td>
    <td>İndirme bağlantılarını otomatik yakala, sayfadaki dosyaları keşfet veya bir bağlantıyı elle gönder.</td>
  </tr>
</table>

*Ekran görüntüleri gerçek uygulamadan alınmıştır. Görünen hızlar örnektir; bir performans garantisi değildir.*

## Özellikler

| İndirme motoru | Masaüstü ve tarayıcı |
| :--- | :--- |
| Dosya başına 1–16 paralel bağlantı | Kompakt koyu tema ve canlı hız grafiği |
| Çok parçalı indirme ve otomatik birleştirme | Sistem tepsisinde arka planda çalışma |
| Duraklatma ve kaldığı yerden sürdürme | Tek tıkla hızlı görünüm, çift tıkla ana pencere |
| İndirme kuyruğu ve SQLite geçmişi | Chrome ve Edge için Manifest V3 eklentisi |
| Hız, kalan süre ve bağlantı sayısı | Otomatik yakalama ve sayfa bağlantısı keşfi |
| Aynı bağlantının tekrar eklenmesini önleme | Bağlantı üzerinde ve sağ tık menüsünde indirme |
| İptalde isteğe bağlı kısmi dosya temizliği | Tarayıcıdan aktarımda beş saniyelik hızlı görünüm |
| YouTube ve diğer sitelerden video/ses indirme | Video üzerinde kalite seçmeli indirme düğmesi |

## Kurulum

**Gereksinimler:** Windows 10 veya 11, internet bağlantısı; Python veya aria2 eksikse otomatik kurulum için WinGet gerekir. Bu sürüm beta aşamasındadır.

1. [En son sürümün sayfasını aç](https://github.com/doganersrm/DS-Downloader/releases/latest) ve **Assets** bölümündeki `DS_Downloader_v….zip` dosyasını indir.
2. ZIP dosyasının tamamını bir klasöre çıkart.
3. `Kurulum.bat` dosyasını çalıştır ve ekrandaki kurulum işlemlerinin tamamlanmasını bekle.
4. Oluşturulan masaüstü veya Başlat menüsü kısayolundan DS Downloader'ı aç.

Kurulum, gerekli Python bağımlılıklarını ve aria2 motorunu hazırlar; PyInstaller ile uygulamanın ve yerel tarayıcı köprüsünün EXE dosyalarını bilgisayarında oluşturur. Chrome ve Edge için Native Messaging kayıtlarını da hazırlar.

> **Not:** ZIP içerisinde önceden derlenmiş bir EXE veya MSI kurulum paketi bulunmaz. İlk tarayıcı eklentisi kurulumu aşağıdaki manuel adımları gerektirir.

Uygulamanın kurulduğu klasör:

```text
%LOCALAPPDATA%\Programs\DSDownloader
```

Varsayılan indirme konumu Windows İndirilenler klasörüdür. Ayarlardan değiştirilebilir.

## Tarayıcı entegrasyonu

Ana programdaki Ayarlar bölümünden **Chrome ile bağlan** veya **Edge ile bağlan** seçeneğine bas. Program uzantı sayfasını açar ve eklenti klasörünün yolunu panoya kopyalar.

| Google Chrome | Microsoft Edge |
| :--- | :--- |
| `chrome://extensions` | `edge://extensions` |
| Sağ üstte Geliştirici modu | Sol menüde Geliştirici modu |
| Paketlenmemiş öğe yükle | Paketlenmemiş öğe yükle |

1. İlgili tarayıcının uzantılar sayfasında geliştirici modunu aç.
2. **Paketlenmemiş öğe yükle** düğmesine bas.
3. Açılan Windows klasör seçicisinde aşağıdaki yolu seç ve onayla. Yolu tarayıcının adres çubuğuna yazma.

   ```text
   %LOCALAPPDATA%\Programs\DSDownloader\extension
   ```

4. Tarayıcıdaki uzantılar menüsünden **DS Download Capture** eklentisini sabitle.
5. Eklentiyi aç; bağlantı kendiliğinden kontrol edilir. Başlığın altında yeşil `Bağlı · 5.7.2` gibi sürüm numarasıyla biten yazıyı gör (tekrar denemek için sağ üstteki yenile simgesine bas).
6. Otomatik yakalamayı etkinleştir. Tüm dosyaları yakalamak için minimum boyutu **Tümü** olarak seç.

Eklenti Chrome Web Store veya Microsoft Edge Add-ons mağazasında yayımlanmadığından ilk kurulum kullanıcı onayı gerektirir. Bundan sonraki sürümler için ek bir şey yapman gerekmez.

### Güncelleme

5.7 sürümünden itibaren DS Downloader yeni sürümleri kendisi denetler. Yeni sürüm çıktığında ana pencerede bir şerit görünür; **Güncelle** düğmesine basman yeterli. Uygulama paketi GitHub'dan indirir, SHA-256 özetini doğrular, kapanır, yeni sürümü kurar ve kendiliğinden yeniden açılır. Ayarların, geçmişin ve yarım kalan indirmelerin korunur. Tarayıcı eklentisi de kendini otomatik olarak yeniler.

Otomatik denetimi **Ayarlar → Güncellemeler** bölümünden kapatabilir veya **Şimdi denetle** ile elle denetleyebilirsin. 5.6 veya daha eski bir sürümden geçerken bir kereye mahsus yeni paketi indirip `Kurulum.bat` dosyasını çalıştırman gerekir.

## Video indirme

5.8 sürümünden itibaren DS Downloader, YouTube dahil pek çok siteden video ve ses indirebilir. Bunun için açık kaynaklı [yt-dlp](https://github.com/yt-dlp/yt-dlp) ve [ffmpeg](https://ffmpeg.org) kullanılır.

- **Video üzerinde düğme:** Fareyi bir videonun üzerine getir; sağ üstte **Videoyu indir** düğmesi çıkar. Başka sitelerden gömülmüş oynatıcılarda (örneğin bir haber sayfasındaki YouTube videosu) da çalışır. Kaliteyi seç: En iyi, 1080p, 720p veya Sadece ses (M4A).
- **Eklentiden:** Eklenti penceresindeki **Bu sayfadaki videoyu indir** düğmesine bas.
- **Uygulamadan:** YouTube gibi bir video sayfasının bağlantısını ana pencereye yapıştır ve İndir'e bas.
- Görüntü ve ses ayrı geliyorsa otomatik olarak tek bir MP4 dosyasında birleştirilir. Video indirmeleri de duraklatılabilir, sürdürülebilir ve uygulama yeniden açıldığında kaldığı yerden devam eder.
- **YouTube güncellemeleri:** YouTube sık değişir ve yt-dlp'nin güncel olması gerekir. Uygulama yt-dlp'yi birkaç günde bir kendisi günceller; videolar birden inmemeye başlarsa Ayarlar → **Video araçlarını güncelle** ile hemen güncelleyebilirsiniz.
- **İlk kullanım:** yt-dlp ve ffmpeg ilk video indirmesinde bir kez, resmi GitHub sayfalarından indirilir (yaklaşık 160 MB: yt-dlp, YouTube doğrulaması için Deno ve ffmpeg) ve SHA-256 özetleriyle doğrulanır. yt-dlp, siteler değiştikçe çalışmaya devam etmesi için birkaç günde bir kendini günceller.
- İndirme başarısız olursa kartta anlaşılır bir mesaj çıkar ve hata türü ayırt edilir: normal erişim reddi (403), bağlantının süresinin dolması, oturum gerektirmesi ya da **Cloudflare doğrulaması**. Cloudflare doğrulaması isteyen bir video otomatik indirilemez; bu durumda uygulama videoyu tarayıcıda açmanı söyler. DS Downloader bu tür site korumalarını aşmaya çalışmaz.
- Zaten indirebildiğin dosyalar için eklenti penceresindeki dosya listesinde **Tarayıcıyla indir** seçeneği vardır; dosyayı tarayıcının kendi indirme yöneticisine verir.
- **Gelişmiş tanılama:** Ayarlar bölümünden açılır. Açıkken sorun giderme kayıtları `%LOCALAPPDATA%\\DSDownloaderV2\\video-logs` klasörüne yazılır (Ayarlar → Kayıt klasörü). Bu kayıtlara oturum bilgileri — çerezler, kimlik başlıkları, bağlantı içindeki jetonlar — hiçbir zaman yazılmaz.
- DRM korumalı içerik (Netflix, Disney+, Spotify, dijital TV platformları gibi) indirilemez. Oturum açma gerektiren veya yaş sınırlı videolar, tarayıcıda o sitede oturumun açıksa ve **Oturum çerezlerini gönder** açıksa indirilebilir.

Video indirirken sitelerin kullanım şartlarına ve telif haklarına uymak kullanıcının sorumluluğundadır. Örneğin YouTube'un kullanım şartları, YouTube'un sunduğu indirme seçenekleri dışında içerik indirilmesine izin vermez.

## Kullanım

- **Manuel indirme:** Ana pencerede HTTP/HTTPS dosya bağlantısını yapıştır ve İndir'e bas.
- **Tarayıcıdan indirme:** Otomatik yakalamayı kullan, bağlantı üzerindeki DS düğmesine bas veya eklentiden bağlantıyı gönder.
- **Hızlı görünüm:** Sistem tepsisindeki yıldırıma tek tıkla ulaş; çift tık ana pencereyi açar. Tarayıcıdan başarılı aktarım sonrası panel kendiliğinden açılır ve etkileşim yoksa yaklaşık beş saniye sonra gizlenir.
- **Arka plan:** Küçült düğmesi pencereyi görev çubuğuna indirir; X düğmesi pencereyi tepsiye gizler. Tamamen kapatmak için sistem tepsisi menüsünden Çıkış'ı seç.
- **İptal:** İstersen kısmi dosyayı ve `.aria2` devam bilgisini kalıcı olarak silebilirsin. Bu seçenek varsayılan olarak kapalıdır.

## Çok parçalı indirme nasıl çalışır?

DS Downloader, [aria2](https://github.com/aria2/aria2) motorunu kullanır. Bu yaklaşımın terminal karşılığı örneğin şöyledir:

```bash
aria2c -x 16 -s 16 -k 1M -c "https://example.com/dosya.iso"
```

Sunucu HTTP Range isteklerini desteklediğinde motor dosyanın farklı byte aralıklarını eşzamanlı indirir ve doğru konumlarına yazar. Yarım kalan işlerin devam bilgileri korunur. DS Downloader'da bu ayarları komut satırı yerine arayüzden yönetebilirsin.

16 bağlantı her zaman 16 kat hız anlamına gelmez. Gerçek hız sunucunun bağlantı ve bant genişliği sınırlarına, ağ ve disk performansına bağlıdır. Bazı sunucularda 4 veya 8 bağlantı daha iyi sonuç verebilir.

## Teknik yapı ve güvenlik

| Bileşen | Teknoloji |
| :--- | :--- |
| Masaüstü | Python, Tkinter, Pillow, pystray |
| İndirme motoru | aria2 / yerel JSON-RPC |
| İndirme geçmişi | SQLite |
| Tarayıcı eklentisi | JavaScript, Manifest V3 |
| Yerel iletişim | Chrome / Edge Native Messaging |
| EXE oluşturma | PyInstaller |

Eklenti HTTP/HTTPS sayfalarında bağlantı keşfi ve indirme yakalama için geniş site izinleri ister. Normal dosya indirmelerinde tarayıcı çerezleri aktarılmaz. **Video indirmelerinde** uygulama, siteye tarayıcınla aynı şekilde görünmek için tarayıcının User-Agent bilgisini ve videonun bulunduğu sayfayı (Referer) gönderir. **Oturum çerezlerini gönder** ayarı açıkken (varsayılan) yalnızca o videonun kendi sitelerinin (sayfa, oynatıcı, video dosyası) çerezlerini de gönderir; diğer sitelerin çerezlerine dokunulmaz. Çerezler hiçbir yere kaydedilmez: sadece indirme sürerken bellekte ve geçici bir dosyada tutulur, indirme durunca silinir. Bu ayar eklenti penceresinden kapatılabilir. Tarayıcıdaki indirme, masaüstü uygulaması işi kabul etmeden iptal edilmez; aktarım başarısız olursa eklenti tarayıcı indirmesini sürdürmeyi dener.

## Bilinen sınırlamalar ve destek

- Oturum açma gerektiren dosya bağlantıları, tek kullanımlık bağlantılar ve DRM korumalı içerik desteklenmez (oturum gerektiren videolar için yukarıdaki çerez ayarına bakın).
- Firefox desteği mevcut değildir.
- Windows ortamları, DPI ayarları ve ağ koşulları arasında farklı davranışlar oluşabilir. DS Downloader şu an **beta** aşamasındadır; otomatik testler gerçek Windows ve tarayıcı testinin yerini tutmaz.
- Açılış sorunu yaşanırsa `Guvenli_Mod.bat` kullanılabilir. Hata günlükleri `%LOCALAPPDATA%\DSDownloaderV2` altında bulunur.

Ayrıntılı değişiklik geçmişi, test kapsamı ve sorun giderme: [Teknik notlar](docs/technical-notes.md).

## Katkıda bulun

Bu proje geri bildirim ve katkılara açıktır. Hata bildirirken Windows sürümünü, DS Downloader sürümünü, ilgili tarayıcıyı ve hatayı tekrar oluşturmak için izlediğin adımları ekle. Günlük veya URL paylaşmadan önce özel bilgileri temizle.

[Hata bildir veya özellik öner](https://github.com/doganersrm/DS-Downloader/issues) · [Pull request gönder](https://github.com/doganersrm/DS-Downloader/pulls)

## Lisans

DS Downloader kaynak kodu [MIT Lisansı](LICENSE) ile yayımlanmaktadır. aria2 ve kullanılan üçüncü taraf kütüphaneler kendi lisanslarına tabidir; aria2'nin lisansı için [resmî deposuna](https://github.com/aria2/aria2) bakabilirsin.

---

<div align="center">
  <strong>DS Downloader</strong><br />
  Küçük bir ihtiyaçtan doğan, GPT desteğiyle geliştirilen açık kaynaklı bir proje.<br /><br />
  <a href="https://github.com/doganersrm/DS-Downloader">GitHub</a> · <a href="https://github.com/doganersrm/DS-Downloader/releases/latest">İndir</a> · <a href="https://github.com/doganersrm/DS-Downloader/issues">Geri bildirim</a>
</div>
