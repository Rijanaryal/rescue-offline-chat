# RescueLink — Offline Emergency Team Hub

A beginner-friendly IoT/communication project for a local network. It is a prototype, not certified emergency equipment.

## Features
- Local chat stored in SQLite
- Callsign/team-code joining
- SOS alert message
- Local member presence and manually shared location/zone
- Optional ESP32 demo sensor posting
- Offline browser message queue (stored on the device that sent it)
- Export/import JSON for transferring data between hubs when a connection is available
- Responsive browser UI

## Requirements
- Python 3.9+ (no pip packages required)
- VS Code (optional but recommended)
- Same local Wi-Fi/hotspot for connected phones and laptops

## Run in VS Code (Windows)
1. Extract the ZIP and open the `RescueLink` folder in VS Code.
2. Open Terminal → New Terminal.
3. Run:
   ```powershell
   python app.py
   ```
   If your Windows uses the Python launcher:
   ```powershell
   py app.py
   ```
4. Open `http://127.0.0.1:8765` on the host laptop.
5. For phones/other laptops on the same Wi-Fi, open the LAN URL printed in the terminal (example `http://192.168.x.x:8765`).
6. Join with any callsign and the default demo team code `2468`.

If Windows Firewall asks, allow Python on **Private networks only** for your own local network.

## Use without internet
You can start a hotspot/router with no internet and connect devices to it. Run the hub on a laptop connected to that local network. The host computer and router/hotspot still need power.

## Change the demo team code / sensor token
PowerShell, before starting:
```powershell
$env:RESCUELINK_TEAM_CODE="YOUR-TEAM-CODE"
$env:RESCUELINK_SENSOR_TOKEN="YOUR-SENSOR-TOKEN"
python app.py
```
The ESP32 sketch must use the same sensor token. The server defaults are demo values and are not secure.

## Optional ESP32 demo
- Open `esp32/RescueLink_Sensor.ino` in Arduino IDE.
- Select an ESP32 board and port.
- Change Wi-Fi credentials, hub IP, and sensor token.
- The analog input example uses GPIO34 and a potentiometer/safe low-voltage test input.
- The reading is a demo value only; it is **not** a gas, smoke, fire, or life-safety detector. Do not use it to make real emergency decisions.

## Data
`rescue_link.db` is created automatically beside `app.py`. It contains chat and sensor records. Back it up by stopping the server and copying the file.

## Hub transfer
Use **Export hub data** to download JSON on one hub, then **Import hub data** on another. This is manual transfer, not automatic peer-to-peer synchronization. Imports deduplicate messages by ID.

## Troubleshooting
- Port in use: `$env:PORT="8766"; python app.py`, then open port 8766.
- Phone cannot connect: ensure same Wi-Fi, use LAN URL, and allow Python on Private Windows Firewall.
- Do not expose this prototype to the public internet or use it for sensitive information.
- Internet-hosted fonts are optional and may not load offline; the system font fallback still works.

## Project structure
```text
RescueLink/
  app.py
  README.md
  web/
    index.html
    style.css
    app.js
  esp32/
    RescueLink_Sensor.ino
```
