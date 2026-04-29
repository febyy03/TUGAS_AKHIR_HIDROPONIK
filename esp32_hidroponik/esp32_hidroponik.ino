#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <ArduinoJson.h>

// KONFIGURASI

const char* WIFI_SSID     = "MILA WIFI-EXT";
const char* WIFI_PASSWORD = "123234345";
const char* DB_URL        = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app";

const char* PATH_SENSOR = "/sensor";
const char* PATH_OUTPUT = "/output";

// Pin Sensor
#define PIN_PH   34
#define PIN_TDS  35

// Pin Relay Pompa (ACTIVE LOW)
#define PIN_POMPA_PH_UP    19
#define PIN_POMPA_PH_DOWN  21
#define PIN_POMPA_NUTRISI  18

// Kalibrasi pH
#define PH_SLOPE      -0.0048
#define PH_INTERCEPT   13.06

// Kalibrasi TDS (linear)
#define SLOPE_TDS      0.5519
#define INTERCEPT_TDS -542.5

// Jumlah sampel rata-rata sensor
#define SAMPEL 10

// ─────────────────────────────────────────────
// PERBAIKAN 1: Interval berbeda
//   Kirim sensor : 5 detik  (sama seperti Python interval)
//   Baca output  : 7 detik  (beri jeda agar Python sempat tulis)
// ─────────────────────────────────────────────
#define INTERVAL_KIRIM_SENSOR  10000UL
#define INTERVAL_BACA_OUTPUT   5000UL

// ─────────────────────────────────────────────
// VARIABEL GLOBAL
// ─────────────────────────────────────────────
unsigned long waktuKirim      = 100000;
unsigned long waktuBacaOutput = 5000;

// Status pompa
bool pompaPhUp_aktif    = false;
bool pompaPhDown_aktif  = false;
bool pompaNutrisi_aktif = false;

unsigned long pompaPhUp_selesai    = 0;
unsigned long pompaPhDown_selesai  = 0;
unsigned long pompaNutrisi_selesai = 0;

// ─────────────────────────────────────────────
// PERBAIKAN 2: Flag untuk cegah pompa nyala ulang
// Menyimpan timestamp terakhir kali output dijalankan
// ─────────────────────────────────────────────
String lastOutputTimestamp = "";   // timestamp dari Python, disimpan di Firebase

// ─────────────────────────────────────────────
// BACA SENSOR
// ─────────────────────────────────────────────
float bacaSensorPH() {
  long total = 0;
  for (int i = 0; i < SAMPEL; i++) {
    total += analogRead(PIN_PH);
    delay(10);
  }
  float adc = total / (float)SAMPEL;
  float ph  = PH_SLOPE * adc + PH_INTERCEPT;
  return constrain(ph, 0.0, 14.0);
}

float bacaSensorTDS() {
  long total = 0;
  for (int i = 0; i < SAMPEL; i++) {
    total += analogRead(PIN_TDS);
    delay(10);
  }
  float adc = total / (float)SAMPEL;
  float tds = SLOPE_TDS * adc + INTERCEPT_TDS;
  if (tds < 0)    tds = 0;
  if (tds > 5000) tds = 5000;
  return tds;
}

// ─────────────────────────────────────────────
// HELPER URL
// ─────────────────────────────────────────────
String buatURL(const char* path) {
  return String(DB_URL) + String(path) + ".json";
}

// ─────────────────────────────────────────────
// KIRIM SENSOR KE FIREBASE
// ─────────────────────────────────────────────
void kirimSensorFirebase(float ph, float tds) {
  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.begin(client, buatURL(PATH_SENSOR));
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<128> doc;
  doc["pH"]        = round(ph  * 100.0) / 100.0;
  doc["TDS"]       = round(tds * 10.0)  / 10.0;
  doc["timestamp"] = millis();

  String payload;
  serializeJson(doc, payload);

  int code = http.PUT(payload);
  if (code == 200) {
    Serial.printf("[Firebase] Sensor terkirim -> pH:%.2f | TDS:%.1f ppm ✓\n", ph, tds);
  } else {
    Serial.printf("[Firebase ERROR] Gagal kirim sensor, HTTP: %d\n", code);
  }
  http.end();
}

