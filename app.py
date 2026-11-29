"""
app.py - Backend Python (Flask) untuk web skrining risiko depresi mahasiswa.

Web membaca model Logistic Regression (tanpa atribut suicidal, split 70:30) langsung dari
file  model/model_logistic_regression.pkl  (hasil analisis). Tidak ada training di sini.

Jalankan:
    python app.py
Lalu buka http://127.0.0.1:5000
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, Response, jsonify, render_template, request

from pdf_report import build_receipt

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "model" / "model_logistic_regression.pkl"
DATA_DIR = BASE_DIR / "data"     # taruh file CSV dataset di sini (opsional) untuk grafik distribusi data

# Batas tingkat risiko (bisa diubah sesuai kebutuhan laporan)
BATAS_RENDAH = 0.40   # di bawah ini = risiko rendah
BATAS_TINGGI = 0.60   # di atas atau sama dengan ini = risiko tinggi

if not MODEL_PATH.exists():
    raise SystemExit(f"File model tidak ditemukan: {MODEL_PATH}")

model = joblib.load(MODEL_PATH)
pre = model.named_steps["preprocessor"]
classifier = model.named_steps["classifier"]

INPUT_COLUMNS = list(pre.feature_names_in_)        # nama kolom persis seperti saat model dilatih
NUM_COLUMNS = list(pre.transformers_[0][2])
CAT_COLUMNS = list(pre.transformers_[1][2])
FEATURE_NAMES = list(pre.get_feature_names_out())

# Pilihan kategori diambil langsung dari model, jadi pasti cocok dengan data latih
cat_pipeline = pre.named_transformers_["cat"]
CATEGORIES = {c: [str(v) for v in cats]
              for c, cats in zip(CAT_COLUMNS, cat_pipeline.named_steps["encoder"].categories_)}
MODES = dict(zip(CAT_COLUMNS, cat_pipeline.named_steps["imputer"].statistics_))


def _baseline_vector():
    """
    Mahasiswa 'umum' sebagai pembanding penjelasan faktor:
    angka = rata-rata data latih (bernilai 0 setelah scaling), kategori = pilihan paling sering.
    """
    typical = {f"cat__{col}_{mode}" for col, mode in MODES.items()}
    return np.array([1.0 if name in typical else 0.0 for name in FEATURE_NAMES])


BASELINE = _baseline_vector()

# Nama isian di form -> kolom pada model, beserta rentang valid (mengikuti rentang dataset)
NUMERIC_FIELDS = {
    "Age": ("Age", 18, 59),
    "CGPA": ("CGPA", 0, 10),                        # skala 0-10, sama dengan dataset
    "Academic_Pressure": ("Academic Pressure", 1, 5),
    "Study_Satisfaction": ("Study Satisfaction", 0, 5),
    "Study_Hours": ("Work/Study Hours", 0, 12),
    "Financial_Stress": ("Financial Stress", 1, 5),
}
CATEGORICAL_FIELDS = {
    "Gender": "Gender",
    "Sleep_Duration": "Sleep Duration",
    "Dietary_Habits": "Dietary Habits",
    "Degree": "Degree",
    "Family_History": "Family History of Mental Illness",
}

FEATURE_LABELS = {
    "Gender": "Jenis kelamin",
    "Age": "Usia",
    "Academic Pressure": "Tekanan akademik",
    "CGPA": "CGPA",
    "Study Satisfaction": "Kepuasan belajar",
    "Sleep Duration": "Durasi tidur",
    "Dietary Habits": "Pola makan",
    "Degree": "Jenjang / program studi",
    "Work/Study Hours": "Jam belajar per hari",
    "Financial Stress": "Tekanan finansial",
    "Family History of Mental Illness": "Riwayat keluarga gangguan mental",
}
VALUE_TEXT = {
    "Male": "Laki-laki", "Female": "Perempuan", "Yes": "Ya", "No": "Tidak",
    "Less than 5 hours": "Kurang dari 5 jam", "5-6 hours": "5-6 jam",
    "7-8 hours": "7-8 jam", "More than 8 hours": "Lebih dari 8 jam",
    "Healthy": "Sehat", "Moderate": "Sedang", "Unhealthy": "Tidak sehat",
    "Others": "Lainnya",
}


def parse_input(payload):
    """Validasi input form -> (baris data untuk model, teks tampilan per kolom). ValueError jika tidak valid."""
    row, shown = {}, {}
    for field, (col, low, high) in NUMERIC_FIELDS.items():
        raw = payload.get(field)
        label = FEATURE_LABELS[col]
        if raw in (None, ""):
            raise ValueError(f"'{label}' wajib diisi.")
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f"'{label}' harus berupa angka.")
        if not (low <= value <= high):
            raise ValueError(f"'{label}' harus di antara {low:g} dan {high:g}.")
        row[col] = value
        if col == "CGPA":
            shown[col] = f"{value:g}/10"
        elif col == "Age":
            shown[col] = f"{value:g} tahun"
        elif col == "Work/Study Hours":
            shown[col] = f"{value:g} jam"
        else:
            shown[col] = f"{value:g}/5"
    for field, col in CATEGORICAL_FIELDS.items():
        raw = payload.get(field)
        if raw not in CATEGORIES[col]:
            raise ValueError(f"Pilihan '{FEATURE_LABELS[col]}' tidak valid.")
        row[col] = raw
        shown[col] = VALUE_TEXT.get(raw, raw)
    return row, shown


def original_column(transformed_name):
    """'num__Age' -> 'Age', 'cat__Degree_BSc' -> 'Degree'."""
    name = transformed_name.split("__", 1)[1]
    for col in sorted(INPUT_COLUMNS, key=len, reverse=True):
        if name == col or name.startswith(col + "_"):
            return col
    return name


def explain(df_row, shown):
    """
    Kontribusi tiap atribut terhadap logit = koefisien x (nilai - nilai mahasiswa 'umum').
    Nilai positif = menaikkan estimasi risiko dibanding kondisi umum pada data latih.
    """
    xt = pre.transform(df_row)
    xt = xt.toarray() if hasattr(xt, "toarray") else np.asarray(xt)
    contrib = classifier.coef_[0] * (xt[0] - BASELINE)

    per_column = {}
    for name, value in zip(FEATURE_NAMES, contrib):
        col = original_column(name)
        per_column[col] = per_column.get(col, 0.0) + float(value)

    factors = [
        {"label": FEATURE_LABELS.get(col, col), "value": shown[col], "impact": round(impact, 3)}
        for col, impact in per_column.items()
        if impact > 0.05
    ]
    factors.sort(key=lambda f: f["impact"], reverse=True)
    return factors[:3]


def risk_category(prob):
    rendah, tinggi = round(BATAS_RENDAH * 100), round(BATAS_TINGGI * 100)
    if prob >= BATAS_TINGGI:
        return "high", "RISIKO TINGGI", (
            f"Probabilitas berada di ambang tinggi (≥ {tinggi}%). "
            "Sangat disarankan berdiskusi dengan konselor kampus.")
    if prob >= BATAS_RENDAH:
        return "med", "RISIKO SEDANG", (
            f"Probabilitas berada pada zona waspada ({rendah}% - {tinggi - 1}%). "
            "Perhatikan pola istirahat dan manajemen stres.")
    return "low", "RISIKO RENDAH", (
        f"Probabilitas rendah (< {rendah}%). "
        "Pertahankan keseimbangan akademik dan gaya hidup sehat Anda.")


# ---------------------------------------------------------------------------
# Visualisasi data (menu garis tiga di web)
# ---------------------------------------------------------------------------
# Urutan kategori agar grafik terbaca rapi
CATEGORY_ORDER = {
    "Sleep Duration": ["Less than 5 hours", "5-6 hours", "7-8 hours", "More than 8 hours", "Others"],
    "Dietary Habits": ["Unhealthy", "Moderate", "Healthy", "Others"],
    "Family History of Mental Illness": ["Yes", "No"],
    "Gender": ["Male", "Female"],
}
# Atribut yang ditampilkan pada grafik distribusi dataset
DATASET_CHART_COLUMNS = [
    "Academic Pressure", "Financial Stress", "Study Satisfaction",
    "Sleep Duration", "Dietary Habits", "Family History of Mental Illness", "Gender",
]
MIN_GROUP_SIZE = 20    # kelompok yang terlalu kecil tidak ditampilkan (persentasenya tidak stabil)


def model_charts():
    """Koefisien Logistic Regression dari file .pkl (selalu tersedia, tidak perlu dataset)."""
    coefs = dict(zip(FEATURE_NAMES, classifier.coef_[0]))

    numeric = [{"label": FEATURE_LABELS[c], "value": round(float(coefs[f"num__{c}"]), 3)}
               for c in NUM_COLUMNS]
    numeric.sort(key=lambda d: abs(d["value"]), reverse=True)

    groups = []
    for col, order in CATEGORY_ORDER.items():
        items = []
        for val in order:
            key = f"cat__{col}_{val}"
            if key in coefs:
                items.append({"label": VALUE_TEXT.get(val, val), "value": round(float(coefs[key]), 3)})
        groups.append({"title": FEATURE_LABELS[col], "items": items})

    return {"numeric": numeric, "categorical": groups, "intercept": round(float(classifier.intercept_[0]), 3)}


def dataset_charts():
    """
    Persentase depresi per kelompok, dihitung dari CSV di folder data/.
    Mengembalikan None jika dataset belum ditaruh / formatnya tidak cocok.
    """
    files = sorted(DATA_DIR.glob("*.csv")) if DATA_DIR.exists() else []
    if not files:
        return None
    try:
        df = pd.read_csv(files[0])
    except Exception:
        return None
    if "Depression" not in df.columns:
        return None

    # Dataset Kaggle kadang menyimpan teks dengan tanda kutip, mis. 'Less than 5 hours'
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]):
            df[col] = df[col].astype(str).str.strip().str.strip("'\"")
    df["Depression"] = pd.to_numeric(df["Depression"], errors="coerce")
    df = df.dropna(subset=["Depression"])
    if df.empty:
        return None

    total = int(len(df))
    positive = int((df["Depression"] == 1).sum())

    charts = []
    for col in DATASET_CHART_COLUMNS:
        if col not in df.columns:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            keys = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")
            order = sorted(k for k in keys.dropna().unique())
            labels = {k: str(int(k)) for k in order}
        else:
            keys = df[col]
            order = [v for v in CATEGORY_ORDER.get(col, []) if v in set(keys)] or sorted(set(keys))
            labels = {v: VALUE_TEXT.get(v, v) for v in order}
        items = []
        for k in order:
            mask = keys == k
            n = int(mask.sum())
            if n < MIN_GROUP_SIZE:
                continue
            items.append({"label": labels[k], "n": n,
                          "percent": round(float(df.loc[mask, "Depression"].mean()) * 100, 1)})
        if items:
            charts.append({"title": FEATURE_LABELS.get(col, col), "items": items})

    return {
        "file": files[0].name,
        "total": total,
        "depressed": positive,
        "healthy": total - positive,
        "percent_depressed": round(positive / total * 100, 1),
        "charts": charts,
    }


app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html", degrees=CATEGORIES["Degree"], value_text=VALUE_TEXT)


def compute_result(payload):
    """Validasi input -> hitung prediksi. Dipakai bersama oleh /predict dan /download-pdf."""
    row, shown = parse_input(payload)          # ValueError jika input tidak valid
    df_row = pd.DataFrame([row], columns=INPUT_COLUMNS)
    prob = float(model.predict_proba(df_row)[0, 1])
    logit = float(model.decision_function(df_row)[0])
    level, badge, description = risk_category(prob)
    result = dict(
        probability=prob,
        logit=logit,
        percent=round(prob * 100),
        level=level,
        badge=badge,
        description=description,
        factors=explain(df_row, shown),
    )
    return result, shown


@app.route("/predict", methods=["POST"])
def predict():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Format data tidak valid."), 400
    try:
        result, _ = compute_result(payload)
    except ValueError as err:
        return jsonify(error=str(err)), 400
    return jsonify(result)


@app.route("/download-pdf", methods=["POST"])
def download_pdf():
    """PDF 'struk' hasil skrining. Hasil dihitung ulang di server dari input form."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Format data tidak valid."), 400
    try:
        result, shown = compute_result(payload)
    except ValueError as err:
        return jsonify(error=str(err)), 400

    # Isian ditampilkan sesuai urutan form
    order = ["Age", "Gender", "CGPA", "Degree", "Academic Pressure", "Study Satisfaction",
             "Sleep Duration", "Dietary Habits", "Work/Study Hours", "Financial Stress",
             "Family History of Mental Illness"]
    rows = [(FEATURE_LABELS[col], shown[col]) for col in order if col in shown]
    pdf = build_receipt(
        result, rows, (BATAS_RENDAH, BATAS_TINGGI),
        "Logistic Regression (tanpa atribut suicidal), pembagian data latih:uji 70:30. "
        "Estimasi dihitung dari model hasil analisis.",
    )
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=hasil-skrining.pdf",
                             "Cache-Control": "no-store"})


@app.route("/api/visualisasi")
def visualisasi():
    return jsonify(
        model=model_charts(),
        dataset=dataset_charts(),
        batas={"rendah": BATAS_RENDAH, "tinggi": BATAS_TINGGI},
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
