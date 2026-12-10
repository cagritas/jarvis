# JARVIS Duvara Asılabilir Vitrin Kasa v3 (Toz Şapkalı Bacalı & Yan Güç Tuşlu) — Baskı ve Montaj Rehberi

## 1. 3D Baskı Parça Listesi (`Toplam 6 Parça • ~241 gram PETG • %100 Desteksiz!`)

| STL Dosyası | Baskı Rengi | Boyut (`mm`) | Ağırlık | Görevi |
| :--- | :--- | :--- | :--- | :--- |
| `carcasa-sol-siyah.stl` | **Mat Siyah PETG** | `188 × 199 × 32` | `~56 g` | Sol çerçeve (`HDMI` + `USB-C` + **Üstü kapalı toz korumalı panjur bacanın** sol yarısı) |
| `carcasa-sag-siyah.stl` | **Mat Siyah PETG** | `188 × 199 × 32` | `~58 g` | Sağ çerçeve (`DC Şarj` + `2× USB-A` + **Sağ yan güç mandalı yuvası** + Bacanın sağ yarısı) |
| `taban-sol-beyaz-petek.stl` | **Mat Beyaz PETG** | `178.6 × 177 × 11.6` | `~64 g` | Sol petekli hava alan taban + **Sol çivi askı yuvası** (`-10 cm`) + `8 mm` duvar mesafe takozu |
| `taban-sag-beyaz-petek.stl` | **Mat Beyaz PETG** | `180.2 × 177 × 11.6` | `~63 g` | Sağ petekli hava alan taban + **Sağ çivi askı yuvası** (`+10 cm`) + Fan açıklığı + Yan güç mandalı rayı |
| `yan-guc-mandali.stl` | **Mat Siyah PETG** | `36.6 × 6.7 × 7.8` | `~0.8 g` | Sağ yan çerçeveden parmakla basılan **40° eğimli kamlı kızak tuş** |
| `guc-butonu-pimi.stl` | **Mat Siyah PETG** | `7.1 × 7.1 × 5.4` | `~0.1 g` | Yan mandal itildiğinde dikey yükselip USB kartı arkasındaki switch'e tıklayan pim |

---

## 2. 3D Baskıcıya Gönderebileceğiniz Hazır Mesaj

> *"Merhaba, ekteki `JARVIS_Duvar_Vitrin_Kasa_STL.zip` dosyasında **6 adet STL dosyası** bulunuyor (her birinden **1'er adet** basılacak, en büyük parça `188×199 mm`, tamamı **desteksiz / Support: Kapalı** basılacak şekilde tablaya düz yatırılmıştır):*
> - **`carcasa-sol-siyah.stl`**, **`carcasa-sag-siyah.stl`**, **`yan-guc-mandali.stl`** ve **`guc-butonu-pimi.stl`** → **Mat Siyah PETG**
> - **`taban-sol-beyaz-petek.stl`** ve **`taban-sag-beyaz-petek.stl`** → **Mat Beyaz PETG**
> - **Ayarlar:** `0.20 mm` katman, `3 duvar`, `%20 Gyroid` doluluk.
> *Fiyat ve teslim süresi paylaşabilir misiniz?"*

---

## 3. Reklamcı / Pleksici İçin `3 mm` Şeffaf Vitrin Camı Ölçüsü
- **Dosya:** `acrylic-363x181-3mm-lazer-kesim.dxf`
- **Malzeme & Net Ölçü:** **`3 mm` Şeffaf Pleksi**, **`363 mm × 181 mm`**, dört köşesi **`R11.5 mm` yuvarlatılmış**

---

## 4. Yandan Basmalı Güç Tuşu ve Toz Korumalı Baca Nasıl Çalışır?
1. **Toz Korumalı Üst Baca:** Kasa duvarda dikey asılıyken bacanın en üst tavanı **tamamen kapalıdır**; yukarıdan düşen ev tozu radyatör yapraklarının içine giremez. İçerideki `42°` eğimli yönlendirici rampa, sıcak havayı şapkanın altındaki **öne ve yanlara bakan panjur kanallarından** (duvarı da ısıtmadan) odaya tahliye eder.
2. **Sağ Yandan Basmalı Kamlı Güç Tuşu:** Kasanın arkasına el sokmanıza hiç gerek yoktur! Sağ beyaz tabandaki ray kanalına önce `yan-guc-mandali` parçasını, üzerindeki dikey deliğe de eğimli yüzeyi aşağı bakacak şekilde `guc-butonu-pimi` parçasını bırakın. Sağ yan çerçeveden dışarı uzanan düğmeye parmağınızla yandan bastığınızda, içteki `40°` rampa dikey pimi yukarı kaldırıp USB kartının arkasındaki güç tuşuna pürüzsüzce tıklar!