// ─────────────────────────────────────────────
// BACA OUTPUT DARI FIREBASE & NYALAKAN POMPA
// ─────────────────────────────────────────────
void bacaOutputFirebase() {
  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.begin(client, buatURL(PATH_OUTPUT));

  int code = http.GET();
  if (code != 200) {
    Serial.printf("[Firebase ERROR] Gagal baca output, HTTP: %d\n", code);
    http.end();
    return;
  }

  String response = http.getString();
  http.end();

  if (response == "null") {
    Serial.println("[Firebase] /output belum ada data");
    return;
  }

  StaticJsonDocument<256> doc;
  DeserializationError err = deserializeJson(doc, response);
  if (err) {
    Serial.println("[JSON ERROR] " + String(err.c_str()));
    return;
  }

  // ── PERBAIKAN 2: Cek timestamp ──────────────────────────
  // Python selalu menulis field "timestamp" di /output
  // Jika timestamp sama dengan yang sudah dijalankan → SKIP
  // ─────────────────────────────────────────────────────────
  String ts = doc["timestamp"] | "";
  if (ts == lastOutputTimestamp && ts != "") {
    Serial.println("[Output] Data sama dengan sebelumnya, pompa tidak diulang.");
    return;
  }
  lastOutputTimestamp = ts;  // simpan timestamp baru

  float durasi_ph_up   = doc["pompa_ph_up_detik"]   | 0.0;
  float durasi_ph_down = doc["pompa_ph_down_detik"]  | 0.0;
  float durasi_nutrisi = doc["pompa_nutrisi_detik"]  | 0.0;

  Serial.printf("[Output BARU] ts=%s | pH_UP:%.1fs | pH_DOWN:%.1fs | Nutrisi:%.1fs\n",
                ts.c_str(), durasi_ph_up, durasi_ph_down, durasi_nutrisi);

  unsigned long sekarang = millis();

  // Nyalakan pompa hanya jika durasinya > 0
  if (durasi_ph_up > 0 && !pompaPhUp_aktif) {
    digitalWrite(PIN_POMPA_PH_UP, LOW);
    pompaPhUp_aktif   = true;
    pompaPhUp_selesai = sekarang + (unsigned long)(durasi_ph_up * 1000UL);
    Serial.printf("[Pompa pH UP]   ON selama %.1f detik\n", durasi_ph_up);
  }

  if (durasi_ph_down > 0 && !pompaPhDown_aktif) {
    digitalWrite(PIN_POMPA_PH_DOWN, LOW);
    pompaPhDown_aktif   = true;
    pompaPhDown_selesai = sekarang + (unsigned long)(durasi_ph_down * 1000UL);
    Serial.printf("[Pompa pH DOWN] ON selama %.1f detik\n", durasi_ph_down);
  }

  if (durasi_nutrisi > 0 && !pompaNutrisi_aktif) {
    digitalWrite(PIN_POMPA_NUTRISI, LOW);
    pompaNutrisi_aktif   = true;
    pompaNutrisi_selesai = sekarang + (unsigned long)(durasi_nutrisi * 1000UL);
    Serial.printf("[Pompa Nutrisi] ON selama %.1f detik\n", durasi_nutrisi);
  }
  
}

// ─────────────────────────────────────────────
// CEK WAKTU POMPA → MATIKAN JIKA SUDAH SELESAI
// ─────────────────────────────────────────────
void cekWaktuPompa() {
  unsigned long sekarang = millis();

  if (pompaPhUp_aktif && sekarang >= pompaPhUp_selesai) {
    digitalWrite(PIN_POMPA_PH_UP, HIGH);
    pompaPhUp_aktif = false;
    Serial.println("[Pompa pH UP]   OFF ✓");
  }
  if (pompaPhDown_aktif && sekarang >= pompaPhDown_selesai) {
    digitalWrite(PIN_POMPA_PH_DOWN, HIGH);
    pompaPhDown_aktif = false;
    Serial.println("[Pompa pH DOWN] OFF ✓");
  }
  if (pompaNutrisi_aktif && sekarang >= pompaNutrisi_selesai) {
    digitalWrite(PIN_POMPA_NUTRISI, HIGH);
    pompaNutrisi_aktif = false;
    Serial.println("[Pompa Nutrisi] OFF ✓");
  }
}

// ─────────────────────────────────────────────
// SETUP
// ─────────────────────────────────────────────
void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println("\n========================================");
  Serial.println("  Sistem Hidroponik - ESP32");
  Serial.println("  Eka Febriati Ningsih | UIM 2025/2026");
  Serial.println("========================================\n");

  // Semua pompa OFF dulu (ACTIVE LOW → HIGH = OFF)
  pinMode(PIN_POMPA_PH_UP,   OUTPUT); digitalWrite(PIN_POMPA_PH_UP,   HIGH);
  pinMode(PIN_POMPA_PH_DOWN, OUTPUT); digitalWrite(PIN_POMPA_PH_DOWN, HIGH);
  pinMode(PIN_POMPA_NUTRISI, OUTPUT); digitalWrite(PIN_POMPA_NUTRISI, HIGH);

  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

  Serial.printf("Menghubungkan ke WiFi: %s", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n[WiFi] Terhubung! IP: " + WiFi.localIP().toString());
  Serial.println("[Sistem] Siap berjalan!\n");
}

// ─────────────────────────────────────────────
// LOOP
// ─────────────────────────────────────────────
void loop() {
  unsigned long sekarang = millis();

  // Selalu cek timer pompa agar OFF tepat waktu
  cekWaktuPompa();

  // Kirim sensor ke Firebase setiap 5 detik
  if (sekarang - waktuKirim >= INTERVAL_KIRIM_SENSOR) {
    waktuKirim = sekarang;

    float ph  = bacaSensorPH();
    float tds = bacaSensorTDS();

    Serial.println("\n--- Pembacaan Sensor ---");
    Serial.printf("  pH  : %.2f\n", ph);
    Serial.printf("  TDS : %.1f ppm\n", tds);

    if (WiFi.status() == WL_CONNECTED) {
      kirimSensorFirebase(ph, tds);
    } else {
      Serial.println("[WiFi] Koneksi putus, reconnecting...");
      WiFi.reconnect();
    }
  }

  // Baca output dari Firebase setiap 7 detik
  // (lebih lambat agar Python sempat tulis hasil fuzzy)
  if (sekarang - waktuBacaOutput >= INTERVAL_BACA_OUTPUT) {
    waktuBacaOutput = sekarang;
    if (WiFi.status() == WL_CONNECTED) {
      bacaOutputFirebase();
    }
  }
}
