/*
 Optional ESP32 demo sensor sender.
 Uses Wi-Fi to connect to a LOCAL RescueLink hub (no internet required).
 Change Wi-Fi name/password, hub address and sensor token.
 Demonstration input: potentiometer on GPIO 34. This is NOT a real gas/fire sensor.
*/
#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_NAME = "RESCUE_LOCAL_WIFI";
const char* WIFI_PASS = "localwifi123";
const char* HUB_URL = "http://192.168.4.1:8765/api/sensor";
const char* SENSOR_TOKEN = "sensor-demo-token";
const int ANALOG_PIN = 34;
const int ALERT_THRESHOLD = 2600;
unsigned long lastSend = 0;

void setup() {
  Serial.begin(115200);
  pinMode(ANALOG_PIN, INPUT);
  WiFi.begin(WIFI_NAME, WIFI_PASS);
  Serial.print("Connecting to local hub");
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(500); Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? "\nWi-Fi connected" : "\nWi-Fi unavailable");
}

void loop() {
  int reading = analogRead(ANALOG_PIN);
  String status = reading >= ALERT_THRESHOLD ? "WARN" : "INFO";
  Serial.printf("Analog demo reading: %d | %s\n", reading, status.c_str());

  if (WiFi.status() == WL_CONNECTED && millis() - lastSend > 10000) {
    HTTPClient http;
    http.begin(HUB_URL);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-Sensor-Token", SENSOR_TOKEN);
    String payload = "{\"sensor\":\"ESP32-DEMO\",\"kind\":\"analog-demo\","
                    "\"value\":\"" + String(reading) + "\",\"unit\":\"raw\","
                    "\"status\":\"" + status + "\"}";
    int code = http.POST(payload);
    Serial.printf("Hub HTTP response: %d\n", code);
    http.end();
    lastSend = millis();
  }
  delay(1000);
}
