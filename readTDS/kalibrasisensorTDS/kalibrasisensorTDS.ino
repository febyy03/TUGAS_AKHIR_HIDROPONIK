void setup() {
  Serial.begin(115200);
}

void loop() {
  int adcTDS = analogRead(35);

  float voltage = adcTDS * (3.3 / 4095.0);

  Serial.print(" ");
  Serial.println(voltage, 3);

  delay(1000);
}