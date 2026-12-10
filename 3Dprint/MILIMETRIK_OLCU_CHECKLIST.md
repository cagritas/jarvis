# JARVIS — Milimetrik Konum ve Port Boyutu Doğrulama Checklist'i

Elindeki **30 cm çelik cetvelle** doğrudan `metalplaka` üzerindeki gerçek parçaları ölçüp 3B baskı dosyalarındaki (`stl/`) yuvalarla tek tek karşılaştırabilmen için tüm koordinatları ve pencere boyutlarını çıkardım.

![Milimetrik Ölçü ve Hiza Kontrol Şeması](Milimetrik_Olcu_Kontrol_Semasi.png)

> [!IMPORTANT]
> **Cetveli Nereye Tutacaksın? (2 Sabit Fiziksel Referans Çizgisi)**
> - **Yatay `0` Noktası (`Sol Plaka/Anakart Düz Kenarı`):** Anakartın sol dik düz kenarıdır *(HDMI ve USB-C metal ağızları bu çizgiden `~3,6 mm` sola dışarı taşarak `5 mm`'lik sol çerçeve duvarının içine girer)*. Kasa iç duvarına göre bu çizgi **`X = 1,1 mm`**'dedir.
> - **Dikey `0` Noktası (`Ana Siyah Plaka Alt Düz Çizgisi`):** Siyah yalıtımlı metal plakanın boydan boya uzanan düz alt kenarıdır *(alttaki ince metal tırnak ve orta dil çıkıntısı hariç düz siyah çizgi)*. Kasa alt iç duvarına göre bu çizgi **`Y = 13,1 mm`**'dedir (alttaki çıkıntılar o `13,1 mm`'lik alt boşluğa rahatça sığar).

---

## 1. Ana Kasa, Metal Plaka ve Pleksi Cam Ölçüleri

- [ ] **Metal Plaka Ana Boyu (Soldan Sağa):** Elindeki plaka `355,0 – 355,3 mm` (`35,5 cm`) → **Kasa İç Genişliği: `358,0 mm`** *(Sağ-sol toplam `~2,7 mm` rahat oturtma ve hizalama payı var)*.
- [ ] **Metal Plaka Toplam Dikey Yayılımı (En üst HDMI üstü yeşil kulaktan en alt orta dile kadar):** `~172,3 mm` (`17,2 cm`; ana plaka gövdesi `151–165 mm`) → **Kasa İç Yüksekliği: `176,0 mm`** *(Hiçbir metal tırnağı kesmeden/eğmeden `+3,7 mm` rahat payla içine girer)*.
- [ ] **Dış Çerçeve Boyutu (`Mat Siyah`):** **`368,0 mm × 186,0 mm`** *(Üstteki `+13,0 mm` toz korumalı baca şapkasıyla birlikte toplam yükseklik `199,0 mm`, çerçeve derinliği `32,0 mm`)*.
- [ ] **3mm Şeffaf Pleksi Cam Ölçüsü:** **`363,0 mm × 181,0 mm`** *(Çerçeve içindeki pleksi kanalı `364,0 × 182,0 × 3,3 mm` → her yönden `0,5 mm` rahat sürme toleransı bırakıldı)*.

---

## 2. Sol Duvar Girişleri (`HDMI` ve `USB-C` — Jak/SD İptal Edildi)

| Giriş Adı | Plaka Alt Düz Çizgisinden Yukarıya Merkez (`mm`) | Kasa Sol-Alt İç Köşeden `Y` Merkez (` Başlangıç .. Bitiş mm`) | İki Giriş Arası Merkez Farkı | Gerçek Konnektör Gövdesi | **3B Kasadaki Pencere Boyutu (`Genişlik × Yükseklik`)** | Kontrol |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **HDMI** | **`148,1 mm`** *(14,8 cm)* | **`Y = 161,2 mm`** (`151,5 .. 171,0 mm`) | Referans | `~15,0 × 6,0 mm` | İç delik: **`19,5 × 10,5 mm`**<br/>Dış fiş havuzu: **`23,5 × 13,5 mm`** | [ ] |
| **USB-C** | **`128,6 mm`** *(12,9 cm)* | **`Y = 141,7 mm`** (`134,9 .. 148,5 mm`) | HDMI merkezinden **`19,5 mm`** aşağıda | `~9,0 × 3,4 mm` | İç delik: **`13,6 × 8,5 mm`**<br/>Dış fiş havuzu: **`17,2 × 11,2 mm`** | [ ] |

- [ ] **Hızlı Cetvel Teyidi (Sol Kenar):** Cetveli sol kenarda HDMI'ın tam ortasına tuttuğunda, USB-C'nin tam ortası **`19,5 mm` (`~2,0 cm`)** aşağısında olmalı.
- [ ] **Sol Alt Duvar:** Jak + SD kart takılmayacağı için `Y = 0 .. 134 mm` arası sol duvar tamamen kapalı ve düz bırakıldı.

---

## 3. Üst Duvar — Toz Korumalı Eğimli Baca ve Bakır Radyatör Hizası

