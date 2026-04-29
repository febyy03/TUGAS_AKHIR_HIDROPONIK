import numpy as np
import skfuzzy as fuzz
import requests
import time

# --- 1. KONFIGURASI FIREBASE ---
FIREBASE_URL = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app/"

# --- 2. DEFINISI SEMESTA PEMBICARAAN ---
# Input: pH (skala 0-14) dan TDS (skala 0-2000)
x_ph = np.arange(0, 14.1, 0.1)
x_tds = np.arange(0, 2001, 1)

# --- 3. MEMBERSHIP FUNCTION (Input) ---
# Contoh Membership pH (Asam, Normal, Basa)
ph_asam = fuzz.trimf(x_ph, [0, 0, 6])
ph_normal = fuzz.trimf(x_ph, [5.5, 6, 6.5])
ph_basa = fuzz.trimf(x_ph, [6, 14, 14])

# Contoh Membership TDS (Rendah, Ideal, Tinggi)
tds_rendah = fuzz.trimf(x_tds, [0, 0, 840])
tds_ideal = fuzz.trimf(x_tds, [800, 840, 900])
tds_tinggi = fuzz.trimf(x_tds, [840, 2000, 2000])

# --- 4. OUTPUT SUGENO (Konstanta/Singleton) ---
# Durasi dalam milidetik
def hitung_fuzzy_sugeno_9_rules(val_ph, val_tds):
    # --- FUZZIFIKASI ---
    # pH: Asam, Normal, Basa
    mu_ph = {
        'asam': fuzz.interp_membership(x_ph, ph_asam, val_ph),
        'normal': fuzz.interp_membership(x_ph, ph_normal, val_ph),
        'basa': fuzz.interp_membership(x_ph, ph_basa, val_ph)
    }
    
    # TDS: Rendah, Ideal, Tinggi
    mu_tds = {
        'rendah': fuzz.interp_membership(x_tds, tds_rendah, val_tds),
        'ideal': fuzz.interp_membership(x_tds, tds_ideal, val_tds),
        'tinggi': fuzz.interp_membership(x_tds, tds_tinggi, val_tds)
    }

    # --- DEFINISI OUTPUT (SUGENO) ---
    LAMA = 8000
    SEDANG = 5000
    PENDEK = 2000
    OFF = 0

    # --- 9 RULE BASE ---
    rules = []
    # R1: IF pH Asam AND TDS Rendah
    rules.append({'w': min(mu_ph['asam'], mu_tds['rendah']), 'out': LAMA})
    # R2: IF pH Asam AND TDS Ideal
    rules.append({'w': min(mu_ph['asam'], mu_tds['ideal']), 'out': SEDANG})
    # R3: IF pH Asam AND TDS Tinggi
    rules.append({'w': min(mu_ph['asam'], mu_tds['tinggi']), 'out': SEDANG})
    # R4: IF pH Normal AND TDS Rendah
    rules.append({'w': min(mu_ph['normal'], mu_tds['rendah']), 'out': LAMA})
    # R5: IF pH Normal AND TDS Ideal
    rules.append({'w': min(mu_ph['normal'], mu_tds['ideal']), 'out': OFF})
    # R6: IF pH Normal AND TDS Tinggi
    rules.append({'w': min(mu_ph['normal'], mu_tds['tinggi']), 'out': OFF})
    # R7: IF pH Basa AND TDS Rendah
    rules.append({'w': min(mu_ph['basa'], mu_tds['rendah']), 'out': LAMA})
    # R8: IF pH Basa AND TDS Ideal
    rules.append({'w': min(mu_ph['basa'], mu_tds['ideal']), 'out': SEDANG})
    # R9: IF pH Basa AND TDS Tinggi
    rules.append({'w': min(mu_ph['basa'], mu_tds['tinggi']), 'out': SEDANG})

    # --- DEFUZZIFIKASI (Weighted Average) ---
    weighted_sum = sum(r['w'] * r['out'] for r in rules)
    total_weight = sum(r['w'] for r in rules) + 1e-9
    durasi_final = int(weighted_sum / total_weight)

    # --- LOGIKA PENENTUAN POMPA (TARGETING) ---
    # Kita tentukan pompa mana yang harus menyala berdasarkan kondisi dominan
    status_pompa = "OFF"
    
    if durasi_final > 0:
        # Prioritas 1: Jika TDS Rendah, tambahkan nutrisi
        if val_tds < 800:
            status_pompa = "ON (Nutrisi)"
        # Prioritas 2: Jika pH Asam, nyalakan pH Up
        elif val_ph < 5.8:
            status_pompa = "ON (pH Up)"
        # Prioritas 3: Jika pH Basa, nyalakan pH Down
        elif val_ph > 6.2:
            status_pompa = "ON (pH Down)"
            
    return durasi_final, status_pompa

# --- 7. LOOP MONITORING ---
while True:
    try:
        # Ambil data dari Firebase
        # Menambahkan timeout 5 detik
        resp = requests.get(FIREBASE_URL + "monitoring.json", timeout=10)
        data = resp.json()

        if data:
            current_ph = data.get('ph', 7.0)
            current_tds = data.get('tds', 840)

            # Hitung Fuzzy
            durasi, status_pompa =(current_ph, current_tds)

            # Hitung Error untuk Dashboard
            err_ph = current_ph - 6.0
            err_tds = 840 - current_tds

            # Kirim balik ke node 'kontrol'
            payload = {
                "durasi": durasi,
                "status_pompa": status_pompa,
                "error_ph": round(err_ph, 2),
                "error_tds": int(err_tds)
            }
            requests.patch(FIREBASE_URL + "kontrol.json", json=payload)

            print(f"Update: pH={current_ph}, TDS={current_tds} -> {status_pompa} {durasi}ms")

    except Exception as e:
        print("Koneksi Error:", e)

    time.sleep(5) # Cek data setiap 5 detik