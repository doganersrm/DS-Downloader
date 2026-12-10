# DS Downloader v5.6 Beta

Kompakt Windows indirme yöneticisi (Python/Tkinter + aria2 + Chrome/Edge Manifest V3).

## Güncelleme ve kurulum
1. Eski uygulamayı tepsiden **Çıkış** ile tamamen kapatın. Aktif işlerin oturumu kaydedilir.
2. ZIP'i ayrı bir klasöre çıkartıp `Kurulum.bat` dosyasını çalıştırın. Kurulum mevcut `%LOCALAPPDATA%\Programs\DSDownloader` klasörünü günceller, gerekli bağımlılıkları kurar ve Windows EXE'lerini yerel olarak oluşturur.
3. Chrome `chrome://extensions`, Edge `edge://extensions`: daha önce yüklenmiş DS Download Capture eklentisini **Yenile** düğmesiyle güncelleyin. Sabit eklenti ID korunmuştur. İlk kurulumda geliştirici modunu açıp Paketlenmemiş öğe yükle üzerinden `%LOCALAPPDATA%\Programs\DSDownloader\extension` klasörünü seçin.
4. Eklentiyi açın. Test sonucu `Bağlı · 5.6.0` olmalıdır. Otomatik yakalamayı açın; önceki minimum boyut tercihi korunur (her dosya için Tümü seçin).
5. Normal, oturum gerektirmeyen HTTP/HTTPS dosyası indirmeyi deneyin. Aktarım başarılı olduğunda sağ alttaki mini panel otomatik açılır.

Eklenti mağazada yayımlanmadığından Chrome/Edge ilk kurulumda manuel onay ister. Dosya indirmelerinde çerezler, kimlik doğrulama bilgileri, DRM ve tek kullanımlık URL'ler desteklenmez. Video indirmeleri (yt-dlp) tarayıcının User-Agent ve Referer bilgisini, ayar açıksa yalnızca videonun kendi sitelerinin çerezlerini kullanır; çerezler kalıcı olarak saklanmaz. Tarayıcı indirmesi, uygulamada bekleyen iş oluşturulmadan iptal edilmez. Devralma başarısızsa eklenti tarayıcı indirmesini sürdürmeyi dener.

## 5.6: Düzeltmeler
- Başarılı kullanıcı iptalinde iş aria2 sonuç listesinden ve SQLite geçmişinden kaldırılır. Silme kutusu seçilmediyse kısmi dosya ve devam bilgisi korunur. Seçildiyse önce indirme durdurulur, dosya kimliği ve diğer işlerle çakışma kontrol edilir, iptal doğrulanır, dosya ile `.aria2` kontrol dosyası temizlenir. aria2'nin kontrol dosyasını yeniden oluşturması ve geçici dosya kilitleri için ek kontroller vardır. Doğrulama veya temizleme başarısızsa güvenlik nedeniyle kayıt/hata gösterilir; başka dosyalar otomatik silinmez.
- Önceki iptal kayıtlarını bir kayda sağ tıklayıp **İptal edilen kayıtları temizle** ile kaldırabilirsiniz. Bu sadece listeyi temizler, eski kısmi dosyalara dokunmaz. Eski `.aria2` dosyaları ancak aynı dosyaya ait aktif/duraklatılmış iş olmadığından ve yeniden devam etmek istemediğinizden eminseniz elle silinmelidir.
- Alt üç nokta düğmesi ve liste sağ tık menüsündeki klasör seçeneği kaldırıldı. Alt **Klasör** düğmesi doğrudan ayarlardaki kayıt klasörünü açar. Yeni kullanıcılar için varsayılan `Downloads` (İndirilenler); mevcut kullanıcı tercihi korunur.
- Ayarlar ilk tıkta, ana pencerenin ortasında, koyu özel başlıkla açılır ve başlığından sürüklenebilir. Klasör seçme penceresinin sahibi ayarlar ekranıdır.
- **–** ana pencereyi normal görev çubuğuna küçültür. Görev çubuğundan açınca özel başlık geri gelir. **X** pencereyi gizler ve sistem tepsisindeki yıldırım üzerinden çalışmaya devam eder. Tepsi hazır değilse görev çubuğuna küçültme güvenli yedek davranıştır. Tepsi tek/çift tık ve otomatik mini panel davranışı korunur. Gerçek çıkış tepsi menüsünden/mini güç simgesinden yapılır.
- Chrome ve Edge bağlantı düğmeleri ayrı, numaralı yönergeler gösterir; doğru uzantı sayfası otomatik açılır ve klasör yolu panoya kopyalanır.

