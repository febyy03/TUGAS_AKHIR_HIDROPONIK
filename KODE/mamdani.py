"""
Fuzzy Logic Mamdani - Sistem Kendali Hidroponik
Dengan Penyimpanan History di Firebase (node /history2)

Penelitian: Analisis Performa Fuzzy Mamdani vs Fuzzy Sugeno
           untuk Tanaman Hidroponik Berbasis IoT
Mahasiswa : Eka Febriati Ningsih
"""

import requests
import time

# ========== KONFIGURASI ==========
DB_URL       = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app"
PATH_SENSOR  = "/sensor"
PATH_OUTPUT  = "/output"
PATH_HISTORY = "/history2"          # Node terpisah dari Sugeno (/history1)

SETPOINT_PH  = 6.0
SETPOINT_TDS = 840.0

# ===== NILAI CRISP OUTPUT (detik) untuk defuzzifikasi centroid =====
# Fungsi keanggotaan output berbentuk segitiga:
#   MATI         : puncak di 0 detik
#   HIDUP_SEBENTAR: puncak di 2 detik
#   HIDUP_LAMA   : puncak di 4 detik
OUT_MATI          = 0.0
OUT_HIDUP_SEBENTAR = 2.0
OUT_HIDUP_LAMA    = 4.0

# ========== HELPER ==========
def buat_url(path):
    return f"{DB_URL}{path}.json"

# ========== FUZZIFIKASI INPUT ==========

def fuzzifikasi_error_ph(error_ph):
    """
    Fungsi keanggotaan error pH (rentang -2 hingga 2):
      Negatif : [-2, 0], puncak -1
      Netral  : [-1, 1], puncak  0
      Positif : [ 0, 2], puncak  1
    """
    # Negatif (trapesium kiri)
    if error_ph <= -1:
        negatif = 1.0
    elif -1 < error_ph < 0:
        negatif = -error_ph          # linear turun dari 1 ke 0
    else:
        negatif = 0.0

    # Netral (segitiga tengah)
    if error_ph <= -1 or error_ph >= 1:
        netral = 0.0
    elif -1 < error_ph <= 0:
        netral = error_ph + 1        # linear naik
    else:
        netral = 1 - error_ph        # linear turun

    # Positif (trapesium kanan)
    if error_ph >= 1:
        positif = 1.0
    elif 0 < error_ph < 1:
        positif = error_ph           # linear naik dari 0 ke 1
    else:
        positif = 0.0

    return {"negatif": negatif, "netral": netral, "positif": positif}


def fuzzifikasi_error_tds(error_tds):
    """
    Fungsi keanggotaan error TDS (rentang -200 hingga 200 ppm):
      Rendah  : [0, 200], puncak  100  → nutrisi kurang (perlu tambah)
      Normal  : [-100, 100], puncak 0
      Tinggi  : [-200, 0], puncak -100 → nutrisi lebih
    Catatan: error = setpoint - aktual, jadi positif = kurang nutrisi
    """
    e = max(-200.0, min(200.0, error_tds))

    # Rendah (nutrisi kurang) – trapesium kanan
    if e >= 100:
        rendah = 1.0
    elif 0 < e < 100:
        rendah = e / 100.0
    else:
        rendah = 0.0

    # Normal – segitiga tengah
    if e <= -100 or e >= 100:
        normal = 0.0
    elif -100 < e <= 0:
        normal = (e + 100) / 100.0
    else:
        normal = (100 - e) / 100.0

    # Tinggi (nutrisi berlebih) – trapesium kiri
    if e <= -100:
        tinggi = 1.0
    elif -100 < e < 0:
        tinggi = -e / 100.0
    else:
        tinggi = 0.0

    return {"rendah": rendah, "normal": normal, "tinggi": tinggi}


# ========== FUNGSI KEANGGOTAAN OUTPUT (untuk defuzzifikasi) ==========

def mu_output(z, tipe):
    """
    Fungsi keanggotaan output berbentuk segitiga:
      MATI          : puncak 0, lebar [-1, 1]   → dipotong di 0 (tidak negatif)
      HIDUP_SEBENTAR: puncak 2, lebar [1, 3]
      HIDUP_LAMA    : puncak 4, lebar [3, 5]    → dipotong di 4 (maks)
    """
    if tipe == "mati":
        if z <= 0:
            return 1.0
        elif 0 < z < 1:
            return 1 - z
        else:
            return 0.0
    elif tipe == "sebentar":
        if z <= 1 or z >= 3:
            return 0.0
        elif 1 < z <= 2:
            return z - 1
        else:
            return 3 - z
    elif tipe == "lama":
        if z < 3:
            return 0.0
        elif 3 <= z < 4:
            return z - 3
        else:
            return 1.0   # plateau di sisi kanan
    return 0.0


