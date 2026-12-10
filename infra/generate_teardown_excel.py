#!/usr/bin/env python3
"""Generate JARVIS_Sokum_ve_Parca_Olcum_Tablosu.xlsx optimized for tape-measure + A4 photogrammetry."""

from __future__ import annotations

import argparse
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


NAVY_HEADER = PatternFill("solid", fgColor="1B365D")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E2EC")
BANNER_FILL = PatternFill("solid", fgColor="EBF4FF")
WARN_FILL = PatternFill("solid", fgColor="FDE8E8")
INFO_FILL = PatternFill("solid", fgColor="F4F6F8")
INPUT_YELLOW = PatternFill("solid", fgColor="FFF9C4")
OPTIONAL_GREEN = PatternFill("solid", fgColor="E8F5E9")
WHITE_FILL = PatternFill("solid", fgColor="FFFFFF")

FONT_TITLE = Font(name="Calibri", size=14, bold=True, color="1B365D")
FONT_BANNER = Font(name="Calibri", size=10, bold=False, color="102A43")
FONT_WARN = Font(name="Calibri", size=10, bold=True, color="9B1C1C")
FONT_HEADER = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
FONT_CODE = Font(name="Calibri", size=11, bold=True, color="1B365D")
FONT_BODY = Font(name="Calibri", size=10, bold=False, color="1F2933")
FONT_INPUT = Font(name="Calibri", size=11, bold=True, color="1F2933")

THIN_GRAY = Side(border_style="thin", color="CBD2D9")
MED_NAVY = Side(border_style="medium", color="1B365D")
CELL_BORDER = Border(left=THIN_GRAY, right=THIN_GRAY, top=THIN_GRAY, bottom=THIN_GRAY)
HEADER_BORDER = Border(left=THIN_GRAY, right=THIN_GRAY, top=MED_NAVY, bottom=MED_NAVY)

ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def set_col_widths(ws, widths: list[int]) -> None:
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width


def add_banner(ws, max_col: int, title: str, subtitle: str, warn_text: str) -> int:
    end_col = get_column_letter(max_col)
    ws.merge_cells(f"A1:{end_col}1")
    ws["A1"] = title
    ws["A1"].font = FONT_TITLE
    ws["A1"].fill = BANNER_FILL
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells(f"A2:{end_col}2")
    ws["A2"] = subtitle
    ws["A2"].font = FONT_BANNER
    ws["A2"].fill = BANNER_FILL
    ws["A2"].alignment = ALIGN_LEFT
    ws.row_dimensions[2].height = 36

    ws.merge_cells(f"A3:{end_col}3")
    ws["A3"] = warn_text
    ws["A3"].font = FONT_WARN
    ws["A3"].fill = WARN_FILL
    ws["A3"].alignment = ALIGN_LEFT
    ws.row_dimensions[3].height = 30

    ws.row_dimensions[4].height = 8
    return 5


def style_header_row(ws, row_idx: int, headers: list[str]) -> None:
    ws.row_dimensions[row_idx].height = 32
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=text)
        cell.font = FONT_HEADER
        cell.fill = NAVY_HEADER
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER


