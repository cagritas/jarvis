# HP Laptop 15s-eq3004nt (Board ID 89FC) — Söküm ve 3D Kasa Kontrol Listesi

Bu rehber, yazılımsal **Faz 0** hazırlığı tamamlanan `jarvis` cihazını fiziksel olarak söküp özel 3D baskı kasaya güvenli şekilde yerleştirmeniz içindir.

---

## 1. Söküm Öncesi Hazırlık ve Güvenlik (ESD & Güç)
1. Cihazı MacBook üzerinden temiz şekilde kapatın:
   ```bash
   ssh jarvis 'sudo poweroff'
   ```
2. Adaptörü çıkarın, alt kapağı açın ve **ilk iş `HW03XL` batarya soketini anakarttan ayırın**.
3. Anakart üzerinde kalan kondansatör akımını boşaltmak için güç tuşuna **10 saniye** basılı tutun.
   > **KRİTİK UYARI:** `eDP` ekran kablosunu **batarya takılıyken kesinlikle sökmeyin**; arka aydınlatma hattındaki 19V akım anakart üzerindeki display sigortasını yakabilir.

---

## 2. Parça Sökümü ve 3D Kasaya Aktarılacak Modüller
* **eDP Ekran Kablosu ve Üst Kapak:** Menteşe vidalarını söküp ekran panelini gövdeden ayırın (`eDP` konnektörü boşta kalacak; sistem artık `HDMI-A-1` sanal EDID ile kör açılış yapmaya hazır).
* **Wi-Fi / Bluetooth Antenleri (Çok Önemli):** M.2 Wi-Fi kartından çıkan 2 ince anten kablosu ekran çerçevesinin içine uzanır. Bakır/folyo anten pedlerini kırmadan sökün ve 3D baskı kasanın **iç yan plastik duvarlarına** birbirinden 5–8 cm mesafeyle yapıştırın. Metal vida veya soğutma bloğunun üzerine denk getirmeyin.
* **Bağımsız Güç Tuşu Alt Kartı (`flex` kablolu):** 3D kasanın ön veya yan duvarında dışarıdan parmakla basılabilecek bir tuş yuvası bırakın. *(HP `F.17` BIOS'ta elektrik gelince otomatik açılma özelliği olmadığı için bu tuş hayatidir.)*
* **G/Ç Alt Kartları ve Kablolu DC Güç Soketi:** Sol USB/Ses alt kartını ve DC güç soketini arka panel yuvalarına gerginlik olmayacak şekilde sabitleyin.

---

## 3. Termal Tasarım, Filament ve SSD Koruması
* **Filament Seçimi:** Fan egzoz çıkışındaki hava yük altında 60–65°C görebileceği için kasayı **PETG**, **ABS** veya **ASA** ile basın (**PLA kullanmayın**, zamanla ısıdan eğilir).
* **Hava Akışı:** Anakart altındaki fan emiş ızgarasını ve bakır ısı borusu egzoz çıkışını 3D kasanın hava kanallarıyla birebir hizalayın; kasa ayaklarında en az 5–8 mm yerden yükseklik bırakın.
* **Crucial P3 NVMe Soğutma:** M.2 SSD üzerine 1–1.5 mm kalınlığında ince bir termal ped/alüminyum soğutucu eklemek QLC NAND ömrünü uzatır.

---

## 4. `HW03XL` Li-Polymer Batarya Kararı
HP `F.17` BIOS'ta şarjı %80'de durduran bir koruma yoktur. 7/24 fişe takılı kapalı bir 3D kasada batarya güvenliği için iki yoldan birini seçin:
1. **Seçenek A (En Güvenli — Önerilen):** `HW03XL` bataryayı kasa dışında bırakın. Laptopun adaptör girişini harici bir **19V Mini DC UPS** üzerinden besleyin. Hem elektrik kesintisinde kapanmaz hem kasa küçülür hem de kasa içi batarya şişme/yangın riski sıfırlanır.
2. **Seçenek B (Bataryayı Kasada Tutacaksanız):** Adaptörü **akıllı prize** (Home Assistant uyumlu) takın. Bataryayı anakartın sıcak işlemci bölgesinden mümkün olduğunca izole bir bölmeye koyun; Faz 1'de `upower` üzerinden %80'de şarjı kesip %30'da açan otomasyonu aktif edeceğiz.

---

## 5. Kasayı Vidalamadan Önce Masaüstü "Kör Açılış" Testi
3D kasanın vidalarını tamamen kapatmadan önce anakartı masaüstünde şu 3 testten geçirin:
1. **eDP Sökülü + HDMI Takılı Değilken Açılış:** Sadece güç kablosuyla cihazı açın. 45 saniye içinde MacBook'tan `ssh jarvis` ile bağlanıp `DISPLAY=:0 xrandr --query` çıktısında `HDMI-A-0 connected 1920x1080+0+0` gördüğünüzü doğrulayın.
2. **TV'ye HDMI Bağlama Testi:** HDMI kablosunu TV'ye takın; masaüstünün TV'de tam ekran göründüğünü ve ses çıkışının HDMI'a geçebildiğini doğrulayın.
3. **Sıcaklık Kontrolü:** `sensors` komutuyla boştaki ve kısa yük altındaki CPU (`Tctl`) ile NVMe (`Composite`) sıcaklıklarının normal aralıkta (boşta 35–48°C) kaldığını kontrol edip kasayı kapatın.

---

## 6. Hatırlatma: Harici Mikrofon ve Kamera
Laptop ekranını söktüğünüzde ekran çerçevesindeki dahili mikrofon ve kamera da ayrılmış olur. Jarvis sesli etkileşim ve görsel algı aşamasına geçtiğimizde 3D kasanın veya TV'nin yanına harici bir **USB Mikrofon (tercihen yankı engellemeli)** ve **USB Webcam** bağlayacağız. *(PipeWire WebRTC yankı engelleme servisi yazılımda şimdiden hazırlandı.)*
