"""
pdf_report.py - membuat PDF "struk" hasil skrining (ReportLab).

Dipanggil dari app.py (endpoint /download-pdf). Hasil dihitung ulang di server
dari input form, jadi isi PDF selalu konsisten dengan model .pkl.
"""
import io
import secrets
from datetime import datetime, timedelta, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

WIB = timezone(timedelta(hours=7))

TEAL = colors.HexColor("#0d9488")
TEXT = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
BORDER = colors.HexColor("#cbd5e1")
LEVEL_COLOR = {
    "high": colors.HexColor("#dc2626"),
    "med": colors.HexColor("#d97706"),
    "low": colors.HexColor("#16a34a"),
}


def _clean(text):
    """Font bawaan PDF tidak punya beberapa simbol; ganti agar tidak rusak."""
    return (str(text)
            .replace("≥", ">=").replace("≤", "<=")
            .replace("•", "-").replace("–", "-"))


def build_receipt(result, rows, batas, model_info):
    """
    result : dict hasil prediksi (probability, percent, level, badge, description, factors)
    rows   : list of (label, nilai_tampilan) isian pengguna
    batas  : (batas_rendah, batas_tinggi) dalam 0-1
    model_info : teks singkat tentang model
    Mengembalikan bytes PDF.
    """
    buf = io.BytesIO()
    page_w, page_h = A4
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle("Hasil Skrining Awal Risiko Depresi Mahasiswa")
    c.setAuthor("Web Skrining Risiko Depresi Mahasiswa")

    now = datetime.now(WIB)
    receipt_no = f"SKR-{now:%Y%m%d}-{secrets.token_hex(3).upper()}"

    # ---- kertas struk di tengah halaman ----
    w = 120 * mm
    x0 = (page_w - w) / 2
    left, right = x0 + 9 * mm, x0 + w - 9 * mm
    inner_w = right - left
    top = page_h - 14 * mm
    # tinggi dihitung belakangan; gambar isi dulu ke daftar perintah dengan y turun
    y = top - 10 * mm

    def dashed(yy):
        c.setStrokeColor(BORDER)
        c.setLineWidth(0.8)
        c.setDash(2, 2)
        c.line(left, yy, right, yy)
        c.setDash()

    def centered(txt, yy, font="Helvetica", size=10, color=TEXT):
        c.setFont(font, size)
        c.setFillColor(color)
        c.drawCentredString(x0 + w / 2, yy, _clean(txt))

    def wrapped(txt, yy, font="Helvetica", size=9, color=TEXT, leading=12, align="left"):
        c.setFont(font, size)
        c.setFillColor(color)
        for line in simpleSplit(_clean(txt), font, size, inner_w):
            if align == "center":
                c.drawCentredString(x0 + w / 2, yy, line)
            else:
                c.drawString(left, yy, line)
            yy -= leading
        return yy

    def kv(label, value, yy, bold_value=True):
        c.setFont("Helvetica", 9)
        c.setFillColor(MUTED)
        c.drawString(left, yy, _clean(label))
        c.setFont("Helvetica-Bold" if bold_value else "Helvetica", 9)
        c.setFillColor(TEXT)
        c.drawRightString(right, yy, _clean(value))
        return yy - 13

    # Kita gambar kertas terakhir (di belakang) -> simpan posisi akhir lalu gambar ulang.
    # Cara paling sederhana: dua pass. Pass 1 menghitung tinggi, pass 2 menggambar.
    def draw_content(draw):
        nonlocal y
        yy = top - 10 * mm

        def put(fn, *a, **k):
            return fn(*a, **k) if draw else None

        put(centered, "SKRINING AWAL RISIKO DEPRESI", yy, "Helvetica-Bold", 12.5)
        yy -= 15
        put(centered, "MAHASISWA", yy, "Helvetica-Bold", 12.5)
        yy -= 14
        put(centered, "Struk Hasil Analisis", yy, "Helvetica", 9.5, MUTED)
        yy -= 16
        if draw:
            dashed(yy + 4)
        yy -= 10

        if draw:
            yy = kv("No. Struk", receipt_no, yy)
            yy = kv("Tanggal", f"{now:%d-%m-%Y}", yy)
            yy = kv("Waktu", f"{now:%H:%M:%S} WIB", yy)
        else:
            yy -= 13 * 3
        if draw:
            dashed(yy + 4)
        yy -= 14

        if draw:
            c.setFont("Helvetica-Bold", 9.5)
            c.setFillColor(TEAL)
            c.drawString(left, yy, "DATA YANG DIISI")
        yy -= 15
        for label, value in rows:
            if draw:
                kv(label, value, yy, bold_value=False)
            yy -= 13
        yy -= 1
        if draw:
            dashed(yy + 4)
        yy -= 16

        if draw:
            c.setFont("Helvetica-Bold", 9.5)
            c.setFillColor(TEAL)
            c.drawString(left, yy, "HASIL ANALISIS")
        yy -= 34
        col = LEVEL_COLOR[result["level"]]
        if draw:
            centered(f"{result['percent']}%", yy, "Helvetica-Bold", 34, col)
        yy -= 14
        if draw:
            centered("estimasi probabilitas risiko", yy, "Helvetica", 8.5, MUTED)
        yy -= 20

        # badge
        badge = _clean(result["badge"])
        if draw:
            c.setFont("Helvetica-Bold", 9.5)
            bw = c.stringWidth(badge, "Helvetica-Bold", 9.5) + 20
            c.setFillColor(col)
            c.roundRect(x0 + w / 2 - bw / 2, yy - 5, bw, 18, 9, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.drawCentredString(x0 + w / 2, yy, badge)
        yy -= 28

        # bar probabilitas dengan penanda batas
        bar_h = 9
        if draw:
            c.setFillColor(colors.HexColor("#e2e8f0"))
            c.roundRect(left, yy, inner_w, bar_h, 4.5, stroke=0, fill=1)
            c.setFillColor(col)
            fw = max(inner_w * result["probability"], bar_h)
            c.roundRect(left, yy, fw, bar_h, 4.5, stroke=0, fill=1)
            c.setStrokeColor(TEXT)
            c.setLineWidth(0.8)
            for b in batas:
                bx = left + inner_w * b
                c.line(bx, yy - 3, bx, yy + bar_h + 3)
            c.setFont("Helvetica", 7)
            c.setFillColor(MUTED)
            c.drawString(left, yy - 12, "0%")
            c.drawRightString(right, yy - 12, "100%")
            for b in batas:
                c.drawCentredString(left + inner_w * b, yy - 12, f"{round(b * 100)}%")
        yy -= 30

        if draw:
            wrapped(result["description"], yy, size=9, color=TEXT, leading=12, align="center")
        n = len(simpleSplit(_clean(result["description"]), "Helvetica", 9, inner_w))
        yy -= 12 * n + 8
        if draw:
            dashed(yy + 4)
        yy -= 16

        if draw:
            c.setFont("Helvetica-Bold", 9.5)
            c.setFillColor(TEAL)
            c.drawString(left, yy, "FAKTOR KONTRIBUTOR UTAMA")
        yy -= 15
        if result["factors"]:
            for f in result["factors"]:
                line = f"- {f['label']}: {f['value']}"
                if draw:
                    wrapped(line, yy, size=9, leading=12)
                yy -= 12 * len(simpleSplit(_clean(line), "Helvetica", 9, inner_w))
                if draw:
                    wrapped("menaikkan estimasi risiko dibanding kondisi umum", yy,
                            size=7.5, color=MUTED, leading=10)
                yy -= 13
        else:
            line = "Tidak ditemukan faktor pemicu risiko yang dominan dari input."
            if draw:
                wrapped(line, yy, size=9, leading=12)
            yy -= 12 * len(simpleSplit(line, "Helvetica", 9, inner_w))
        yy -= 3
        if draw:
            dashed(yy + 4)
        yy -= 16

        if draw:
            c.setFont("Helvetica-Bold", 9.5)
            c.setFillColor(TEAL)
            c.drawString(left, yy, "MODEL")
        yy -= 13
        if draw:
            wrapped(model_info, yy, size=8.5, color=MUTED, leading=11)
        yy -= 11 * len(simpleSplit(_clean(model_info), "Helvetica", 8.5, inner_w)) + 6
        if draw:
            dashed(yy + 4)
        yy -= 15

        notes = [
            ("Bukan diagnosis medis.",
             "Hasil ini hanya estimasi statistik awal dan tidak dapat dijadikan dasar medis yang valid."),
            ("Butuh bantuan?",
             "Jika Anda merasa tertekan atau kewalahan, hubungi psikolog profesional "
             "atau layanan konseling kampus Anda."),
        ]
        for head, body in notes:
            if draw:
                c.setFont("Helvetica-Bold", 8.5)
                c.setFillColor(TEXT)
                c.drawString(left, yy, head)
            yy -= 11
            if draw:
                wrapped(body, yy, size=8.5, color=MUTED, leading=11)
            yy -= 11 * len(simpleSplit(body, "Helvetica", 8.5, inner_w)) + 5
        yy -= 3
        if draw:
            dashed(yy + 4)
        yy -= 14
        if draw:
            centered("Terima kasih telah menjaga kesehatan mental Anda", yy, "Helvetica-Oblique", 8.5, MUTED)
        yy -= 10
        if draw:
            centered("Dokumen dibuat otomatis oleh sistem", yy, "Helvetica", 7.5, MUTED)
        yy -= 14
        return yy

    bottom = draw_content(False)
    paper_h = top - bottom

    # kertas struk (latar putih + garis tepi), lalu isi
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(0, 0, page_w, page_h, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.8)
    c.roundRect(x0, bottom, w, paper_h, 6, stroke=1, fill=1)
    c.setFillColor(TEAL)
    c.roundRect(x0, top - 3, w, 3, 1.5, stroke=0, fill=1)

    draw_content(True)
    c.showPage()
    c.save()
    return buf.getvalue()
