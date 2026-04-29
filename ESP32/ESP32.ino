// =========================
// PIN SENSOR
// =========================
#define PH_PIN 34
#define TDS_PIN 35

// =========================
// SETUP
// =========================
void setup() {
  Serial.begin(115200);
}

// =========================
// FUNGSI BACA PH (SMOOTHING)
// =========================
float readPH() {
  float total = 0;
  for (int i = 0; i < 10; i++) {
    total += analogRead(PH_PIN);
    delay(10);
  }
  float adcPH = total / 10.0;

  // 🔥 KALIBRASI pH (HASIL KAMU)
  float phValue = (-0.0048 * adcPH) + 13.06;

  return phValue;
}

// =========================
// FUNGSI BACA TDS (SMOOTHING)
// =========================
float readTDS() {
  float total = 0;
  for (int i = 0; i < 10; i++) {
    total += analogRead(TDS_PIN);
    delay(10);
  }
  float adcTDS = total / 10.0;

  // KONVERSI KE VOLT
  float voltage = adcTDS * (3.3 / 4095.0);

  // 🔥 KALIBRASI TDS (HASIL KAMU)
  float tdsValue = 30 * voltage * voltage 
                 + 300.1 * voltage 
                 + 149.76;

  return tdsValue;
}

// =========================
// LOOP
// =========================
void loop() {

  float ph = readPH();
  float tds = readTDS();

  Serial.println("===== MONITORING =====");

  Serial.print("pH  : ");
  Serial.println(ph, 2);

  Serial.print("TDS : ");
  Serial.print(tds, 0);
  Serial.println(" ppm");

  Serial.println("======================");

  delay(2000);
}