def build_sheet1_steps(wb: openpyxl.Workbook) -> None:
    ws = wb.active
    ws.title = "1_Sokum_Adimlari"
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "Adım No",
        "İşlem Başlığı",
        "Vida / Konnektör Tipi",
        "Sıfır-Hasar Söküm Tekniği ve Kritik Uyarılar",
        "İlgili Parça Kodu",
        "Sökülen Vida Adedi / Boyu (Sarı: Siz Doldurun)",
        "Durum (Açılır Menü)",
        "Notlarınız (Sarı: Siz Doldurun)",
    ]
    start_row = add_banner(
        ws,
        len(headers),
        "JARVIS — HP Laptop 15s-eq3004nt (Board 89FC) Adım Adım Güvenli Söküm Kontrol Listesi",
        "RENK KODU: Sarı hücreler sizin dolduracağınız alanlardır. Vidaları birbirine karıştırmamak için boş bir A4 kağıdına P-01..P-10 kutuları çizip her adımda çıkan vidaları kendi kutusuna bantlayın.",
        "KRİTİK GÜVENLİK: 1) Batarya ayrılıp 15 sn güç deşarjı yapılmadan eDP ekran kablosuna DOKUNMAYIN!  2) Çelik şerit metreyi ASLA çıplak anakartın üstüne değdirmeyin!",
    )
    style_header_row(ws, start_row, headers)
    ws.freeze_panes = f"A{start_row + 1}"

    steps = [
        (
            "S-00",
            "Yazılımsal Kapatma ve Statik Deşarj",
            "Güç / ESD",
            "MacBook terminalinden `ssh jarvis 'sudo poweroff'` çalıştırın. Işıklar tamamen söndükten sonra şarj adaptörünü ve takılı tüm USB/HDMI kablolarını çıkarın. Ellerinizi boyasız kalorifer peteğine/topraklı metale dokundurarak statik elektriği boşaltın.",
            "Genel",
            "Vida yok",
            "Bekliyor",
            "",
        ),
        (
            "S-01",
            "Alt Kapak Sökümü (Gizli Vidalar!)",
            "Yıldız Vida (PH0/PH1) + Plastik Tırnak",
            "Öndeki görünür vidaları sökün. Ardından ÜST ve ALT uzun kauçuk ayak şeritlerini plastik kartla bir uçtan nazikçe kaldırıp altındaki gizli vidaları sökün. Kenar birleşim yerinden plastik kart/pena yürüterek tırnakları açın. HİÇBİR kabloya dokunmadan `00_sokum_oncesi_genel` fotoğrafını çekin!",
            "Alt Kapak",
            "",
            "Bekliyor",
            "",
        ),
        (
            "S-02",
            "KRİTİK: Bataryayı Ayırma ve 15sn Deşarj",
            "Yıldız Vida + Yatay Geçmeli Soket",
            "İlk iş HW03XL bataryanın sabitleme vidalarını sökün. Anakart bağlantı soketini yukarı kanırtmadan DÜZ/YATAY geri çekerek ayırın ve bataryayı çıkarın. Ardından laptop kapağını hafif aralayıp GÜÇ TUŞUNA 15 SANİYE basılı tutarak 19V kondansatörleri boşaltın.",
            "P-07 (Batarya)",
            "",
            "Bekliyor",
            "",
        ),
        (
            "S-03",
            "Telli Fişler: Fan ve Hoparlör Sökümü",
            "4-Pin Telli Fiş + Fan Vidaları",
            "Soğutucu fanın (P-02) ve hoparlörün (P-08) küçük 4-pinli fişlerini kablolardan çekmeden, tırnakla plastik fiş başlığından yatay çekerek çıkarın. Sadece fanın vidalarını söküp fanı alın. DİKKAT: İşlemci üzerindeki BAKIR ISI BORUSUNU SÖKMEYİN (fabrika termal macunu bozulmasın).",
            "P-02, P-08",
            "",
            "Bekliyor",
            "",
        ),
        (
            "S-04",
            "ZIF Yassı Şerit Kabloları Ayırma",
            "ZIF Mandallı Yassı Şerit (FFC)",
            "Klavye, Touchpad, Yan USB kartı (P-05) ve Güç Tuşu kartı (P-03) şerit kablolarının ANAKART üzerindeki minik plastik kilit mandalını tırnakla 90° yukarı kaldırın; kilit açılınca şeridi sıfır kuvvetle çekin. (P-03 ve P-05'in kendi üzerindeki şerit uçlarını sökmeyin, takılı kalsın!)",
            "P-03, P-05, P-10",
            "Vida yok (Mandal)",
            "Bekliyor",
            "",
        ),
        (
            "S-05",
            "Wi-Fi Anten Çıtçıtları ve eDP Ekran Kablosu",
            "MHF4 Koaksiyel Çıtçıt + eDP Mandal",
            "M.2 Wi-Fi kartındaki `1 (Siyah)` ve `2 (Beyaz)` yuvarlak anten başlıklarını yanlara bükmeyin; tırnak/plastik uçla TAM DİK YUKARI (90°) tık diye attırın. Ekran (eDP) soketinin şeffaf bandını/tel mandalını kaldırıp düz çekin ve kabloları plastik kanallardan kurtarın.",
            "P-06, P-09",
            "Vida yok",
            "Bekliyor",
            "",
        ),
        (
            "S-06",
            "Menteşeler, Ekranı Ayırma ve DC Şarj Soketi",
            "M2.5 Menteşe Vidaları + Telli Fiş",
            "Sol ve sağ ekran menteşe vidalarını sökün; menteşeleri yukarı doğru kaldırarak üst kasayı ekran panelinden (P-09) ayırın. Sağ menteşenin altından boşa çıkan kablolu DC Şarj Giriş Soketini (P-04) kanalından kurtarın (anakart fişini çıkarabilir veya üzerinde bırakabilirsiniz).",
            "P-04, P-09",
            "",
            "Bekliyor",
            "",
        ),
        (
            "S-07",
            "Anakartı (Komple Blok) Gövdeden Alma",
            "İşaretli Anakart Vidaları",
            "Anakart üzerindeki ok işaretiyle gösterilen vidaları sökün. 2x RAM, 1TB Crucial P3 SSD, M.2 Wi-Fi kartı ve Bakır Soğutucu Boru ANAKART ÜZERİNDE TAKILI KALSIN! Anakartı kenarlarından tutarak kaldırıp kuru karton üzerindeki beyaz A4 kağıdına bırakın.",
            "P-01",
            "",
            "Bekliyor",
            "",
        ),
        (
            "S-08",
            "Alt Kartları ve Wi-Fi Antenlerini Kurtarma",
            "Küçük Yıldız Vida + Hafif Yapışkan",
            "Kasada kalan Güç Tuşu kartı (P-03) ve Yan USB kartının (P-05) vidalarını sökün; altında bant varsa kartı esnetmeden plastik kart sürerek ayırın. Wi-Fi antenlerini ekran çerçevesinden ılık saç kurutma makinesiyle nazikçe sökün VEYA ekranı kırmamak için dokunmayıp hazır MHF4 anten seçeneğini işaretleyin.",
            "P-03, P-05, P-06",
            "",
            "Bekliyor",
            "",
        ),
        (
            "S-09",
            "A4 + Metre ile Fotoğraflama ve Ölçüm",
            "Beyaz A4 + Şerit Metre (10cm Hizalı)",
            "Her parçayı beyaz A4 kağıdının ortasına (A4'ün 4 köşesi tam görünecek şekilde) koyun. Metreyi A4'ün DIŞ KENARINA düz yatırın (çelik metreyi anakarta değdirmeyin!). 45-50 cm yukarıdan 2x zoom ile tam dik fotoğraf çekin. Metreyle dikey yükseklikleri (Z) ve kablo boylarını 10 cm çizgisinden başlayarak ölçüp Sekme 2'ye girin.",
            "P-01 .. P-11",
            "Ölçüm adımı",
            "Bekliyor",
            "",
        ),
        (
            "S-10",
            "Karton Üstünde Çıplak Anakart Canlılık Testi",
            "DC Şarj + Güç Tuşu + Fan",
            "Kuru karton üzerinde anakarta (P-01) soğutucu fanı (P-02), güç tuşu şeridini (P-03) ve DC şarj kablosunu (P-04) takın (metal hiçbir şey değmesin!). Adaptörü takıp güç tuşuna basın; 45 sn sonra MacBook'tan `ssh jarvis` ile bağlandığını görüp `ssh jarvis 'sudo poweroff'` ile kapatın.",
            "P-01..P-04",
            "Test adımı",
            "Bekliyor",
            "",
        ),
    ]

    first_data = start_row + 1
    for idx, row_vals in enumerate(steps):
        r = first_data + idx
        ws.row_dimensions[r].height = 64
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r, column=c_idx, value=val)
            cell.border = CELL_BORDER
            if c_idx == 1:
                cell.font = FONT_CODE
                cell.fill = SUBHEADER_FILL
                cell.alignment = ALIGN_CENTER
            elif c_idx in (6, 7, 8):
                cell.font = FONT_INPUT
                cell.fill = INPUT_YELLOW
                cell.alignment = ALIGN_CENTER if c_idx == 7 else ALIGN_LEFT
            else:
                cell.font = FONT_BODY
                cell.fill = INFO_FILL if c_idx in (2, 3, 5) else WHITE_FILL
                cell.alignment = ALIGN_CENTER if c_idx == 5 else ALIGN_LEFT

    last_data = first_data + len(steps) - 1
    dv_status = DataValidation(type="list", formula1='"Bekliyor,Tamamlandı,Atlandı"', allow_blank=True)
    ws.add_data_validation(dv_status)
    dv_status.add(f"G{first_data}:G{last_data}")

    set_col_widths(ws, [11, 28, 24, 62, 16, 26, 18, 30])