- [ ] **Bakır Radyatör (`BAKIRLEVHA`) Yatay Konumu:** Sol plaka düz kenarından sağa doğru ölçtüğünde siyah radyatör yaprakları **`13,7 cm` (`137 mm`)** civarında başlayıp **`23,0 cm` (`230 mm`)** civarında bitiyor (`~91–93 mm` net ızgara genişliği).
- [ ] **3B Kasadaki Baca İç Ağzı:** **`X = 136,0 mm .. 235,0 mm`** (Sol plaka kenarından **`134,9 mm .. 233,9 mm`**, tam **`99,0 mm` iç genişlik** — radyatör ağzını sağdan ve soldan `+4 mm` toleransla eksiksiz içine alır ve iki yanındaki iç hava duvarlarıyla sıcak havayı doğrudan bacaya yönlendirir).
- [ ] **Dış Baca Şapkası Boyutu:** **`111,0 mm` genişlik × `13,0 mm` yükseklik**. Üst tavanı `3,4 mm` masif kapalıdır (yukarıdan toz giremez); sıcak hava şapkanın altındaki **8 adet öne eğimli panjur yarışı (`21 × 3 mm`)** ve **2 adet yan tahliye ağzından (`13 × 5,5 mm`)** dışarı çıkar.

---

## 4. Sağ Duvar Girişleri (`DC Şarj`, `2× USB-A`) ve `Yan Güç Tuşu`

| Parça / Yuva | Plaka Alt Düz Çizgisinden Yukarıya Merkez (`mm`) | Kasa İç `Y` Merkez (`Başlangıç .. Bitiş mm`) | Yatay `X` Konumu | Gerçek Parça Boyutu | **3B Kasadaki Yuva / Delik Boyutu** | Kontrol |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **DC Şarj Soketi** | **`149,4 mm`** *(Üst USB-A'nın 18 mm üstündeki boşluk)* | **`Y = 162,5 mm`** (`156,7 .. 168,3 mm`) | Sağ üst iç köşe yatağı | `15,0 × 15,0 × 5,0 mm` soket | Dış fiş deliği: **`Ø 11,6 mm` yuvarlak**<br/>İç soket kızağı: **`15,6 × 15,6 × 5,8 mm`** | [ ] |
| **Üst USB-A (`USB 1`)** | **`131,4 mm`** *(13,1 cm)* | **`Y = 144,5 mm`** (`136,7 .. 152,3 mm`) | Sağ duvar (`X = 358 mm`) | `~14,0 × 7,0 mm` | İç delik: **`15,6 × 10,0 mm`**<br/>Ortak dış fiş havuzu: **`37,5 × 13,2 mm`** | [ ] |
| **Alt USB-A (`USB 2`)** | **`113,9 mm`** *(11,4 cm)* | **`Y = 127,0 mm`** (`119,2 .. 134,8 mm`) | Sağ duvar (`X = 358 mm`) | `~14,0 × 7,0 mm` | İç delik: **`15,6 × 10,0 mm`** *(Üst USB-A ile merkez farkı: **`17,5 mm`**)* | [ ] |
| **Yan Güç Mandalı & Switch** | **`118,0 mm`** *(İki USB-A'nın ortasının 4 mm altı)* | **`Y = 131,1 mm`** (`126,5 .. 135,7 mm`) | Switch merkezi: **`X = 337,0 mm`** | `4 × 4 mm` arka mikro-switch | Sağ duvar mandal yuvası: **`9,2 × 5,8 mm`** (`Z = 0..5,8 mm` alt kademede)<br/>Dikey pim deliği: **`Ø 7,8 mm`** | [ ] |

- [ ] **Kritik Cetvel Teyidi 1 (İki USB-A Arası):** Sağdaki USB kartının üstündeki iki metal USB-A girişinin ortasından ortasına cetvelle baktığında **`17,5 mm` (`1,75 cm`)** görmelisin.
- [ ] **Kritik Cetvel Teyidi 2 (Güç Switch Derinliği):** USB kartının arkasındaki kare gümüş güç butonunun merkezi, USB-A metal ağızlarının en dış ucundan içeriye doğru **`25,0 mm` (`2,5 cm`)** mesafededir *(Sağ dış çerçeve duvarından `26,0 mm` içerideki `X = 337,0 mm` dikey pim deliğinin tam üstüne oturur!)*.

---

## 5. Beyaz Petekli Taban — Fan Türbin Açıklığı ve Duvar Çivi Askıları

- [ ] **Fan Pervane Merkezi (`L68134-001`):**
  - Sol plaka düz kenarından sağa: **`201,9 mm` (`~20,2 cm`)** → Kasa `X = 203,0 mm`
  - Ana plaka alt düz çizgisinden yukarı: **`93,2 mm` (`~9,3 cm`)** → Kasa `Y = 106,3 mm`
  - Fan altı ekstra açık türbin dairesi çapı: **`Ø 56,0 mm`** *(Pervane çapı `~48,5 mm` olduğu için tam etrafını sarar)*.
- [ ] **Arka Çift Çivi Askı Yuvası (`Keyhole`):**
  - Sol askı merkezi: `X = 79,0 mm` | Sağ askı merkezi: `X = 279,0 mm` → **İki çivi arası merkezden merkeze TAM `200,0 mm` (`20,0 cm`)!**
  - Çivi başı giriş deliği: **`Ø 10,4 mm`**, kilitlenme kanalı genişliği: **`4,6 mm`** (`8,0 mm` duvar nefes takozlarının içinde).
- [ ] **6 Adet Gizli Arka M3 Birleştirme Kulesi:** Tamamı metal plakanın dışındaki boşluklardadır (`X,Y = [75, 170.5]`, `[265, 170.5]`, `[65, 5.5]`, `[128, 5.5]`, `[215, 5.5]`, `[350, 6.0]`); metal plakaya hiçbir noktada değmez.
