# UAV Power-Line Inspection: Ground Station GUI and Pi Camera Tools

A browser-based ground station and a set of Raspberry Pi scripts for a drone that inspects power lines with a thermal camera and an RGB camera side by side.

<!-- TODO photo: drone in flight -->
<!-- TODO photo: poster -->

## Project overview

This repository is part of a VCU Electrical and Computer Engineering senior design capstone (2025-2026).

**Problem.** Power-line faults such as overheating connectors and failing insulators often show up as hot spots before they fail. Inspecting lines by hand or from a helicopter is slow, costly, and risky.

**Approach.** A multirotor UAV carries a thermal camera (HTI HT-301) and a USB RGB camera on a companion computer (Raspberry Pi), with a Pixhawk flight controller. The Pi streams both feeds to a ground station so an operator can watch the thermal and visual views together and spot hot components. The onboard camera stack runs on ROS 2 (see [BrianH653/ECE408Capstone](https://github.com/BrianH653/ECE408Capstone)), and the ground station is available both as the web GUI in this repo and as a Flutter app ([Elsh22/Senior-desgin-mobile-app](https://github.com/Elsh22/Senior-desgin-mobile-app)).

**Team.** Hussein Elshowaya, Kevin Nguyen, Tyler Hughes, Brian Holland
**Advisor.** Dr. Robert Klenke
**Poster.** Presented March 2026.

## What this repo contains

### Web ground station (`GUI/`)

Two standalone HTML pages. Open them in a browser; there is no build step. Both load Tailwind CSS and Google Fonts from a CDN, so the browser needs internet access for styling.

- **`GUI/GUI.html` (UAV Inspection Portal).** Shows the thermal and HD feeds side by side, a UTC (Zulu) clock, and a flight timer. A settings dialog takes the Pi's IP address, saves it in the browser's `localStorage`, and points both feeds at the ROS 2 `web_video_server` on port 8080:
  - Thermal: `http://<pi-ip>:8080/stream?topic=/usbcam/image_raw`
  - HD: `http://<pi-ip>:8080/stream?topic=/webcam/image_raw`
  - Default IP: `172.20.10.2`
- **`GUI/GUI2.html` (Tactical Command and Control Dashboard).** A darker layout with a Leaflet map (OpenStreetMap tiles) centered on Engineering West Hall at VCU, plus the HD and thermal feeds from the same `web_video_server` URLs (hardcoded to `172.20.10.2`, MJPEG, quality 60). The drone marker on the map is static, and the "Stabilize" and "Kill Switch" buttons are layout only; they are not wired to any action.

### Raspberry Pi scripts (`Python/`)

| File | What it does |
| --- | --- |
| `pi5_camera_server_final.py` | Flask server that streams the thermal camera (V4L2 device 2, JET colormap, 640x480) and the HD camera (device 0, 1280x720 MJPEG) as MJPEG over HTTP. Tuned for low latency (buffer size 1, JPEG quality 60). |
| `pi5_camera_server_v2.py` | Flask server that reads the HT-301 through `ht301_hacklib` when it is available and falls back to HD-only mode when it is not. Serves its own HTML preview page at `/`. |
| `simple_dual_camera_server.py` | A simpler OpenCV-only version of the dual camera server. |
| `drone_tracker.py` | Connects to the Pixhawk over MAVLink (`/dev/ttyACM1`, 57600 baud), requests the position stream, and prints GPS fix type, satellite count, latitude, longitude, and altitude. |
| `pixhawk.py` | Bench test: connects to the Pixhawk, waits 30 s for the gyros to settle, arms, sends a 50% throttle RC override for 3 s, then disarms. **The motors spin. Remove the propellers before running it.** |
| `requirements.txt` | Python dependencies for the camera servers (Flask, Flask-CORS, OpenCV, NumPy). |

All three Flask servers listen on `0.0.0.0:5000` and expose:

- `/thermal`: thermal MJPEG stream
- `/hd`: HD MJPEG stream
- `/status`: JSON with per-camera connection state and FPS

The thermal min/max temperatures in `/status` are placeholder values in `pi5_camera_server_final.py` and `simple_dual_camera_server.py`. Only `pi5_camera_server_v2.py` computes them from frame data, and only when the HT-301 library is loaded.

Note: the HTML GUIs read from the ROS 2 `web_video_server` (port 8080), not from these Flask servers (port 5000). The Flask servers are a standalone alternative; open `http://<pi-ip>:5000/thermal` or `/hd` directly in a browser to view them.

### Other files

- `get-docker.sh`: Docker's official convenience install script, kept here for setting up the Pi.
- `Python/ht301_hacklib`: a git submodule pointer to [stawel/ht301_hacklib](https://github.com/stawel/ht301_hacklib). There is no `.gitmodules` file, so `git submodule update` will not fetch it; clone it manually (see below).

## How to run

### Web GUI

1. Start the onboard ROS 2 camera stack on the Pi (from [BrianH653/ECE408Capstone](https://github.com/BrianH653/ECE408Capstone)):
   ```bash
   ros2 launch ht301_thermal_ros camera_launch.py
   ```
2. Open `GUI/GUI.html` or `GUI/GUI2.html` in a browser on a machine on the same network as the Pi.
3. In `GUI.html`, open the settings dialog, enter the Pi's IP address, and connect. `GUI2.html` uses `172.20.10.2`; edit the `src` URLs in the file to change it.

### Flask camera server (on the Pi)

```bash
cd Python
pip install -r requirements.txt --break-system-packages

# Optional, for HT-301 support in pi5_camera_server_v2.py
git clone https://github.com/stawel/ht301_hacklib.git
pip install pyusb hidapi --break-system-packages

python3 pi5_camera_server_final.py
```

The server prints its address. View the streams at `http://<pi-ip>:5000/thermal` and `http://<pi-ip>:5000/hd`. Camera device numbers (0 for HD, 2 for thermal) are set in the scripts; change them if your devices enumerate differently.

### Pixhawk scripts

```bash
pip install pymavlink --break-system-packages
python3 drone_tracker.py   # prints GPS data
python3 pixhawk.py         # ARMS AND SPINS MOTORS, props off
```

Both scripts expect the Pixhawk on `/dev/ttyACM1` at 57600 baud.

## Layout

```
Senior-desgin/
├── GUI/
│   ├── GUI.html                       # Inspection portal (side-by-side feeds)
│   └── GUI2.html                      # Command dashboard with Leaflet map
├── Python/
│   ├── pi5_camera_server_final.py     # Optimized Flask dual-camera server
│   ├── pi5_camera_server_v2.py        # Flask server with HT-301 library support
│   ├── simple_dual_camera_server.py   # Minimal OpenCV Flask server
│   ├── drone_tracker.py               # Pixhawk GPS readout over MAVLink
│   ├── pixhawk.py                     # Arm / motor spin bench test
│   ├── requirements.txt
│   └── ht301_hacklib                  # submodule pointer (see above)
├── get-docker.sh
└── LICENSE
```

## Related repositories

- [Elsh22/Senior-desgin-mobile-app](https://github.com/Elsh22/Senior-desgin-mobile-app): Flutter ground station app (RGB and thermal feeds, thermal session controls and alerts).
- [BrianH653/ECE408Capstone](https://github.com/BrianH653/ECE408Capstone): ROS 2 workspace for the onboard cameras (`ht301_thermal_ros` package, `web_video_server`, `rosbridge`).

## License

MIT. See [LICENSE](LICENSE).
