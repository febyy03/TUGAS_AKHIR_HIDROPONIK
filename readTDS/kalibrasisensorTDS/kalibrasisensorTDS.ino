void setup() {
  Serial.begin(115200);
}
void loop() {
  int rawValue = analogRead(35);  // Ganti 34 dengan pin yang dipakai untuk TDS
  Serial.print("Nilai ADC: ");
  Serial.println(rawValue);
  delay(1000);
}