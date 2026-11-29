# Skrining Awal Risiko Depresi Mahasiswa (Flask + Logistic Regression)

Web membaca model hasil analisis langsung dari `model/model_logistic_regression.pkl`
(Logistic Regression, tanpa atribut suicidal, split 70:30). Tidak ada proses training di web.

## Struktur
```
depresi_app/
├── app.py                 # backend Flask: load .pkl, endpoint /predict & /download-pdf
├── pdf_report.py          # pembuat PDF struk hasil skrining (ReportLab)
├── requirements.txt
├── model/model_logistic_regression.pkl   # <- hasil analisis (ganti file ini jika model diperbarui)
├── templates/index.html
├── static/                # style.css + script.js
└── data/                  # (opsional) taruh CSV dataset di sini untuk grafik distribusi data
```

## Menjalankan
```bash
python -m pip install -r requirements.txt
python app.py             # lalu buka http://127.0.0.1:5000
```

## Menu Visualisasi Data (garis tiga)
Klik ikon garis tiga di pojok kiri atas -> **Visualisasi Data**. Isinya:
- Pengaruh atribut numerik & kategori terhadap risiko (koefisien Logistic Regression dari file .pkl)
- Kurva sigmoid beserta posisi hasil input terakhir
- Distribusi data (persentase depresi per kelompok) -> muncul otomatis jika ada file CSV di folder `data/`
  (butuh kolom target `Depression` bernilai 0/1; nama kolom lain sama seperti Student Depression Dataset)

## Alur hasil skrining
- Saat web dibuka, gauge menunjukkan **0%** dan status *Belum dianalisis*; tidak ada angka otomatis.
- Hasil baru muncul setelah tombol **Analisis Risiko Sekarang** ditekan. Jika input diubah lagi, hasil kembali ke 0%.
- Setelah ada hasil, tombol **Unduh Hasil (PDF)** muncul. PDF berbentuk struk (isian, persentase, tingkat risiko,
  faktor utama, catatan bukan diagnosis) dan dihitung ulang di server dari model .pkl.