### İlk tarayıcı kurulumu
Chrome: `chrome://extensions` → sağ üst **Geliştirici modu** → **Paketlenmemiş öğe yükle**. Edge: `edge://extensions` → sol menüde **Geliştirici modu** → **Paketlenmemiş öğe yükle** (dar pencerede menüyü açın). Açılan Windows klasör seçicisinde panodaki yolu Ctrl+V ile yapıştırın ve **Klasör Seç** deyin. Daha önce yüklediyseniz yalnızca **Yenile** ve açık sayfaları yenileme yeterlidir. Uzantılar menüsünde DS Download Capture'ı sabitleyin, açın, Test'e basın ve otomatik yakalamayı etkinleştirin. Mağaza dışı ilk yükleme kullanıcı onayı gerektirir.

Resmî rehberler: https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world ve https://learn.microsoft.com/en-us/microsoft-edge/extensions/getting-started/extension-sideloading .

## 5.5: İptal ve klasör erişimi
- Mini panelde her aktif, sıradaki veya duraklatılmış işin yanında küçük kare iptal düğmesi vardır. Ana ve mini pencere aynı özel koyu temalı onayı kullanır.
- “Kısmi dosyayı da sil (kalıcı)” varsayılan olarak kapalıdır. Seçilirse iptal doğrulandıktan sonra yalnızca doğrulanmış dosya ve varsa `.aria2` kontrol dosyası silinir; çöp kutusuna gönderilmez. Başka bir işin kullandığı, ana dosyası değişmiş veya güvenli biçimde doğrulanamayan hedefler silinmez. Dosya konumu henüz belli değilse yalnızca iptal yapılabilir.
- Ana pencerede İptal yanındaki Klasör düğmesi ayarlardaki indirme klasörünü açar. İndirme satırına çift tıklamak ise seçili dosyanın bulunduğu klasörü açar.
- Önceki ayarlar ve geçmiş korunur; Windows üzerinde gerçek entegrasyon testi gereklidir.

## 5.4: İşlem geri bildirimi ve koyu bildirimler
- Düğmeler fare üzerine gelince hafif renk değiştirir, basılı durum ve 160 ms tıklama geri bildirimi vardır. Geçersiz veya bekleyen işlemler devre dışıdır.
- Ana ve mini pencere aynı işlem kuyruğunu kullanır. Bir dosya için bekleyen ikinci duraklatma/sürdürme/iptal komutu kabul edilmez. Mini panel bekleyen işlemi metinle gösterir.
- Yerel aria2 kontrol ve durum çağrılarının zaman aşımı 2 saniyeden 8 saniyeye, diğer çağrılar 4 saniyeye çıkarıldı. Zaman aşımı sonrası hedef durum sorgulanır; mutasyon körlemesine tekrarlanmaz. Uygulanmış işlem oturum kaydetme hatası nedeniyle başarısız sayılmaz; periyodik kaydetme etkin kalır.
- Tarayıcı istekleri tek tek işlenir ve UI işlem komutları sonraki tarayıcı isteklerine göre önceliklidir; devam eden bir ağ doğrulaması anında kesilmez.
- Hata, bilgi, mükerrer bağlantı, tarayıcı kurulum rehberi ve iptal onayları özel koyu temalı pencerelerde gösterilir. Mini panelden başlatılan bir işlemin hatası panel açıkken içindeki mesaj alanında görünür. Otomatik açık mini panel bekleyen işlem veya hata mesajı sürerken gizlenmez; dışarı tıklayarak kapatılabilir.
- Windows klasör seçim penceresi işletim sistemine aittir ve değiştirilmemiştir. Gerçek Windows RPC zaman aşımı sorununun kaynağı kullanıcı günlükleri olmadan kesinleştirilememiştir.

## 5.3: Aynı bağlantının ikinci kez indirilmesi
- Eklentide yinelenen eşzamanlı gönderimler ve bağlantı üstü düğmenin olay yayılımı engellenir.
- Masaüstü motoru aynı URL'yi aktif, sırada veya duraklatılmış işlerde tekrar kabul etmez. aria2'nin halen tuttuğu tamamlanmış kayıt ve dosya varsa da uyarır; geçmişi temizleyerek yeniden indirmek mümkündür. Eski SQLite geçmişinde URL tutulmadığından eski tamamlanan indirmeler karşılaştırılmaz.
- Tarayıcı devralması, manuel ekleme ve farklı tarayıcılar ortak kontrole tabidir. Yönlendirmede özgün ve son URL karşılaştırılır (çalışan oturumda); farklı sorgu parametreleri ve farklı ayna URL'leri farklı bağlantı kabul edilir.
- Mevcut iş korunur; ikinci DS işi açılmaz. Tarayıcıdaki kopya yalnızca mevcut DS işinin güvenli olduğu doğrulanınca iptal edilir. Bekleyen aktarım çakışmasında tarayıcı kopyası korunur. Önceden oluşmuş mükerrer işler otomatik silinmez.
- Eklentiyi yeniledikten sonra açık sayfaları da yenileyin.

