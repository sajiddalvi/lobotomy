#include <WiFi.h>
#include <WiFiManager.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <HTTPClient.h>
#include <LittleFS.h>
#include <ArduinoJson.h>
#include <time.h>
#include "ca_cert.h"
#include "secrets.h"

// EMQX Cloud Serverless broker details
const char* mqtt_broker = "n011476f.aka.us-east-1.emqxsl.com";
const int   mqtt_port   = 8883;

// Topics (matches your ACL rules)
const char* cmd_topic = "mltm/cmd";
String status_topic;  // Built from MAC address: mltm/status/<MAC>

// Schedule storage & GitHub HTTPS endpoint
const char* SCHEDULE_PATH = "/schedule.json";
const char* SCHEDULE_TMP  = "/schedule.tmp";
const char* SCHEDULE_URL  = "https://raw.githubusercontent.com/sajiddalvi/lobotomy/main/host/schedule.json";

long localScheduleVersion = 0;

WiFiClientSecure espClient;
PubSubClient client(espClient);

bool initLittleFS() {
  if (!LittleFS.begin(true)) {  // true = format if mount fails first time
    Serial.println("[FS] LittleFS mount failed!");
    return false;
  }
  Serial.printf("[FS] Total: %u bytes, Used: %u bytes\n",
                LittleFS.totalBytes(), LittleFS.usedBytes());
  return true;
}

long readScheduleVersion(const char* path) {
  if (!LittleFS.exists(path)) {
    Serial.printf("[FS] File not found: %s\n", path);
    return 0;
  }

  File f = LittleFS.open(path, "r");
  if (!f) return 0;

  // Read only the top-level "v" field using a filter (minimal RAM)
  JsonDocument filter;
  filter["v"] = true;

  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, f, DeserializationOption::Filter(filter));
  f.close();

  if (err) {
    Serial.printf("[FS] Failed to parse v from %s: %s\n", path, err.c_str());
    return 0;
  }

  long v = doc["v"] | 0L;
  Serial.printf("[FS] %s version: %ld\n", path, v);
  return v;
}

bool downloadSchedule(const char* url) {
  // Use a dedicated TLS client so we don't disrupt the active MQTT connection
  WiFiClientSecure httpClient;
  httpClient.setInsecure();  // Replace with httpClient.setCACert(...) later if desired

  HTTPClient https;
  https.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);

  Serial.printf("[HTTP] Downloading %s\n", url);
  if (!https.begin(httpClient, url)) {
    Serial.println("[HTTP] begin() failed");
    return false;
  }

  int code = https.GET();
  if (code != HTTP_CODE_OK) {
    Serial.printf("[HTTP] GET failed, code: %d\n", code);
    https.end();
    return false;
  }

  File tmp = LittleFS.open(SCHEDULE_TMP, "w");
  if (!tmp) {
    Serial.println("[FS] Failed to open /schedule.tmp for write");
    https.end();
    return false;
  }

  int written = https.writeToStream(&tmp);
  tmp.close();
  https.end();

  Serial.printf("[HTTP] Wrote %d bytes to %s\n", written, SCHEDULE_TMP);
  if (written <= 0) {
    LittleFS.remove(SCHEDULE_TMP);
    return false;
  }

  // Verify the downloaded file has a valid version before swapping
  long newV = readScheduleVersion(SCHEDULE_TMP);
  if (newV <= 0) {
    Serial.println("[FS] Downloaded file invalid, keeping existing schedule.");
    LittleFS.remove(SCHEDULE_TMP);
    return false;
  }

  // Atomic swap
  if (LittleFS.exists(SCHEDULE_PATH)) {
    LittleFS.remove(SCHEDULE_PATH);
  }
  if (!LittleFS.rename(SCHEDULE_TMP, SCHEDULE_PATH)) {
    Serial.println("[FS] Rename failed!");
    return false;
  }

  localScheduleVersion = newV;
  Serial.printf("[FS] Updated %s -> v=%ld\n", SCHEDULE_PATH, localScheduleVersion);
  return true;
}

void publishOnlineStatus() {
  JsonDocument doc;
  doc["s"] = "online";
  doc["v"] = localScheduleVersion;

  char payload[96];
  serializeJson(doc, payload, sizeof(payload));
  client.publish(status_topic.c_str(), payload, true);
}

void callback(char* topic, byte* payload, unsigned int length) {
  Serial.print("Message arrived [");
  Serial.print(topic);
  Serial.print("]: ");
  for (unsigned int i = 0; i < length; i++) {
    Serial.print((char)payload[i]);
  }
  Serial.println();

  if (String(topic) == cmd_topic) {
    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, payload, length);
    if (err) {
      Serial.printf("[MQTT] JSON parse error: %s\n", err.c_str());
      return;
    }

    long remoteV = doc["v"] | 0L;
    const char* url = doc["url"] | SCHEDULE_URL;

    if (remoteV > localScheduleVersion) {
      Serial.printf("[MQTT] Newer schedule %ld > %ld, fetching...\n",
                    remoteV, localScheduleVersion);
      if (downloadSchedule(url)) {
        publishOnlineStatus();  // Report updated version
      }
    } else if (remoteV > 0) {
      Serial.printf("[MQTT] Schedule already up to date (v=%ld)\n", localScheduleVersion);
    }
  }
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

      // Announce online status with current schedule version (retained)
      publishOnlineStatus();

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

  if (initLittleFS()) {
    localScheduleVersion = readScheduleVersion(SCHEDULE_PATH);
    if (localScheduleVersion == 0) {
      downloadSchedule(SCHEDULE_URL);
    }
  }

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
