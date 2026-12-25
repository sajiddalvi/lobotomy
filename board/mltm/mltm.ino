#include <WiFi.h>
#include <WiFiManager.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <time.h>
#include "ca_cert.h"
#include "secrets.h"

// EMQX Cloud Serverless broker details
const char* mqtt_broker = "n011476f.aka.us-east-1.emqxsl.com";
const int   mqtt_port   = 8883;

// Topics (matches your ACL rules)
const char* cmd_topic   = "mltm/cmd";
String status_topic;  // Built from MAC address: mltm/status/<MAC>

WiFiClientSecure espClient;
PubSubClient client(espClient);

void callback(char* topic, byte* payload, unsigned int length) {
  Serial.print("Message arrived [");
  Serial.print(topic);
  Serial.print("]: ");
  for (unsigned int i = 0; i < length; i++) {
    Serial.print((char)payload[i]);
  }
  Serial.println();
}

void syncTimeNTP() {
  // TLS certificate validation requires a valid current clock
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  Serial.print("Syncing NTP time");
  time_t now = time(nullptr);
  while (now < 1700000000) {
    delay(500);
    Serial.print(".");
    now = time(nullptr);
  }
  Serial.println("\nTime synced.");
}

void reconnectMQTT() {
  while (!client.connected()) {
    String mac = WiFi.macAddress();
    mac.replace(":", "");
    String clientId = "mltm-" + mac;
    status_topic = "mltm/status/" + mac;

    Serial.print("Connecting to EMQX Cloud as ");
    Serial.print(clientId);
    Serial.print("...");

    // Connect with Last Will & Testament: retained "offline" on unexpected disconnect
    if (client.connect(clientId.c_str(), mqtt_user, mqtt_pass,
                       status_topic.c_str(), 1, true, "offline")) {
      Serial.println("connected!");

      // Announce online status (retained)
      client.publish(status_topic.c_str(), "online", true);

      // Subscribe to incoming transit commands
      client.subscribe(cmd_topic);
      Serial.print("Subscribed to: ");
      Serial.println(cmd_topic);
    } else {
      Serial.print("failed, rc=");
      Serial.print(client.state());
      Serial.println(" retrying in 5s...");
      delay(5000);
    }
  }
}

void setup() {
  Serial.begin(115200);

  WiFiManager wm;
  wm.autoConnect("MLTM-Setup");

  syncTimeNTP();

  espClient.setCACert(root_ca);
  client.setServer(mqtt_broker, mqtt_port);
  client.setBufferSize(2048);
  client.setCallback(callback);
}

void loop() {
  if (!client.connected()) {
    reconnectMQTT();
  }
  client.loop();
}