def build_sheet2_parts(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("2_Parca_Olculeri")
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "Parça Kodu",
        "Parça Adı",
        "Anakarta Bağlantı Şekli",
        "3D Kasaya Girecek mi? (Sarı)",
        "Fiziksel Durum (Sarı)",
        "Yaklaşık En X - mm (Sarı)",
        "Yaklaşık Boy Y - mm (Sarı)",
        "Toplam Yükseklik Z - mm [KRİTİK] (Sarı)",
        "Alt Lehim / Soket Çıkıntısı - mm (Sarı)",
        "Net Kablo / Şerit Uzunluğu - mm [KRİTİK] (Sarı)",
        "Vida Deliği Sayısı (Sarı)",
        "A4+Metre Dik Foto Çekildi mi? (Sarı)",
        "Fotoğraf Klasörü",
        "Şerit Metre ile Güvenli Ölçüm Tarifi (10 cm Başlangıç Tekniği)",
        "Notlarınız (Sarı)",
    ]

    start_row = add_banner(
        ws,
        len(headers),
        "JARVIS — Parça Envanteri ve Şerit Metre + A4 Fotogrametri Ölçüm Tablosu",
        "10 CM METRE KURALI: Şerit metrenin 0 ucundaki metal kanca oynadığı için parçanın kenarını `10 cm (100 mm)` çizgisine hizalayın, bitiş değerinden 10 cm çıkarıp MİLİMETRE yazın (Örn: 10 cm'den 31.5 cm'e geldiyse = 21.5 cm = `215` yazın). A4 kağıdı üzerinde dik fotoğraf çektiğinizde En/Boy ve delik yerlerini fotoğraftan <0.5mm hassasiyetle ben kalibre edeceğim!",
        "EN KRİTİK ÖLÇÜLER: Tepeden fotoğrafta görünmeyen `Toplam Yükseklik Z (mm)`, `Alt Çıkıntı (mm)` ve `Kablo/Şerit Uzunluğu (mm)` sütunlarını mutlaka doldurun. Çelik metreyi anakarta değdirmeyin!",
    )
    style_header_row(ws, start_row, headers)
    ws.freeze_panes = f"C{start_row + 1}"

    parts = [
        (
            "P-01",
            "Anakart Komple Blok (CPU + Bakır Boru + 2xRAM + SSD + Wi-Fi Üzerinde)",
            "Ana Gövde (Merkez)",
            "EVET - Zorunlu",
            "Sağlam",
            "",
            "",
            "",
            "",
            "Yok (Ana Kart)",
            "",
            "Hayır",
            "photos/P01_anakart_ust_ve_alt/",
            "Metreyi A4'ün dışına koyup en sol noktadan en sağ noktaya (bakır boru taşması dahil!) X ve Y ölçün. Z yüksekliği için masadan anakart üzerindeki EN YÜKSEK parçanın (RAM klipsi / bakır boru / port) tepesine kadar yandan dik ölçün.",
            "",
        ),
        (
            "P-02",
            "Soğutucu Fan (L68134-001)",
            "4-Pin Telli Fiş",
            "EVET - Zorunlu",
            "Sağlam",
            "",
            "",
            "",
            "0",
            "",
            "",
            "Hayır",
            "photos/P02_sogutucu_fan/",
            "Vida kulakçıkları dahil dıştan dışa En (X), Boy (Y) ve fanın kalınlığını (Z) mm olarak yazın. 4-pinli kablonun fan gövdesinden fiş ucuna kadar net boyunu yazın.",
            "",
        ),
        (
            "P-03",
            "Bağımsız Güç Tuşu Alt Kartı + ZIF Şerit Kablo",
            "ZIF Yassı Şerit (FFC)",
            "EVET - Zorunlu",
            "Sağlam",
            "",
            "",
            "",
            "",
            "",
            "",
            "Hayır",
            "photos/P03_guc_tusu_karti/",
            "Küçük kartın En x Boy'unu, üzerindeki basma butonunun tepe yüksekliğini (Z) ve mavi uçlu yassı şerit kablonun karttan uca kadar net uzunluğunu (mm) yazın.",
            "",
        ),
        (
            "P-04",
            "DC Şarj Giriş Soketi (AC Smart Pin) + Kablosu",
            "Çok Telli Anakart Fişi",
            "EVET - Zorunlu",
            "Sağlam",
            "",
            "",
            "",
            "0",
            "",
            "",
            "Hayır",
            "photos/P04_dc_sarj_soketi/",
            "Siyah/plastik şarj soket başlığının En x Boy x Yüksekliğini (kasa arkasında açacağımız yuva için çok önemli!) ve kablonun net uzunluğunu (mm) yazın.",
            "",
        ),
        (
            "P-05",
            "Yan USB / G/Ç Alt Kartı (Daughterboard) + ZIF Şerit",
            "ZIF Yassı Şerit (FFC)",
            "EVET - Dahil Et",
            "Sağlam",
            "",
            "",
            "",
            "",
            "",
            "",
            "Hayır",
            "photos/P05_yan_usb_karti/",
            "Kartın En x Boy'unu, USB portunun kartla birlikte toplam yüksekliğini (Z) ve yassı şerit kablonun net uzunluğunu (mm) yazın.",
            "",
        ),
        (
            "P-06",
            "Wi-Fi / Bluetooth İkili Anten Kablo ve Folyoları",
            "2x MHF4 Koaksiyel Çıtçıt",
            "EVET - Zorunlu",
            "Sağlam",
            "",
            "",
            "2",
            "0",
            "",
            "0 (Yapışkanlı)",
            "Hayır",
            "photos/P06_wifi_antenleri/",
            "Ekrandan söktüyseniz uçtaki bakır plaka boyutunu (En x Boy) ve siyah/beyaz iki kablonun ayrı ayrı uzunluğunu notlara/kablo sütununa yazın. Ekranı açmadıysanız Durum'u `Yeni Alınacak` seçin.",
            "",
        ),
        (
            "P-07",
            "HW03XL Li-Polymer Batarya (~41Wh)",
            "Geçmeli Anakart Soketi",
            "KARARSIZIM - Öneri Ver",
            "Sağlam",
            "",
            "",
            "",
            "0",
            "0 (Doğrudan Soket)",
            "",
            "Hayır",
            "photos/P07_batarya_ve_diger/",
            "Kasaya koymayı düşünüyorsanız vida kulakçıkları dahil toplam En x Boy x Kalınlık (mm) yazın. Harici 19V Mini DC UPS kullanacaksanız `HAYIR - Dışarıda Kalsın` seçmeniz yeterlidir.",
            "",
        ),
        (
            "P-08",
            "Dahili Sağ / Sol Hoparlör Çifti",
            "4-Pin Telli Fiş",
            "HAYIR - Dışarıda Kalsın",
            "Sağlam",
            "",
            "",
            "",
            "0",
            "",
            "",
            "Hayır",
            "photos/P07_batarya_ve_diger/",
            "TV'den HDMI ile ses alacağımız için kasayı büyütmemek adına dışarıda bırakabilirsiniz. Sistem bip/uyarı sesi için içeride olsun derseniz `EVET - Dahil Et` seçip ölçülerini girin.",
            "",
        ),
        (
            "P-09",
            "15.6 inç LCD Ekran Komple Ünitesi (eDP + Kamera/Mikrofon)",
            "eDP 30-Pin (Söküldü)",
            "HAYIR - Dışarıda Kalsın",
            "Sağlam",
            "-",
            "-",
            "-",
            "-",
            "-",
            "-",
            "Hayır",
            "(Yedek Parça Olarak Saklayın)",
            "3D kasaya GİRMEYECEK. Ölçü almanıza gerek yok; toz almayan bir poşette sağlam yedek ekran olarak kaldırabilirsiniz.",
            "",
        ),
        (
            "P-10",
            "Üst Kasa (Palmrest + Klavye + Touchpad)",
            "2x ZIF Şerit (Söküldü)",
            "HAYIR - Dışarıda Kalsın",
            "Sağlam",
            "-",
            "-",
            "-",
            "-",
            "-",
            "-",
            "Hayır",
            "(Yedek Parça Olarak Saklayın)",
            "3D kasaya GİRMEYECEK. İpucu: Çöpe atmayın! Üzerindeki pirinç vida somunları ve port delikleri kasa tasarımımız bitene kadar fiziksel referans olarak elinizin altında dursun.",
            "",
        ),
        (
            "P-11",
            "Sökülen Orijinal Vidalar Seti (Anakart + Fan + Alt Kartlar)",
            "M2 / M2.5 Yıldız Vidalar",
            "EVET - Zorunlu",
            "Sağlam",
            "-",
            "-",
            "",
            "-",
            "-",
            "",
            "Hayır",
            "photos/P07_batarya_ve_diger/",
            "3D kasada anakartı kendi orijinal vidalarıyla sabitleyeceğiz. Anakarttan çıkan vidaların toplam sayısını `Vida Sayısı` sütununa, yaklaşık boyunu (örn. 4mm / 6mm) `Yükseklik Z` sütununa yazın.",
            "",
        ),
    ]

    input_cols = {4, 5, 6, 7, 8, 9, 10, 11, 12, 15}
    first_data = start_row + 1
    for idx, row_vals in enumerate(parts):
        r = first_data + idx
        ws.row_dimensions[r].height = 66
        is_excluded_default = row_vals[0] in ("P-09", "P-10")
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r, column=c_idx, value=val)
            cell.border = CELL_BORDER
            if c_idx == 1:
                cell.font = FONT_CODE
                cell.fill = SUBHEADER_FILL
                cell.alignment = ALIGN_CENTER
            elif c_idx in input_cols:
                cell.font = FONT_INPUT if not is_excluded_default else FONT_BODY
                cell.fill = INFO_FILL if (is_excluded_default and c_idx in (6, 7, 8, 9, 10, 11)) else INPUT_YELLOW
                cell.alignment = ALIGN_CENTER if c_idx in (4, 5, 6, 7, 8, 9, 10, 11, 12) else ALIGN_LEFT
            else:
                cell.font = FONT_BODY
                cell.fill = INFO_FILL if c_idx in (2, 3, 13) else WHITE_FILL
                cell.alignment = ALIGN_LEFT

    last_data = first_data + len(parts) - 1

    dv_include = DataValidation(
        type="list",
        formula1='"EVET - Zorunlu,EVET - Dahil Et,HAYIR - Dışarıda Kalsın,KARARSIZIM - Öneri Ver"',
        allow_blank=True,
    )
    dv_cond = DataValidation(
        type="list",
        formula1='"Sağlam,Kozmetik Yıpranmış,Kablo/Tırnak Hassas,Yeni Alınacak"',
        allow_blank=True,
    )
    dv_yesno = DataValidation(type="list", formula1='"Evet,Hayır"', allow_blank=True)

    ws.add_data_validation(dv_include)
    ws.add_data_validation(dv_cond)
    ws.add_data_validation(dv_yesno)

    dv_include.add(f"D{first_data}:D{last_data}")
    dv_cond.add(f"E{first_data}:E{last_data}")
    dv_yesno.add(f"L{first_data}:L{last_data}")

    set_col_widths(ws, [12, 34, 22, 24, 20, 16, 16, 20, 18, 20, 16, 18, 28, 54, 28])


