#include <WiFi.h>
#include <Firebase_ESP_Client.h>
#include "addons/TokenHelper.h"
#include "addons/RTDBHelper.h"

#define pinPH 34

#define WIFI_SSID "ESP32_TEST"
#define WIFI_PASSWORD "eka12345"

#define API_KEY "AIzaSyCig0aVP80VCyvLWr013ZTUHWobsiqUQnc"
#define DATABASE_URL "https://project-tugas-akhir-1bce0-default-rtdb.asia-southeast1.firebasedatabase.app/"

FirebaseData fbdo;
FirebaseAuth auth;
FirebaseConfig config;

void setup(){
  Serial.begin(115200);

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED){
    delay(1000);
    Serial.println("Connecting...");
  }
  Serial.println("WiFi connected");
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");

  Serial.print("Menunggu waktu...");
  time_t now = time(nullptr);
  while (now < 8 * 3600 * 2) {
  delay(1000);
  Serial.print(".");
  now = time(nullptr);
  }
  Serial.println("\nWaktu sudah sinkron!");

  config.api_key = API_KEY;
  config.database_url = DATABASE_URL;

  // 🔥 PINDAHKAN KE SINI
  config.signer.test_mode = true;

  Firebase.begin(&config, &auth);
  Firebase.reconnectWiFi(true);
}

void loop(){
  int adcValue = analogRead(pinPH);
  float voltage = adcValue * (3.3 / 4095.0);
  float pH = -2.5 * voltage + 11.333;

  if(Firebase.RTDB.pushFloat(&fbdo, "/data/pH", pH)){
    Serial.println("Data terkirim");
  } else {
    Serial.println("Gagal:");
    Serial.println(fbdo.errorReason());
  }

  delay(5000);
}