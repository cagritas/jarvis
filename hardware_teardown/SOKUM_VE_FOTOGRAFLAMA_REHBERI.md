# HP Laptop 15s-eq3004nt (`Board ID: 89FC`) — Sıfır-Hasar Söküm ve Şerit Metre + A4 Fotoğraflama Rehberi

Bu kılavuz, elinizde **yalnızca şerit metre / mezura** varken hiçbir parçaya zarar vermeden laptopu sökmek ve bir sonraki aşamada çizeceğimiz 3D kasanın vida deliklerini **`< 0.5 mm` hassasiyetle** tutturmamızı sağlayacak verileri toplamak için hazırlanmıştır.

---

## 1. Başlamadan Önce Masada Hazır Olması Gerekenler
1. **İnce Yıldız Tornavida (`PH0` veya `PH1`)**
2. **Plastik Kart / Pena** *(eski kredi/market kartı veya gitar penası — kasa tırnaklarını açarken metal tornavida kullanmayın, plastiği ezer ve devreyi çizer)*
3. **Şerit Metre / Mezura**
4. **3–4 Adet Beyaz A4 Kağıdı (`210 x 297 mm`)** + **Kuru Karton Parçası** *(anakartı üzerine koymak ve fotoğrafta milimetrik kalibrasyon referansı olarak kullanmak için!)*
5. **Kağıt Bant / Şeffaf Bant + Kalem:** Bir A4 kağıdına `Alt Kapak`, `Batarya`, `Fan`, `Menteşe`, `Anakart`, `Alt Kartlar` şeklinde 6 kutu çizin; çıkan her vidayı anında kendi kutusuna bantlayın.

---

## 2. Parça Yakmayan 4 Altın Kural

1. **Çelik Şerit Metreyi Çıplak Anakarta Değdirmeyin:** Çelik şerit metrenin gövdesi ve ucundaki metal kanca iletkendir. Anakartın üstüne koyarsanız hem ince bakır yolları çizebilir hem de statik/kapasitif kısa devre yapabilir. Metreyi her zaman A4 kağıdının **1–2 cm dış kenarına, masanın üzerine düz** yatırın.
2. **Batarya Sökülmeden `eDP` Ekran Kablosuna Dokunmayın:** Alt kapak açılır açılmaz **ilk iş** `HW03XL` bataryayı ayırıp güç tuşuna **15 saniye** basılı tutmaktır. Batarya takılıyken ekran soketini oynatmak 19V arka ışık hattını doğrudan Ryzen işlemciye kısa devre yaptırır.
3. **Anakart Üzerindekileri Sökmeyin:** `2x8 GB RAM`, `1 TB Crucial P3 SSD`, `M.2 Wi-Fi kartı` ve `Bakır Soğutucu Boru` anakart üzerinde **takılı kalsın**. Bakır boruyu sökmek çalışan fabrika termal macununu bozar; RAM/SSD sökmek gereksiz statik elektrik riski yaratır.
4. **3 Konnektör Tipini Doğru Ayırın:**
   * **Yassı Şerit Kablolar (`ZIF` — Klavye, Touchpad, Yan USB, Güç Tuşu):** Kabloyu çekmeden önce soketin üzerindeki minik siyah/beyaz plastik mandalı tırnakla **90° yukarı kaldırın**. Mandal kalkınca kablo sıfır güçle kendiliğinden kayar. *(Güç tuşu ve Yan USB kartının kendi üstündeki şerit uçlarını hiç sökmeyin, sadece anakart tarafını açın!)*
   * **Telli Fişler (Fan, DC Şarj, Hoparlör):** Mandal yoktur; **asla kablolardan çekmeyin**, tırnakla plastik soket başlığının iki yanından tutup yatay çekin.
   * **Wi-Fi Anten Uçları (`MHF4` — `1 Siyah` ve `2 Beyaz`):** Yanlara çekiştirmeyin; tırnak ucu veya plastik kürdanla **tam dik (90°) yukarı** tık diye attırın.

---

## 3. Sadece Şerit Metre Varken `< 0.5 mm` Hassasiyet Nasıl Yakalanır?

Elinizde kumpas olmadığı için vida deliklerinin koordinatlarını veya HDMI/USB port aralıklarını metreyle ölçmeye çalışıp yorulmayın! Şu iki tekniği uygulamanız yeterli:

### Teknik A — "Beyaz A4 Kağıdı + 2x Zoom Dik Fotoğraf" (Yatay `X / Y` Kalibrasyonu)
Standart bir A4 kağıdı fabrikadan tam **`210.0 mm x 297.0 mm`** çıkar.
1. Söktüğünüz parçayı (örneğin `P-01` Anakartı) düz masadaki beyaz A4 kağıdının tam ortasına koyun. *(Anakart A4'ten taşarsa 2 adet A4 kağıdını yan yana sıfıra sıfır bantlayabilirsiniz: `420 x 297 mm` olur, Excel notuna "2 A4 yan yana" yazmanız yeter!)*
2. Şerit metreyi ~35 cm açıp A4 kağıdının hemen dış kenarına (parçaya değmeden) düz duracak şekilde yatırın.
3. Telefonu parçaya çok yaklaştırmayın (yakın çekimde kamera merceği kenarları büker!). Telefonu **45–50 cm yukarı kaldırın**, kamerada **`2x` yakınlaştırmayı (zoom)** seçin ve kağıdın **4 köşesi de kadrajda tam görünecek şekilde 90° tam tepeden** net bir fotoğraf çekin.
4. Ek olarak anakartın portlarının olduğu kenardan **masa/göz hizasına eğilerek yandan** 1 fotoğraf çekin.

### Teknik B — "10 cm Başlangıçlı Metre" (Dikey `Z` Yüksekliği ve Kablo Boyu İçin)
Şerit metrelerin `0` ucundaki metal tırnak 1–1.5 mm ileri geri oynar ve küçük ölçülerde hata yaptırır:
* Bir parçanın yüksekliğini veya kablo uzunluğunu ölçerken ucunu `0`'a değil, metrenin net **`10 cm` (`100 mm`) çizgisine** hizalayın.
* Bitiş noktasını okuyup `10 cm` çıkarın ve Excel'e **milimetre (`mm`)** cinsinden yazın.
  * *Örnek:* Kablo `10 cm` çizgisinden `18.4 cm` çizgisine kadar uzandıysa → `8.4 cm` = Excel'e **`84`** yazın.

---

## 4. Adım Adım Söküm Sırası (Excel `1_Sokum_Adimlari` Sekmesiyle Birebir)

1. **`S-00` Kapatma:** `ssh jarvis 'sudo poweroff'` → Adaptörü çek → Ellerini topraklı metale dokundur.
2. **`S-01` Alt Kapak:** Öndeki açık vidaları sök → Üst ve alt uzun kauçuk şeritleri uçtan kaldırıp altındaki gizli vidaları sök → Plastik kartla kenar tırnaklarını aç → İlk iş `photos/00_sokum_oncesi_genel/` fotoğrafını çek!
3. **`S-02` Batarya & Deşarj:** `HW03XL` batarya vidalarını sök → Soketi yatay geri çekip bataryayı al → Güç tuşuna **15 saniye** basılı tut.
4. **`S-03` Fan & Hoparlör:** Fanın (`P-02`) ve hoparlörün (`P-08`) 4-pinli fişlerini çıkar; sadece fanın vidalarını söküp fanı al *(bakır boruya dokunma)*.
5. **`S-04` ZIF Şeritler:** Anakart üzerindeki Klavye, Touchpad, Yan USB (`P-05`) ve Güç Tuşu (`P-03`) ZIF mandallarını 90° kaldırıp şeritleri çek.
6. **`S-05` Wi-Fi & Ekran Kablosu:** Wi-Fi kartındaki `1` ve `2` anten çıtçıtlarını dik yukarı attır; `eDP` ekran soketini düz çekip kabloları kanallardan kurtar.
7. **`S-06` Menteşeler & DC Şarj:** Sol/sağ menteşe vidalarını söküp menteşeleri yukarı kaldırarak ekranı (`P-09`) ayır; sağ menteşe altındaki kablolu DC şarj soketini (`P-04`) boşa çıkar.
8. **`S-07` Anakart (`P-01`):** Ok işaretli anakart vidalarını söküp anakartı kenarlarından tutarak kuru karton üstündeki beyaz A4 kağıdına al.
9. **`S-08` Alt Kartlar & Antenler:** Üst kasadaki `P-03` (Güç Tuşu) ve `P-05` (Yan USB) kartlarının vidalarını söküp plastik kartla nazikçe kaldır. Wi-Fi antenlerini (`P-06`) ekran çerçevesinden ılık saç kurutma makinesiyle acele etmeden sök *(veya ekranı hiç bozmayıp hazır yapışkanlı `MHF4` anten seçeneğini işaretle)*.
10. **`S-09` Fotoğraf & Excel:** Her parçayı ilgili `photos/P0X_...` klasörüne A4 üzerinde fotoğrafla ve [`JARVIS_Sokum_ve_Parca_Olcum_Tablosu.xlsx`](JARVIS_Sokum_ve_Parca_Olcum_Tablosu.xlsx) içindeki **sarı hücreleri** doldur.
11. **`S-10` Kısa Canlılık Testi:** Kuru karton üzerinde anakarta sadece `P-02` Fan, `P-03` Güç Tuşu ve `P-04` DC Şarj kablosunu tak; adaptörü bağlayıp güç tuşuna bas; 45 sn sonra MacBook'tan `ssh jarvis` çalıştığını görüp `ssh jarvis 'sudo poweroff'` ile kapat.

---

## 5. Ölçüm Kaydı ve Sonraki Adım
* Çekilen fotoğraflar `hardware_teardown/photos/` altındaki ilgili klasörlerde arşivlenir.
* Doldurulan [`JARVIS_Sokum_ve_Parca_Olcum_Tablosu.xlsx`](JARVIS_Sokum_ve_Parca_Olcum_Tablosu.xlsx) kaydedilir (`Cmd + S`).
* Kalibrasyon ölçümleri [`3Dprint/`](../3Dprint/) parametrik CAD modellemesine doğrudan girdi olarak aktarılır.