def build_sheet3_ports(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("3_Port_ve_Yukseklik_Detay")
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "Port / Açıklık Kodu",
        "Dışarı Açılacak Port / Izgara",
        "Üzerinde Bulunduğu Kart",
        "Yaklaşık Port Genişliği - mm (Yeşil: Opsiyonel)",
        "Yaklaşık Port Yüksekliği - mm (Sarı: Önerilen)",
        "Kart Kenarından Dışarı Taşma - mm (Yeşil: Opsiyonel)",
        "Yandan Göz Hizası Foto Çekildi mi? (Sarı)",
        "Açıklama (Neden Gerekli?)",
        "Notlarınız (Sarı)",
    ]

    start_row = add_banner(
        ws,
        len(headers),
        "JARVIS — Dış Port Yuvaları ve Yan Cephe Yükseklik Kontrolü (Metre Dostu)",
        "KOLAYLIK: Elinizde kumpas olmadığı için portların yatay (sol-sağ) milimetrik koordinatlarını tek tek ölçmenize GEREK YOK; A4 kağıdı üzerindeki dik fotoğraf + yandan göz hizası fotoğrafından ben hesaplayacağım.",
        "YAPMANIZ GEREKEN: Anakart masada düz dururken portların baktığı kenardan göz hizasında (yandan) net bir fotoğraf çekin ve sadece kaba yükseklik/not varsa aşağıya girin.",
    )
    style_header_row(ws, start_row, headers)
    ws.freeze_panes = f"A{start_row + 1}"

    ports = [
        ("IO-01", "HDMI 1.4b Görüntü/Ses Çıkışı", "P-01 (Anakart Sağ Kenar)", "", "", "", "Hayır", "TV bağlantısı için kasa duvarında HDMI fiş başlığının rahat gireceği yuva açılacak.", ""),
        ("IO-02", "USB Type-C Portu (Veri)", "P-01 (Anakart Sağ Kenar)", "", "", "", "Hayır", "Harici mikrofon/kamera veya hızlı disk bağlantısı için kesim.", ""),
        ("IO-03", "Anakart Üstü USB Type-A Portu", "P-01 (Anakart Kenarı)", "", "", "", "Hayır", "Standart USB alıcı / klavye / kamera bağlantısı.", ""),
        ("IO-04", "3.5mm Kulaklık/Mikrofon Jakı & SD Yuvası", "P-01 veya P-05 (Hangisindeyse not düşün)", "", "", "", "Hayır", "Hangi kartın üzerinde olduğunu Notlar sütununa yazmanız çok yardımcı olur.", ""),
        ("IO-05", "Bakır Soğutucu Izgara (Hava Egzoz Çıkışı)", "P-01 + P-02 (Üst/Arka Kenar)", "", "", "", "Hayır", "Sıcak havanın kasa içine geri dönmeden doğrudan dışarı atılacağı petek ızgara ağzı.", ""),
        ("IO-06", "Yan Alt Kart USB Type-A Portu", "P-05 (Yan USB Alt Kartı)", "", "", "", "Hayır", "İkinci USB-A portunun kasa duvarındaki penceresi.", ""),
        ("IO-07", "DC Şarj Giriş Yuvası + Şarj LED'i", "P-04 (Kablolu DC Soket)", "", "", "", "Hayır", "Adaptör ucunun tam oturacağı ve arkadan içeri kaçmayacağı kilitli yuva.", ""),
        ("IO-08", "Dıştan Basılabilir Güç Tuşu", "P-03 (Güç Tuşu Alt Kartı)", "", "", "", "Hayır", "3D baskı esnek buton (living hinge / cap) mekanizması bu switch'in üstüne basacak.", ""),
    ]

    first_data = start_row + 1
    for idx, row_vals in enumerate(ports):
        r = first_data + idx
        ws.row_dimensions[r].height = 48
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r, column=c_idx, value=val)
            cell.border = CELL_BORDER
            if c_idx == 1:
                cell.font = FONT_CODE
                cell.fill = SUBHEADER_FILL
                cell.alignment = ALIGN_CENTER
            elif c_idx in (4, 6):
                cell.font = FONT_BODY
                cell.fill = OPTIONAL_GREEN
                cell.alignment = ALIGN_CENTER
            elif c_idx in (5, 7, 9):
                cell.font = FONT_INPUT
                cell.fill = INPUT_YELLOW
                cell.alignment = ALIGN_CENTER if c_idx in (5, 7) else ALIGN_LEFT
            else:
                cell.font = FONT_BODY
                cell.fill = INFO_FILL if c_idx in (2, 3) else WHITE_FILL
                cell.alignment = ALIGN_LEFT

    last_data = first_data + len(ports) - 1
    dv_yesno = DataValidation(type="list", formula1='"Evet,Hayır"', allow_blank=True)
    ws.add_data_validation(dv_yesno)
    dv_yesno.add(f"G{first_data}:G{last_data}")

    set_col_widths(ws, [16, 32, 28, 22, 22, 22, 20, 48, 30])


