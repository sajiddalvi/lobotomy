# lobotomy

## Updating `schedule.json`

1. **Update the JSON** and increment `"v"` (format: `YYYYMMDDNN`, e.g., `2026122501` → `2026122502`).
2. **Push to GitHub:**
   ```bash
   git add host/schedule.json && git commit -m "Update schedule v2026122502" && git push origin main```
3. Send MQTT command (with -r to retain so offline boards pick it up on reconnect):
```mosquitto_pub -h n011476f.aka.us-east-1.emqxsl.com -p 8883 \
  --cafile emqxsl-ca.crt \
  -u <mqtt_user> -P <mqtt_pass> \
  -t mltm/cmd -r -m '{"v": 2026122502}'
```
  *(Note: replace `emqxsl-ca.crt` with the path to your downloaded EMQX CA certificate file, and use your publisher credentials for `<mqtt_user>` / `<mqtt_pass>`.)*

