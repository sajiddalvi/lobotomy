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

// IST offset: UTC+5:30 (no DST)
const long IST_OFFSET_SEC = 5 * 3600 + 30 * 60;  // 19800s

long localScheduleVersion = 0;
int  lastCheckedMin       = -1;

// Line indices and station bounds
enum LineIdx : int {
  LINE_NONE = -1,
  LINE_W    = 0,
  LINE_C    = 1,
  LINE_H    = 2,
  LINE_TH   = 3,
  NUM_LINES
};

// Train direction from schedule.json ("d" field)
enum TrainDir : uint8_t {
  DIR_UP   = 0,  // green string
  DIR_DOWN = 1,  // amber string
  NUM_DIRS
};

// Visual state per station LED
enum StationState : uint8_t {
  ST_EMPTY      = 0,  // LED off
  ST_IN_TRANSIT = 1,  // Dimmed (train between stops)
  ST_AT_STATION = 2   // Full brightness (at stop for 1 minute)
};

constexpr size_t MAX_STATIONS_PER_LINE = 32;  // Harbour currently has the most (32)

const char* LINE_NAMES[NUM_LINES] = {"W", "C", "H", "TH"};
const char* DIR_NAMES[NUM_DIRS]   = {"UP", "DN"};

StationState stationActive[NUM_LINES][MAX_STATIONS_PER_LINE][NUM_DIRS];

WiFiClientSecure espClient;
PubSubClient client(espClient);

LineIdx lineToIdx(const char* l) {
  if (!l || l[0] == '\0') return LINE_NONE;
  if (l[0] == 'W') return LINE_W;
  if (l[0] == 'C') return LINE_C;
  if (l[0] == 'H') return LINE_H;
  if (l[0] == 'T') return LINE_TH;  // "TH"
  return LINE_NONE;
}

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
  lastCheckedMin = -1;  // Force immediate refresh on next loop()
  Serial.printf("[FS] Updated %s -> v=%ld\n", SCHEDULE_PATH, localScheduleVersion);
  return true;
}

void updateActiveTrains(int nowMin, bool isWeekend) {
  memset(stationActive, ST_EMPTY, sizeof(stationActive));

  File f = LittleFS.open(SCHEDULE_PATH, "r");
  if (!f) {
    Serial.println("[LED] Failed to open schedule.json");
    return;
  }

  // Jump straight to "weekday":[ or "weekend":[
  const char* targetKey = isWeekend ? "\"weekend\":[" : "\"weekday\":[";
  if (!f.find(targetKey)) {
    Serial.printf("[LED] Key %s not found\n", targetKey);
    f.close();
    return;
  }

  JsonDocument trainDoc;
  int activeCount = 0;

  while (f.available()) {
    DeserializationError err = deserializeJson(trainDoc, f);
    if (err) break;  // End of array or EOF

    int dep = trainDoc["dep"] | -1;
    int delta = nowMin - dep;
    if (delta >= 0) {
      JsonArray stops = trainDoc["s"].as<JsonArray>();
      if (!stops.isNull() && stops.size() > 0) {
        int lastOffset = stops[stops.size() - 1][1] | 0;
        if (delta <= lastOffset) {
          LineIdx lIdx = lineToIdx(trainDoc["l"] | "");
          int dir      = trainDoc["d"] | DIR_UP;

          int bestStIdx = -1;
          int bestStOff = -1;
          for (JsonArray stop : stops) {
            int stIdx = stop[0];
            int stOff = stop[1];
            if (stOff <= delta) {
              bestStIdx = stIdx;
              bestStOff = stOff;
            } else {
              break;  // stops are in ascending time order
            }
          }

          if (bestStIdx >= 0 && lIdx != LINE_NONE && bestStIdx < MAX_STATIONS_PER_LINE &&
              dir >= 0 && dir < NUM_DIRS) {
            // Full 1-minute stop duration
            StationState newState = (bestStOff == delta) ? ST_AT_STATION : ST_IN_TRANSIT;
            // Don't downgrade an already-bright station if another train is in transit there
            if (newState > stationActive[lIdx][bestStIdx][dir]) {
              stationActive[lIdx][bestStIdx][dir] = newState;
            }
            activeCount++;
          }
        }
      }
    }

    int c = f.peek();
    if (c == ',') {
      f.read();
    } else if (c == ']') {
      break;
    }
  }

  f.close();
  Serial.printf("[LED] min=%d (%s) -> %d active train markers\n",
                nowMin, isWeekend ? "weekend" : "weekday", activeCount);
}

void renderLEDs() {
  Serial.println("[LED] stationActive snapshot (station 0 -> 31, 0=off 1=transit X=at stop):");
  for (int l = 0; l < NUM_LINES; l++) {
    for (int d = 0; d < NUM_DIRS; d++) {
      char states[MAX_STATIONS_PER_LINE + 1];
      for (int s = 0; s < MAX_STATIONS_PER_LINE; s++) {
        StationState st = stationActive[l][s][d];
        states[s] = (st == ST_AT_STATION) ? 'X' : (st == ST_IN_TRANSIT ? '1' : '0');
      }
      states[MAX_STATIONS_PER_LINE] = '\0';
      Serial.printf("[LED] %-2s %-2s: %s\n", LINE_NAMES[l], DIR_NAMES[d], states);
    }
  }

  // Next: map stationActive[l][s][DIR_UP / DIR_DOWN]
  // (ST_EMPTY / ST_IN_TRANSIT / ST_AT_STATION) to your physical LED strings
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
  // TLS certificate validation requires a valid current clock; offset set to IST (+05:30)
  configTime(IST_OFFSET_SEC, 0, "pool.ntp.org", "time.nist.gov");
  Serial.print("Syncing NTP time");
  time_t now = time(nullptr);
  while (now < 1700000000) {
    delay(500);
    Serial.print(".");
    now = time(nullptr);
  }
  struct tm timeinfo;
  if (getLocalTime(&timeinfo)) {
    Serial.printf("\nTime synced (IST): %02d:%02d:%02d (wday=%d)\n",
                  timeinfo.tm_hour, timeinfo.tm_min, timeinfo.tm_sec, timeinfo.tm_wday);
  } else {
    Serial.println("\nTime synced.");
  }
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

  struct tm timeinfo;
  if (getLocalTime(&timeinfo) && timeinfo.tm_min != lastCheckedMin) {
    lastCheckedMin = timeinfo.tm_min;
    int nowMin = timeinfo.tm_hour * 60 + timeinfo.tm_min;
    bool isWeekend = (timeinfo.tm_wday == 0 || timeinfo.tm_wday == 6);
    updateActiveTrains(nowMin, isWeekend);
    renderLEDs();
  }
}