def build_sheet4_printer(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("4_Yazici_ve_Kasa_Bilgisi")
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "No",
        "Kasa & 3D Baskı Sorusu",
        "Tercihiniz / Cevabınız (Sarı: Siz Doldurun)",
        "Seçenekler ve Mühendislik Açıklaması",
    ]
    start_row = add_banner(
        ws,
        len(headers),
        "JARVIS — 3D Yazıcı Kapasitesi ve Yeni Kasa Tasarım Tercihleri",
        "Bu sayfa bir sonraki aşamada (siz fotoğrafları ve ölçüleri gönderdikten sonra) çizeceğimiz 3D kasanın tek seferde yazıcınıza ve odanıza tam uyması içindir.",
        "Özellikle `Maksimum Baskı Tablası (X x Y x Z mm)` ve `Filament Türü` bilgisi kasanın tek parça mı yoksa kilitli 2 parça mı tasarlanacağını belirler.",
    )
    style_header_row(ws, start_row, headers)
    ws.freeze_panes = f"A{start_row + 1}"

    questions = [
        ("K-01", "3D Yazıcı Marka ve Modeli", "", "Örn: Bambu Lab A1 / P1S / X1C, Creality Ender-3 V3 / K1 Max, Prusa MK4 vb. (Tolerans paylarını yazıcıya göre vereceğim)."),
        ("K-02", "Yazıcı Maksimum Baskı Hacmi (En x Boy x Yükseklik mm)", "", "Örn: `256 x 256 x 256` veya `220 x 220 x 250`. Anakart ~220mm'den uzunsa tablaya çapraz yerleştirme veya geçmeli gövde tasarlanır."),
        ("K-03", "Baskıda Kullanacağınız Filament", "PETG (Önerilen)", "Egzoz havası 60°C görebileceği için PETG, ASA veya ABS önerilir. (Sadece ilk ölçü deneme şablonunu PLA ile basabiliriz!)."),
        ("K-04", "Elimde Pirinç Isı Somunu (Heat-Set Insert) Var mı?", "Yok - Doğrudan plastik vida yuvası tasarla", "Havya ile gömülen M2/M2.5 pirinç somununuz varsa boyutunu yazın; yoksa orijinal vidaların doğrudan tutunacağı güçlendirilmiş plastik kuleler tasarlayacağım."),
        ("K-05", "Kasa Kapak Vidaları İçin Ekstra Vida Var mı?", "Sadece laptoptan çıkan vidaları kullanalım", "Laptopun alt kapağından çıkan ~6 adet M2.5 vidayı yeni 3D kasanın üst kapağını kapatmak için de değerlendirebiliriz!"),
        ("K-06", "TV Ünitesinde Kasanın Duruş Şekli", "Yatay Konsol Kutu (Mini-PC tipi)", "Seçenekler: 1) Yatay Masaüstü Kutu, 2) Dikey Kule Stand (Xbox Series S / Mac mini dikey stand tarzı), 3) TV Arkası VESA Askılı."),
        ("K-07", "HW03XL Batarya Kararı", "Bataryasız Küçük Kasa (Harici 19V Mini DC UPS)", "Bataryayı dışarıda bırakmak kasayı yarı yarıya küçültür ve 7/24 fişte Li-Po şişme riskini sıfırlar. İçeride isterseniz ayrı soğuk bölme açılır."),
        ("K-08", "Wi-Fi Anten Tercihi", "Ekrandan söktüğüm orijinal antenler", "Ekran çerçevesini açmak istemezseniz 150-200 TL'lik yapışkanlı `MHF4 2.4G/5G` dahili anten de kullanabiliriz."),
        ("K-09", "Ekstra Sessiz Kasa Fanı Yuvası", "Hayır - Kendi fanı yeterli", "İsterseniz üst kapağa ileride takılabilecek standart 80mm veya 120mm 5V USB sessiz fan delikleri bırakabilirim."),
        ("K-10", "Görsel Tasarım & Özel İstekleriniz", "", "Örn: Üst kapakta Iron Man Ark Reaktörü havalandırma ızgarası, durum ışığı penceresi, tüm kabloların arkadan çıkması vb."),
    ]

    first_data = start_row + 1
    for idx, row_vals in enumerate(questions):
        r = first_data + idx
        ws.row_dimensions[r].height = 48
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r, column=c_idx, value=val)
            cell.border = CELL_BORDER
            if c_idx == 1:
                cell.font = FONT_CODE
                cell.fill = SUBHEADER_FILL
                cell.alignment = ALIGN_CENTER
            elif c_idx == 3:
                cell.font = FONT_INPUT
                cell.fill = INPUT_YELLOW
                cell.alignment = ALIGN_LEFT
            else:
                cell.font = FONT_BODY
                cell.fill = INFO_FILL if c_idx == 2 else WHITE_FILL
                cell.alignment = ALIGN_LEFT

    set_col_widths(ws, [10, 42, 42, 68])


def generate_workbook(output_path: Path, force: bool = False) -> None:
    if output_path.exists() and not force:
        raise FileExistsError(
            f"{output_path} already exists. Pass --force to overwrite."
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    build_sheet1_steps(wb)
    build_sheet2_parts(wb)
    build_sheet3_ports(wb)
    build_sheet4_printer(wb)
    wb.save(output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "hardware_teardown" / "JARVIS_Sokum_ve_Parca_Olcum_Tablosu.xlsx",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing workbook")
    args = parser.parse_args()
    generate_workbook(args.output, force=args.force)
    print(f"Created workbook: {args.output}")


if __name__ == "__main__":
    main()
