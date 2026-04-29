import requests
import time
import datetime

URL = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app"

SETPOINT_PH = 6.0
SETPOINT_TDS = 840

# ================= FUZZY MEMBERSHIP =================
def mu_ph_neg(e):
    if e <= -1: return 1
    if -1 < e < 0: return -e
    return 0

def mu_ph_net(e):
    if -1 < e < 0: return e + 1
    if 0 <= e < 1: return 1 - e
    return 0

def mu_ph_pos(e):
    if e >= 1: return 1
    if 0 < e < 1: return e
    return 0

def mu_tds_low(e):
    if e >= 100: return 1
    if 0 < e < 100: return e / 100
    return 0

def mu_tds_norm(e):
    if -100 < e < 0: return (e + 100) / 100
    if 0 <= e < 100: return (100 - e) / 100
    return 0

def mu_tds_high(e):
    if e <= -100: return 1
    if -100 < e < 0: return (-e) / 100
    return 0

# ================= SUGENO =================
def sugeno(e_ph, e_tds):
    Z_LAMA, Z_SEBENTAR, Z_MATI = 3, 2, 0

    ph = [mu_ph_neg(e_ph), mu_ph_net(e_ph), mu_ph_pos(e_ph)]
    tds = [mu_tds_low(e_tds), mu_tds_norm(e_tds), mu_tds_high(e_tds)]

    rules = [
        (ph[0]*tds[0], Z_LAMA),
        (ph[1]*tds[0], Z_LAMA),
        (ph[2]*tds[0], Z_SEBENTAR),

        (ph[0]*tds[1], Z_MATI),
        (ph[1]*tds[1], Z_MATI),
        (ph[2]*tds[1], Z_MATI),

        (ph[0]*tds[2], Z_MATI),
        (ph[1]*tds[2], Z_MATI),
        (ph[2]*tds[2], Z_MATI),
    ]

    W = sum(w for w,_ in rules)
    if W == 0:
        return 0

    return sum(w*z for w,z in rules) / W

# ================= LOOP =================
while True:
    try:
        data = requests.get(URL + "/sensor/latest.json").json()

        if data:
            ph = float(data["ph"])
            tds = float(data["tds"])

            # ===== VALIDASI DATA =====
            if ph < 0 or ph > 14:
                print("❌ ERROR: pH tidak valid:", ph)
                time.sleep(2)
                continue

            if tds < 0 or tds > 5000:
                print("❌ ERROR: TDS tidak valid:", tds)
                time.sleep(2)
                continue

            # ===== HITUNG ERROR (PASTIKAN BENAR) =====
            e_ph = SETPOINT_PH - ph
            e_tds = SETPOINT_TDS - tds

            # ===== VALIDASI ERROR =====
            if abs(e_ph) > 5:
                print("⚠ WARNING: error pH aneh:", e_ph)

            # ===== FUZZY =====
            durasi = sugeno(e_ph, e_tds)

            # ===== KEPUTUSAN AKTUATOR =====
            ph_up = 1 if e_ph > 0.2 else 0
            ph_down = 1 if e_ph < -0.2 else 0
            nutrisi = 1 if durasi > 0 else 0

            # ===== OUTPUT TERMINAL =====
            waktu = datetime.datetime.now().strftime("%H:%M:%S")

            print("\n====== DATA ======")
            print("Waktu      :", waktu)
            print("pH         :", round(ph,2))
            print("TDS        :", round(tds,2))
            print("Error pH   :", round(e_ph,2))
            print("Error TDS  :", round(e_tds,2))
            print("Durasi     :", round(durasi,2))

            print("\n=== STATUS ===")
            print("PH UP   :", "ON" if ph_up else "OFF")
            print("PH DOWN :", "ON" if ph_down else "OFF")
            print("NUTRISI :", "ON" if nutrisi else "OFF")

            # ===== KIRIM KE FIREBASE =====
            requests.put(URL + "/fuzzy/output.json", json={
                "ph_up": ph_up,
                "ph_down": ph_down,
                "nutrisi": nutrisi,
                "durasi": round(durasi,2)
            })

    except Exception as e:
        print("Error:", e)

    time.sleep(5)