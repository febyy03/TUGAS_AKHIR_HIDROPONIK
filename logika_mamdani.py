"""
Fuzzy Mamdani - Kendali TDS (2 Pompa: Nutrisi & Air)
"""

import requests
import time
import numpy as np

# ========== KONFIG ==========
DB_URL       = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app"
PATH_SENSOR  = "/sensor"
PATH_OUTPUT  = "/output"
PATH_HISTORY = "/fuzzymamdani"

SETPOINT_TDS = 840.0
DEADBAND_TDS = 20

MIXING_TIME = 30
last_action_time = 0

# ========== DOMAIN OUTPUT ==========
z = np.linspace(0, 5, 100)  # domain durasi pompa (0–5 detik)

# ========== MEMBERSHIP FUNCTION OUTPUT ==========
def mu_mati(z):
    return np.maximum(0, np.minimum(1, (1 - z/1)))

def mu_sebentar(z):
    return np.maximum(0, np.minimum((z-0)/(2-0), (4-z)/(4-2)))

def mu_lama(z):
    return np.maximum(0, np.minimum(1, (z-2)/(5-2)))

# =========================================================
# 🔵 1. FUZZIFIKASI
# Mengubah nilai crisp (error TDS) menjadi nilai linguistik
# =========================================================
def fuzzifikasi_error(e):
    e = max(-200, min(200, e))

    rendah = max(0, min(1, e / 100)) if e > 0 else 0
    normal = max(0, 1 - abs(e) / 100)
    tinggi = max(0, min(1, -e / 100)) if e < 0 else 0

    return rendah, normal, tinggi

# =========================================================
# 🔵 3. DEFUZZIFIKASI
# Mengubah hasil fuzzy menjadi nilai crisp (detik)
# metode: centroid
# =========================================================
def defuzzifikasi(mu):
    if np.sum(mu) == 0:
        return 0
    return np.sum(z * mu) / np.sum(mu)

# =========================================================
# 🔵 PROSES UTAMA FUZZY MAMDANI
# =========================================================
def fuzzy_mamdani(tds):
    global last_action_time

    error = SETPOINT_TDS - tds

    # ===== DEADZONE =====
    if abs(error) <= DEADBAND_TDS:
        return 0, 0, "Deadband", error

    # ===== MIXING =====
    if time.time() - last_action_time < MIXING_TIME:
        return 0, 0, "Mixing", error

    # =====================================================
    # 🔵 1. FUZZIFIKASI
    # =====================================================
    rendah, normal, tinggi = fuzzifikasi_error(error)

    # =====================================================
    # 🔵 2. INFERENSI (RULE BASE + AGREGASI)
    # =====================================================
    # Rule:
    # IF error rendah → pompa nutrisi lama
    # IF error normal → tidak ada aksi
    # IF error tinggi → pompa air lama

    # Agregasi output fuzzy
    mu_nutrisi = np.maximum.reduce([
        rendah * mu_lama(z)
    ])

    mu_air = np.maximum.reduce([
        tinggi * mu_lama(z)
    ])

    # =====================================================
    # 🔵 3. DEFUZZIFIKASI
    # =====================================================
    durasi_nutrisi = defuzzifikasi(mu_nutrisi)
    durasi_air = defuzzifikasi(mu_air)

    # ===== UPDATE WAKTU =====
    if durasi_nutrisi > 0 or durasi_air > 0:
        last_action_time = time.time()

    return round(durasi_nutrisi,2), round(durasi_air,2), "Mamdani Aktif", error

# ========== FIREBASE ==========
def buat_url(path):
    return f"{DB_URL}{path}.json"

def baca_sensor():
    try:
        data = requests.get(buat_url(PATH_SENSOR), timeout=5).json()
        return float(data["pH"]), float(data["TDS"])
    except:
        return None, None

def kirim_output(nutrisi, air):
    try:
        payload = {
            "pompa_nutrisi_detik": nutrisi,
            "pompa_air_detik": air,
            "metode": "Fuzzy_Mamdani_2Pump"
        }
        requests.put(buat_url(PATH_OUTPUT), json=payload, timeout=5)
    except:
        pass

def simpan_log(ph, tds, nutrisi, air, error):
    try:
        data = {
            "ph": ph,
            "tds": tds,
            "nutrisi": nutrisi,
            "air": air,
            "error": error,
            "timestamp": int(time.time())
        }
        requests.post(buat_url(PATH_HISTORY), json=data, timeout=5)
    except:
        pass

# ========== LOOP ==========
while True:
    ph, tds = baca_sensor()

    if ph is None or tds is None:
        print("Sensor tidak terbaca...")
        time.sleep(5)
        continue

    nutrisi, air, status, error = fuzzy_mamdani(tds)

    kirim_output(nutrisi, air)
    simpan_log(ph, tds, nutrisi, air, error)

    print(f"[MAMDANI] TDS={tds:.1f} | Error={error:.1f} | Nutrisi={nutrisi}s | Air={air}s")

    time.sleep(10)