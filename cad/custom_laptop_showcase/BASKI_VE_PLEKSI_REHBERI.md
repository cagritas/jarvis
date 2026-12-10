# JARVIS Duvara Asılabilir Panoramik Vitrin Kasa (`36,8 × 18,6 × 3,2 cm`) — Baskı, Pleksi ve Montaj Rehberi

Bu paket, doğrudan söktüğünüz **`35,5 × 16,5 cm` orijinal metal plaka (`metalplaka.HEIC`)** ve üzerindeki `30,0 cm` çelik cetvel referans alınarak **bataryasız ve jak kartsız** panoramik duvar tablosu formunda sıfırdan üretilmiştir.

---

## 1. Parça ve Renk Listesi (`Toplam 5 Adet 3B Baskı Parçası — Sıfır Destek!`)

| STL Dosyası | Baskı Rengi | Boyut (`mm`) | Özellik |
| :--- | :--- | :--- | :--- |
| `carcasa-sol-siyah.stl` | **Mat Siyah PETG** | `188 × 186 × 32` | Sol dış çerçeve (`HDMI` + `USB-C` + Üst Egzoz sol yarısı) |
| `carcasa-sag-siyah.stl` | **Mat Siyah PETG** | `188 × 186 × 32` | Sağ dış çerçeve (`DC Şarj` + `2× USB-A` + Üst Egzoz sağ yarısı) |
| `taban-sol-beyaz-petek.stl` | **Mat Beyaz PETG** | `178 × 175 × 11.6` | Sol petekli hava alan taban + **Sol çivi askı yuvası** + `8 mm` duvar mesafe ayağı |
| `taban-sag-beyaz-petek.stl` | **Mat Beyaz PETG** | `178 × 175 × 11.6` | Sağ petekli hava alan taban + **Sağ çivi askı yuvası** + Fan emiş açıklığı + Güç pimi yuvası |
| `guc-butonu-pimi.stl` | **Mat Siyah PETG** | `11.2 × 11.2 × 13.5` | Sağ arka kenardan güç butonuna basan gizli pim |

> **Önemli Baskı Avantajı:** En büyük parça `188 × 186 mm` olduğu için en küçük `220×220 mm` (Ender 3 vb.) ve `256×256 mm` (Bambu Lab) yazıcılara bile rahatça sığar ve **tamamı %100 desteksiz (`Support: Kapalı`)** basılır!

---

## 2. 3D Baskıcıya Gönderebileceğiniz Hazır Mesaj (Kopyala-Yapıştır)

`JARVIS_Duvar_Vitrin_Kasa_STL.zip` dosyasını gönderirken şu mesajı iletebilirsiniz:

> *"Merhaba, ekteki ZIP dosyasında duvara asılacak ince bir çerçeveye ait **5 adet STL dosyası** bulunuyor (her birinden **1'er adet** basılacak, en büyük parça `188×186 mm`, tamamı **desteksiz / Support: Kapalı** basılacak şekilde tablaya düz yatırılmıştır):*
> - **`carcasa-sol-siyah.stl`**, **`carcasa-sag-siyah.stl`** ve **`guc-butonu-pimi.stl`** → **Mat Siyah PETG**
> - **`taban-sol-beyaz-petek.stl`** ve **`taban-sag-beyaz-petek.stl`** → **Mat Beyaz PETG**
> - **Ayarlar:** `0.20 mm` katman, `3 duvar`, `%20 Gyroid` doluluk.
> *Fiyat ve teslim süresi paylaşabilir misiniz?"*

---

## 3. Reklamcı / Pleksici İçin `3 mm` Şeffaf Vitrin Camı Ölçüsü

Reklamcıya `acrylic-363x181-3mm-lazer-kesim.dxf` dosyasını verebilir veya doğrudan şu ölçüyü söyleyebilirsiniz:
- **Malzeme:** **`3 mm` Şeffaf Pleksi (Akrilik)**
- **Net Ölçü:** **`363 mm × 181 mm`**, dört köşesi **`R11.5 mm` yuvarlatılmış**

---

## 4. Kurulum ve Duvara Asma Adımları

1. **Termal Macun Kontrolü:** Bakır soğutucuyu Ryzen 7 işlemciye sabitlemeden önce işlemci kristalinin üzerine mutlaka taze termal macun sürün.
2. **İsteğe Bağlı Beyaz Yalıtım Görünümü:** Beyaz petekli taban zaten 3D yazıcıdan **bembeyaz** çıkacak; metal plakanın sağ altındaki siyah yalıtım kağıdının boş kalan kısmına da beyaz yapışkanlı folyo (veya beyaz akrilik boya) uygularsanız içerisi komple bembeyaz görünür.
3. **Tabanı Birleştirin:** `taban-sol-beyaz-petek` ve `taban-sag-beyaz-petek` parçalarını arka ortadaki kirişten 3 adet `M3 × 12 mm` vida + somun ile birleştirin.
4. **Metal Plakayı Oturtun:** Üzerinde anakart, fan, bakır soğutucu, SSD ve sağ USB kartı takılı olan `35,5 × 16,5 cm` metal plakanızı beyaz petekli tabanın düz yüzüne koyun (`HDMI` ve `USB-C` sola, `Bakır Soğutucu` üste, `USB-A` sağa bakacak şekilde hizalayıp **çift taraflı 3M VHB bant** veya petek deliklerinden ince beyaz plastik kelepçe ile sabitleyin). `DC Şarj` soketini sağ üstteki yuvasına oturtun ve `guc-butonu-pimi` parçasını sağ arkadaki deliğe takın.
5. **Siyah Çerçeve & Pleksi Cam:** `3 mm` şeffaf pleksi camı ve iç tabanı sol taraftan `carcasa-sol-siyah`, sağ taraftan `carcasa-sag-siyah` kanallarına sürerek kapatın; arkadan **6 adet gizli `M3 × 10 mm` vida** ile sabitleyin *(dış çerçevede tek bir vida başı bile görünmez!)*.
6. **Duvara Tablo Gibi Asma (`Tam 20,0 cm`):** Duvarda terazi ile yatay bir çizgi üzerinde aralarında **tam `20,0 cm` (`200 mm`)** olan 2 adet çivi/vida çakın ve kasayı arkadaki kilitli anahtar deliği yuvalarından asın (`8 mm` arka takozlar sayesinde duvardan otomatik hava boşluğu kalacaktır).
