"""
Fuzzy Sugeno - Kendali TDS (2 Pompa: Nutrisi & Air) - FINAL VERSION
"""

import requests
import time

# ========== KONFIG ==========
DB_URL       = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app"
PATH_SENSOR  = "/sensor"
PATH_OUTPUT  = "/output"
PATH_HISTORY = "/fuzzysugeno"

SETPOINT_TDS = 840.0
DEADBAND_TDS = 50

HIDUP_LAMA     = 3
HIDUP_SEBENTAR = 2

MIXING_TIME = 30  # waktu tunggu setelah pompa aktif (detik)
last_action_time = 0

# ========== UTIL ==========
def buat_url(path):
    return f"{DB_URL}{path}.json"

# ========== FUZZIFIKASI ==========
def fuzzifikasi_error_tds(e):
    e = max(-200, min(200, e))

    rendah = max(0, min(1, e / 100)) if e > 0 else 0
    normal = max(0, 1 - abs(e) / 100)
    tinggi = max(0, min(1, -e / 100)) if e < 0 else 0

    return {"rendah": rendah, "normal": normal, "tinggi": tinggi}

# ========== FUZZY CONTROL ==========
def fuzzy_tds(tds):
    global last_action_time

    error = SETPOINT_TDS - tds

    # ===== DEADZONE =====
    if abs(error) <= DEADBAND_TDS:
        return 0, 0, "Deadband", error

    # ===== MIXING TIME (PENTING) =====
    if time.time() - last_action_time < MIXING_TIME:
        return 0, 0, "Mixing", error

    mu = fuzzifikasi_error_tds(error)

    # ===== RULE SUGENO =====
    nutrisi = mu["rendah"] * HIDUP_LAMA + mu["normal"] * HIDUP_SEBENTAR
    air     = mu["tinggi"] * HIDUP_LAMA

    # ===== PROTEKSI (TIDAK BOLEH DUA AKTIF) =====
    if nutrisi > 0 and air > 0:
        if error > 0:
            air = 0
        else:
            nutrisi = 0

    # ===== UPDATE WAKTU AKSI =====
    if nutrisi > 0 or air > 0:
        last_action_time = time.time()

    return round(nutrisi, 2), round(air, 2), "Kontrol Aktif", error

# ========== FIREBASE ==========
def baca_sensor():
    try:
        res = requests.get(buat_url(PATH_SENSOR), timeout=5)
        data = res.json()
        return float(data["pH"]), float(data["TDS"])
    except:
        return None, None

def kirim_output(nutrisi, air):
    try:
        payload = {
            "pompa_nutrisi_detik": nutrisi,
            "pompa_air_detik": air,
            "metode": "Fuzzy_Sugeno_2Pump"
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

    nutrisi, air, status, error = fuzzy_tds(tds)

    kirim_output(nutrisi, air)
    simpan_log(ph, tds, nutrisi, air, error)

    print(f"TDS={tds:.1f} | Error={error:.1f} | Nutrisi={nutrisi}s | Air={air}s | {status}")

    time.sleep(10)