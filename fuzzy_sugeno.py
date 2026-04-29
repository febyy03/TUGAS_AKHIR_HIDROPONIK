"""
Fuzzy Logic Sugeno - Sistem Kendali Hidroponik
Dengan Penyimpanan History di Firebase (node /history1)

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
PATH_HISTORY = "/history1"          # Node terpisah dari Mamdani (/history2)

SETPOINT_PH  = 6.0
SETPOINT_TDS = 840.0

# Nilai crisp output Sugeno (detik)
HIDUP_LAMA      = 5
HIDUP_SEBENTAR  = 3
MATI            = 0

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
        negatif = -error_ph
    else:
        negatif = 0.0

    # Netral (segitiga tengah)
    if error_ph <= -1 or error_ph >= 1:
        netral = 0.0
    elif -1 < error_ph <= 0:
        netral = error_ph + 1
    else:
        netral = 1 - error_ph

    # Positif (trapesium kanan)
    if error_ph >= 1:
        positif = 1.0
    elif 0 < error_ph < 1:
        positif = error_ph
    else:
        positif = 0.0

    return {"negatif": negatif, "netral": netral, "positif": positif}


def fuzzifikasi_error_tds(error_tds):
    """
    Fungsi keanggotaan error TDS (rentang -200 hingga 200 ppm):
      Rendah  : [0, 200], puncak  100  → nutrisi kurang
      Normal  : [-100, 100], puncak 0
      Tinggi  : [-200, 0], puncak -100 → nutrisi berlebih
    """
    e = max(-200.0, min(200.0, error_tds))

    # Rendah (nutrisi kurang)
    if e >= 100:
        rendah = 1.0
    elif 0 < e < 100:
        rendah = e / 100.0
    else:
        rendah = 0.0

    # Normal
    if e <= -100 or e >= 100:
        normal = 0.0
    elif -100 < e <= 0:
        normal = (e + 100) / 100.0
    else:
        normal = (100 - e) / 100.0

    # Tinggi (nutrisi berlebih)
    if e <= -100:
        tinggi = 1.0
    elif -100 < e < 0:
        tinggi = -e / 100.0
    else:
        tinggi = 0.0

    return {"rendah": rendah, "normal": normal, "tinggi": tinggi}


# ========== INFERENSI SUGENO ==========

def inferensi_sugeno(mu_ph, mu_tds):
    """
    9 Rule IF-THEN → output berupa nilai crisp langsung (detik).
    Setiap rule: (firing_strength, ph_up, ph_down, nutrisi)
    """
    rules = []

    # pH Negatif (pH terlalu rendah → butuh pH UP bukan pH DOWN)
    rules.append((min(mu_ph["negatif"], mu_tds["rendah"]),  MATI,           HIDUP_LAMA,    HIDUP_LAMA))
    rules.append((min(mu_ph["negatif"], mu_tds["normal"]),  MATI,           HIDUP_LAMA,    MATI))
    rules.append((min(mu_ph["negatif"], mu_tds["tinggi"]),  MATI,           HIDUP_SEBENTAR, MATI))

    # pH Netral
    rules.append((min(mu_ph["netral"],  mu_tds["rendah"]),  MATI,           MATI,           HIDUP_LAMA))
    rules.append((min(mu_ph["netral"],  mu_tds["normal"]),  MATI,           MATI,           MATI))
    rules.append((min(mu_ph["netral"],  mu_tds["tinggi"]),  MATI,           MATI,           MATI))

    # pH Positif (pH terlalu tinggi → butuh pH DOWN bukan pH UP)
    rules.append((min(mu_ph["positif"], mu_tds["rendah"]),  HIDUP_LAMA,    MATI,           HIDUP_LAMA))
    rules.append((min(mu_ph["positif"], mu_tds["normal"]),  HIDUP_SEBENTAR, MATI,           MATI))
    rules.append((min(mu_ph["positif"], mu_tds["tinggi"]),  HIDUP_SEBENTAR, MATI,           MATI))

    return rules


def weighted_average(rules):
    """Defuzzifikasi Sugeno dengan Weighted Average"""
    sum_w = sum(r[0] for r in rules)
    if sum_w == 0:
        return 0.0, 0.0, 0.0
    durasi_up  = round(sum(r[0] * r[1] for r in rules) / sum_w, 2)
    durasi_down = round(sum(r[0] * r[2] for r in rules) / sum_w, 2)
    durasi_nut  = round(sum(r[0] * r[3] for r in rules) / sum_w, 2)
    return durasi_up, durasi_down, durasi_nut


# ========== FUNGSI UTAMA SUGENO ==========

def fuzzy_sugeno(ph_aktual, tds_aktual):
    error_ph  = SETPOINT_PH  - ph_aktual
    error_tds = SETPOINT_TDS - tds_aktual

    mu_ph  = fuzzifikasi_error_ph(error_ph)
    mu_tds = fuzzifikasi_error_tds(error_tds)

    rules = inferensi_sugeno(mu_ph, mu_tds)
    durasi_ph_up, durasi_ph_down, durasi_nutrisi = weighted_average(rules)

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
    """Simpan history ke /history1 dengan auto ID (POST)"""
    resp = requests.post(buat_url(PATH_HISTORY), json=record, timeout=10)
    if resp.status_code == 200:
        print(f"[History] Tersimpan: {record['timestamp']} ✓")
    else:
        print(f"[History ERROR] HTTP {resp.status_code}")


# ========== LOOP UTAMA ==========

def jalankan_dengan_firebase(interval_detik=5):
    print("\n╔══════════════════════════════════════════╗")
    print("║   Sistem Fuzzy Sugeno  - Hidroponik IoT  ║")
    print("╚══════════════════════════════════════════╝")
    print(f"Setpoint  → pH: {SETPOINT_PH}  |  TDS: {SETPOINT_TDS} ppm")
    print(f"History   → Firebase node: {PATH_HISTORY}")
    print(f"Interval  → {interval_detik} detik\n")

    while True:
        try:
            # 1. Baca sensor dari Firebase (dikirim oleh ESP32)
            ph, tds = baca_sensor_firebase()

            # 2. Hitung Fuzzy Sugeno
            hasil = fuzzy_sugeno(ph, tds)

            # 3. Kirim perintah durasi pompa ke ESP32
            output_esp = {
                "pompa_ph_up_detik":   hasil["durasi_ph_up"],
                "pompa_ph_down_detik": hasil["durasi_ph_down"],
                "pompa_nutrisi_detik": hasil["durasi_nutrisi"],
                "metode": "Sugeno",
            }
            kirim_output_firebase(output_esp)

            # 4. Simpan history lengkap ke Firebase
            history_record = {
                "timestamp":            hasil["timestamp"],
                "metode":               "Sugeno",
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
    jalankan_dengan_firebase(interval_detik=10)
