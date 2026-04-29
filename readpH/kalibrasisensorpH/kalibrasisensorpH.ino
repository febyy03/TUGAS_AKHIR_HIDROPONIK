// ================= PIN =================
#define PH_PIN 34

void setup() {
  Serial.begin(115200);
}

// ================= LOOP =================
void loop() {

  float total = 0;

  // ambil 20 sampel biar stabil
  for (int i = 0; i < 20; i++) {
    total += analogRead(PH_PIN);
    delay(10);
  }

  float adcPH = total / 20.0;

  // 🔥 RUMUS KALIBRASI TERBARU KAMU
  float phValue = (-0.0056 * adcPH) + 14.116;

  // ================= OUTPUT =================
  Serial.println("===== MONITORING pH =====");

  Serial.print("ADC pH : ");
  Serial.println(adcPH);

  Serial.print("pH     : ");
  Serial.println(phValue, 2);

  Serial.println("=========================");

  delay(2000);
}