## Arayüz
- Ana pencere 790 × 410 mantıksal piksel; özel başlık, hız grafiği, filtreler, gerçek parça ve bağlantı sayısı göstergeleri.
- 16 mantıksal piksel boyutunda kenarları yumuşatılmış özgün çizgi ikonları; ikon düğmeleri varsayılan olarak arka plansız. Sağ tık menüsü yalnızca DS Downloader başlığı, ince ayırıcı çizgiler ve mavi zemin üzerinde metin içerir. Windows sistem DPI farkındalığı ilk pencere öncesi etkinleştirilir; temel pencere ve kontrol boyutları ölçeklenir. Çoklu monitör ve gerçek yüksek DPI testi henüz yapılmadı. İnce scrollbar ve başlıksız ayarlar korunur.
- Tepsiye tek tık: sabit 256 piksel genişlikte mini panel. Çift tık: ana pencere. Sağ tık: koyu özel menü.
- Mini panel sürüklenmez, aktif/son aktarılan dosyayı, toplam hızı, ilerlemeyi ve kalan süreyi gösterir. Eklentinin başarılı ekleme/devralma olayından sonra açılır ve beş saniye etkileşim olmazsa yaklaşık 200 ms kayarak kapanır. Dışarı tıklama kapatır. Üstte toplu duraklat/sürdür/çıkış, altta ana pencere ve klasör.
- Windows 11 dış pencere köşeleri için DWM tercih ayarı korunur; sistem bunu desteklemezse dış köşeler düz kalabilir. Windows DPI/çoklu monitör görünümü burada test edilmedi; konum birincil çalışma alanına göre hesaplanır.

## Performans
- 1–16 paralel bağlantı (varsayılan 16), minimum parça boyutu 1 MiB; önceki kullanıcı ayarı korunur.
- Yeni aria2 global disk önbelleği 64 MiB (varsayılan 16 MiB yerine); disk I/O darboğazında fayda sağlayabilir.
- HTTP keep-alive açık, global hız sınırı 0 (sınırsız). TLS doğrulaması ve yeniden deneme ayarları korunur.
- Değişmeyen tamamlanmış geçmiş kayıtları tekrar yazılmaz.
- Gerçek hız sunucu, internet ve disk hızına, Range desteğine ve bağlantı sınırlamalarına bağlıdır. Tek sunucuda 16 aria2 bağlantısı sınırını aşmıyoruz; hız artışı ölçülmedi. 16 bağlantı bazı sunucularda yavaşlamaya neden olabilir, 4/8 de deneyilebilir.

## Veriler ve sorun giderme
Mevcut `%LOCALAPPDATA%\DSDownloaderV2` veri klasörü, SQLite geçmişi, ayarları ve aria2 oturumu korunur. Yarım kalan dosyaların `.aria2` kontrol dosyalarını silmeyin. Ayarlar ekranından klasör ve bağlantı sayısı değiştirilebilir.
Açılış kilitlenirse `Guvenli_Mod.bat` çalıştırın; `startup.log`, `startup-stack.log`, `engine.log` dosyalarını kontrol edin. Güvenli mod tepsi ve özel başlıkları devre dışı bırakır.

## Testler
Linux/Xvfb üzerinde 27 çekirdek/işlem testi (kontrol dosyası yenileme, geçici kilit, gerçek dosya değişimi ve geçmişten kaldırma dahil), 5 tarayıcı aktarım simülasyonu, normal/güvenli mod açılış, ana/mini UI, tek/çift tıklama, otomatik gizlenme, ayarlar, özel menü, tıklama/hover, komut tekrarını engelleme, panel içi hata ve koyu iptal onayı test edildi. Yeni pencere regresyon testleri Openbox altında ilk tıkta ortalanmış ayarlar, sürükleme bağları, tarayıcı yönergesi, menü sadeleştirme, görev çubuğuna küçültme/geri yükleme ve tepsiye gizleme/geri yüklemeyi doğrular. Testlerde motor ve tarayıcı davranışları simüle edilmiştir. `tests/` altında kaynak testleri vardır. Windows EXE derleme, gerçek tepsi mesajları, Chrome/Edge entegrasyonu ve gerçek ağ performansı hedef bilgisayarda doğrulanmalıdır. ZIP hazır EXE içermiyor; kurulum EXE'leri oluşturur.