# ========== INFERENSI MAMDANI ==========

def inferensi_mamdani(mu_ph, mu_tds):
    """
    9 Rule IF-THEN (sesuai proposal):
    Output: [(firing_strength, label_phup, label_phdown, label_nutrisi), ...]
    Label: "mati", "sebentar", "lama"
    """
    rules = []

    # pH Negatif (pH terlalu rendah → butuh pH UP)
    rules.append((min(mu_ph["negatif"], mu_tds["rendah"]),  "mati",    "lama",    "lama"))
    rules.append((min(mu_ph["negatif"], mu_tds["normal"]),  "mati",    "lama",    "mati"))
    rules.append((min(mu_ph["negatif"], mu_tds["tinggi"]),  "mati",    "sebentar","mati"))

    # pH Netral
    rules.append((min(mu_ph["netral"],  mu_tds["rendah"]),  "mati",    "mati",    "lama"))
    rules.append((min(mu_ph["netral"],  mu_tds["normal"]),  "mati",    "mati",    "mati"))
    rules.append((min(mu_ph["netral"],  mu_tds["tinggi"]),  "mati",    "mati",    "mati"))

    # pH Positif (pH terlalu tinggi → butuh pH DOWN)
    rules.append((min(mu_ph["positif"], mu_tds["rendah"]),  "lama",    "mati",    "lama"))
    rules.append((min(mu_ph["positif"], mu_tds["normal"]),  "sebentar","mati",    "mati"))
    rules.append((min(mu_ph["positif"], mu_tds["tinggi"]),  "sebentar","mati",    "mati"))

    return rules


# ========== DEFUZZIFIKASI CENTROID ==========

def defuzzifikasi_centroid(rules, output_index, n_point=200):
    """
    Metode centroid (center of gravity).
    output_index: 1=ph_up, 2=ph_down, 3=nutrisi
    label_map   : index ke nama label fungsi keanggotaan output
    """
    label_map = {1: "ph_up", 2: "ph_down", 3: "nutrisi"}
    label_names = {
        "ph_up":    {0: "lama",    1: "mati",    2: "sebentar"},
        "ph_down":  {0: "lama",    1: "mati",    2: "sebentar"},
        "nutrisi":  {0: "lama",    1: "mati",    2: "sebentar"},
    }

    # label per rule untuk output yang diminta
    # rules: (firing, label_phup, label_phdown, label_nutrisi)
    output_labels_per_rule = [(r[0], r[output_index]) for r in rules]

    z_min, z_max = 0.0, 4.0
    step = (z_max - z_min) / n_point

    numerator   = 0.0
    denominator = 0.0

    for i in range(n_point + 1):
        z = z_min + i * step
        # Agregasi (maksimum dari semua rule yang aktif)
        mu_agg = 0.0
        for firing, label in output_labels_per_rule:
            if firing == 0:
                continue
            # Potong fungsi keanggotaan output di firing strength (min-of-max)
            mu_z = mu_output(z, label)
            mu_clipped = min(firing, mu_z)
            mu_agg = max(mu_agg, mu_clipped)

        numerator   += z * mu_agg
        denominator += mu_agg

    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 2)


# ========== FUNGSI UTAMA MAMDANI ==========

def fuzzy_mamdani(ph_aktual, tds_aktual):
    error_ph  = SETPOINT_PH  - ph_aktual
    error_tds = SETPOINT_TDS - tds_aktual

    mu_ph  = fuzzifikasi_error_ph(error_ph)
    mu_tds = fuzzifikasi_error_tds(error_tds)

    rules = inferensi_mamdani(mu_ph, mu_tds)

    durasi_ph_up   = defuzzifikasi_centroid(rules, output_index=1)
    durasi_ph_down = defuzzifikasi_centroid(rules, output_index=2)
    durasi_nutrisi = defuzzifikasi_centroid(rules, output_index=3)

    return {
        "ph_aktual":      ph_aktual,
        "tds_aktual":     tds_aktual,
        "error_ph":       round(error_ph,  3),
        "error_tds":      round(error_tds, 2),
        "mu_ph":          {k: round(v, 4) for k, v in mu_ph.items()},
        "mu_tds":         {k: round(v, 4) for k, v in mu_tds.items()},
        "durasi_ph_up":   durasi_ph_up,
        "durasi_ph_down": durasi_ph_down,
        "durasi_nutrisi": durasi_nutrisi,
        "status_ph_up":   "ON" if durasi_ph_up   > 0.05 else "OFF",
        "status_ph_down": "ON" if durasi_ph_down > 0.05 else "OFF",
        "status_nutrisi": "ON" if durasi_nutrisi > 0.05 else "OFF",
        "timestamp":      time.strftime("%Y-%m-%d %H:%M:%S"),
    }


