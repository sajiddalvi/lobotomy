import json
import os
import ssl
import time
from datetime import datetime, timezone, timedelta
import paho.mqtt.client as mqtt

from secrets import MQTT_USER, MQTT_PASS

MQTT_BROKER = "n011476f.aka.us-east-1.emqxsl.com"
MQTT_PORT = 8883
CA_CERT = os.path.expanduser("~/Downloads/emqxsl-ca.crt")
CMD_TOPIC = "mltm/cmd"

IST = timezone(timedelta(hours=5, minutes=30))
TIMETABLE_PATH = os.path.join(os.path.dirname(__file__), "timetable.json")

# Set to True to watch trains move quickly during LED testing
# Set to False to match real-world IST time against timetable.json
FAST_MODE = False


def load_timetable() -> list[dict]:
    with open(TIMETABLE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_active_trains_real(timetable: list[dict]) -> list[dict]:
    """Return trains currently running based on real IST time."""
    now = datetime.now(IST)
    now_mins = now.hour * 60 + now.minute + now.second / 60.0
    active = []

    for train in timetable:
        dep_h, dep_m = map(int, train["dep"].split(":"))
        dep_mins = dep_h * 60 + dep_m
        elapsed = now_mins - dep_mins
        last_offset = train["stops"][-1][1]

        if 0 <= elapsed <= last_offset:
            current_station = train["stops"][0][0]
            for station, offset in train["stops"]:
                if elapsed >= offset:
                    current_station = station
            active.append({
                "id": train["id"],
                "s": current_station,
                "d": 0,  # delay in minutes
            })
    return active


def get_active_trains_fast(timetable: list[dict], tick: int) -> list[dict]:
    """Advance every train by one stop per publish cycle for quick LED testing."""
    active = []
    for train in timetable:
        stops = train["stops"]
        station = stops[tick % len(stops)][0]
        active.append({
            "id": train["id"],
            "s": station,
            "d": 0,
        })
    return active


def build_mqtt_client() -> mqtt.Client:
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="mltm-mac-publisher",
        protocol=mqtt.MQTTv5,
    )
    client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.tls_set(ca_certs=CA_CERT, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    return client


def main():
    timetable = load_timetable()
    client = build_mqtt_client()
    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    client.loop_start()

    tick = 0
    try:
        while True:
            if FAST_MODE:
                updates = get_active_trains_fast(timetable, tick)
                interval = 5
            else:
                updates = get_active_trains_real(timetable)
                interval = 30

            msg = json.dumps(updates, separators=(",", ":"))
            info = client.publish(CMD_TOPIC, msg, qos=1)
            info.wait_for_publish()
            print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Published ({len(msg)} bytes) -> {CMD_TOPIC}: {msg}")

            tick += 1
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopping publisher...")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()

