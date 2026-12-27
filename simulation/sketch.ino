
#include <WiFi.h>
#include <PubSubClient.h>

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASSWORD = "";

const char* MQTT_SERVER = "broker.hivemq.com";
const int MQTT_PORT = 1883;

const char* CLIENT_ID = "SmartHome_ESP32_7f3a91c2";

const char* COMMAND_TOPIC =
  "smarthome/iliya/esp32/7f3a91c2/command";

const char* STATE_TOPIC =
  "smarthome/iliya/esp32/7f3a91c2/state";

const int LED_PIN = 18;

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

void publishState() {
  if (mqttClient.connected()) {
    if (digitalRead(LED_PIN) == HIGH) {
      mqttClient.publish(STATE_TOPIC, "ON");
    } else {
      mqttClient.publish(STATE_TOPIC, "OFF");
    }
  }
}

void callback(char* topic, byte* payload, unsigned int length) {
  String message = "";

  for (unsigned int i = 0; i < length; i++) {
    message += (char)payload[i];
  }

  message.trim();

  Serial.print("Command received: ");
  Serial.println(message);

  if (String(topic) == COMMAND_TOPIC) {
    if (message == "ON") {
      digitalWrite(LED_PIN, HIGH);
      publishState();
    }

    else if (message == "OFF") {
      digitalWrite(LED_PIN, LOW);
      publishState();
    }
  }
}

void connectWiFi() {
  Serial.print("Connecting to WiFi");

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD, 6);

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.println("WiFi connected!");
}

void reconnectMQTT() {
  while (!mqttClient.connected()) {
    Serial.print("Connecting to MQTT...");

    if (mqttClient.connect(CLIENT_ID)) {
      Serial.println("Connected!");

      mqttClient.subscribe(COMMAND_TOPIC);
      publishState();
    } else {
      Serial.print("Failed, state: ");
      Serial.println(mqttClient.state());

      delay(3000);
    }
  }
}

void setup() {
  Serial.begin(115200);

  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);

  connectWiFi();

  mqttClient.setServer(MQTT_SERVER, MQTT_PORT);
  mqttClient.setCallback(callback);
}

void loop() {
  if (!mqttClient.connected()) {
    reconnectMQTT();
  }

  mqttClient.loop();
}