# ========== FIREBASE I/O ==========

def baca_sensor_firebase():
    resp = requests.get(buat_url(PATH_SENSOR), timeout=10)
    if resp.status_code != 200:
        raise ValueError(f"Gagal baca sensor, HTTP {resp.status_code}")
    data = resp.json()
    if data is None:
        raise ValueError("Data sensor belum ada di Firebase")
    return float(data.get("pH", 0)), float(data.get("TDS", 0))


def kirim_output_firebase(output):
    """Kirim durasi pompa ke node /output untuk dibaca ESP32"""
    resp = requests.put(buat_url(PATH_OUTPUT), json=output, timeout=10)
    if resp.status_code == 200:
        print("[Output] Terkirim ke ESP32 ✓")
    else:
        print(f"[Output ERROR] HTTP {resp.status_code}")


def simpan_history(record):
    """Simpan history ke /history2 dengan auto ID (POST)"""
    resp = requests.post(buat_url(PATH_HISTORY), json=record, timeout=10)
    if resp.status_code == 200:
        print(f"[History] Tersimpan: {record['timestamp']} ✓")
    else:
        print(f"[History ERROR] HTTP {resp.status_code}")


# ========== LOOP UTAMA ==========

def jalankan_dengan_firebase(interval_detik=5):
    print("\n╔══════════════════════════════════════════╗")
    print("║   Sistem Fuzzy Mamdani - Hidroponik IoT  ║")
    print("╚══════════════════════════════════════════╝")
    print(f"Setpoint  → pH: {SETPOINT_PH}  |  TDS: {SETPOINT_TDS} ppm")
    print(f"History   → Firebase node: {PATH_HISTORY}")
    print(f"Interval  → {interval_detik} detik\n")

    while True:
        try:
            # 1. Baca sensor dari Firebase (dikirim oleh ESP32)
            ph, tds = baca_sensor_firebase()

            # 2. Hitung Fuzzy Mamdani
            hasil = fuzzy_mamdani(ph, tds)

            # 3. Kirim perintah durasi pompa ke ESP32
            output_esp = {
                "pompa_ph_up_detik":   hasil["durasi_ph_up"],
                "pompa_ph_down_detik": hasil["durasi_ph_down"],
                "pompa_nutrisi_detik": hasil["durasi_nutrisi"],
                "metode": "Mamdani",
            }
            kirim_output_firebase(output_esp)

            # 4. Simpan history lengkap ke Firebase
            history_record = {
                "timestamp":            hasil["timestamp"],
                "metode":               "Mamdani",
                "ph":                   hasil["ph_aktual"],
                "tds":                  hasil["tds_aktual"],
                "error_ph":             hasil["error_ph"],
                "error_tds":            hasil["error_tds"],
                "mu_ph_negatif":        hasil["mu_ph"]["negatif"],
                "mu_ph_netral":         hasil["mu_ph"]["netral"],
                "mu_ph_positif":        hasil["mu_ph"]["positif"],
                "mu_tds_rendah":        hasil["mu_tds"]["rendah"],
                "mu_tds_normal":        hasil["mu_tds"]["normal"],
                "mu_tds_tinggi":        hasil["mu_tds"]["tinggi"],
                "pompa_ph_up":          hasil["status_ph_up"],
                "pompa_ph_down":        hasil["status_ph_down"],
                "pompa_nutrisi":        hasil["status_nutrisi"],
                "durasi_ph_up_detik":   hasil["durasi_ph_up"],
                "durasi_ph_down_detik": hasil["durasi_ph_down"],
                "durasi_nutrisi_detik": hasil["durasi_nutrisi"],
            }
            simpan_history(history_record)

            # 5. Cetak ringkasan ke console
            print(
                f"[{hasil['timestamp']}] "
                f"pH={ph:.2f}(err={hasil['error_ph']:+.2f}) | "
                f"TDS={tds:.0f}(err={hasil['error_tds']:+.0f}) | "
                f"pH_UP={hasil['status_ph_up']}({hasil['durasi_ph_up']}s) | "
                f"pH_DOWN={hasil['status_ph_down']}({hasil['durasi_ph_down']}s) | "
                f"NUTRISI={hasil['status_nutrisi']}({hasil['durasi_nutrisi']}s)"
            )

        except Exception as e:
            print(f"[ERROR] {e}")

        time.sleep(interval_detik)


# ========== ENTRY POINT ==========
if __name__ == "__main__":
    jalankan_dengan_firebase(interval_detik=5)