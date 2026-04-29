#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// WIFI
const char* ssid = "MILA WIFI-EXT";
const char* password = "123234345";

// FIREBASE
String firebaseHost = "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app";

// PIN
#define PIN_PH 34
#define PIN_TDS 35
#define PH_UP 19
#define PH_DOWN 21
#define NUTRISI 18

// STATE
bool pompaAktif = false;

// ================= SENSOR =================
float bacaPH() {
  int adc = analogRead(PIN_PH);
  return -0.0048 * adc + 13.06;
}

float bacaTDS() {
  int adc = analogRead(PIN_TDS);
  float v = adc * (3.3 / 4095.0);
  return (30 * v * v) + (300.1 * v) + 149.76;
}

// ================= FIREBASE =================
void kirimFirebase(float ph, float tds) {
  HTTPClient http;

  String json = "{\"ph\":" + String(ph,2) +
                ",\"tds\":" + String(tds,2) + "}";

  http.begin(firebaseHost + "/sensor/latest.json");
  http.PUT(json);
  http.end();
}

// ================= FUZZY =================
void bacaFuzzy() {
  if (pompaAktif) return;

  HTTPClient http;
  http.begin(firebaseHost + "/fuzzy/output.json");

  int code = http.GET();

  if (code == 200) {
    String payload = http.getString();

    StaticJsonDocument<256> doc;
    deserializeJson(doc, payload);

    int ph_up   = doc["ph_up"];
    int ph_down = doc["ph_down"];
    int nutrisi = doc["nutrisi"];
    int durasi  = doc["durasi"];

    Serial.println("=== FIREBASE ===");
    Serial.println(payload);

    // PH CONTROL
    digitalWrite(PH_UP, ph_up ? LOW : HIGH);
    digitalWrite(PH_DOWN, ph_down ? LOW : HIGH);

    // NUTRISI CONTROL
    if (nutrisi == 1 && durasi > 0) {
      pompaAktif = true;

      Serial.println("NUTRISI ON");

      digitalWrite(NUTRISI, LOW);
      delay(durasi * 1000);
      digitalWrite(NUTRISI, HIGH);

      Serial.println("NUTRISI OFF");

      pompaAktif = false;
    }
  }

  http.end();
}

// ================= SETUP =================
void setup() {
  Serial.begin(115200);

  pinMode(PH_UP, OUTPUT);
  pinMode(PH_DOWN, OUTPUT);
  pinMode(NUTRISI, OUTPUT);

  digitalWrite(PH_UP, HIGH);
  digitalWrite(PH_DOWN, HIGH);
  digitalWrite(NUTRISI, HIGH);

  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\nCONNECTED");
}

// ================= LOOP =================
void loop() {
  float ph = bacaPH();
  float tds = bacaTDS();

  Serial.println("PH: " + String(ph));
  Serial.println("TDS: " + String(tds));

  kirimFirebase(ph, tds);
  bacaFuzzy();

  delay(5000);
}