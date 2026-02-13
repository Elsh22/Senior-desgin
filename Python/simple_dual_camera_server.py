
#!/usr/bin/env python3
"""
Simple Dual Camera Server - Uses OpenCV for both cameras
"""
import cv2
import numpy as np
from flask import Flask, Response, jsonify
from flask_cors import CORS
import threading
import time

app = Flask(__name__)
CORS(app)

# Global variables
thermal_frame = None
hd_frame = None
thermal_lock = threading.Lock()
hd_lock = threading.Lock()

camera_status = {
    'thermal': {'connected': False, 'fps': 0, 'max_temp': 0, 'min_temp': 0},
    'hd': {'connected': False, 'fps': 0, 'resolution': ''}
}

def thermal_thread():
    """Capture thermal camera (device 2)"""
    global thermal_frame
    
    print("Opening thermal camera (device 2)...")
    cam = cv2.VideoCapture(2)
    
    if not cam.isOpened():
        print("✗ Failed to open thermal camera")
        return
    
    width = int(cam.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cam.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"✓ Thermal camera: {width}x{height}")
    camera_status['thermal']['connected'] = True
    
    fps_counter = 0
    fps_time = time.time()
    
    while True:
        ret, frame = cam.read()
        if not ret:
            time.sleep(0.1)
            continue
        
        # Convert to thermal colormap
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        colored = cv2.applyColorMap(gray, cv2.COLORMAP_JET)
        
        # Resize to 640x480
        resized = cv2.resize(colored, (640, 480))
        
        # Update FPS
        fps_counter += 1
        if time.time() - fps_time >= 1.0:
            camera_status['thermal']['fps'] = fps_counter
            fps_counter = 0
            fps_time = time.time()
        
        # Simulate temperature
        camera_status['thermal']['max_temp'] = 30.0 + np.random.randn() * 5
        camera_status['thermal']['min_temp'] = 20.0 + np.random.randn() * 2
        
        with thermal_lock:
            thermal_frame = resized.copy()

def hd_thread():
    """Capture HD camera (device 0)"""
    global hd_frame
    
    print("Opening HD camera (device 0)...")
    cam = cv2.VideoCapture(0)
    
    if not cam.isOpened():
        print("✗ Failed to open HD camera")
        return
    
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    
    width = int(cam.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cam.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"✓ HD camera: {width}x{height}")
    camera_status['hd']['connected'] = True
    camera_status['hd']['resolution'] = f"{width}x{height}"
    
    fps_counter = 0
    fps_time = time.time()
    
    while True:
        ret, frame = cam.read()
        if not ret:
            time.sleep(0.1)
            continue
        
        fps_counter += 1
        if time.time() - fps_time >= 1.0:
            camera_status['hd']['fps'] = fps_counter
            fps_counter = 0
            fps_time = time.time()
        
        with hd_lock:
            hd_frame = frame.copy()

def gen_thermal():
    """Generate thermal stream"""
    while True:
        with thermal_lock:
            if thermal_frame is None:
                blank = np.zeros((480, 640, 3), dtype=np.uint8)
                ret, buffer = cv2.imencode('.jpg', blank)
            else:
                ret, buffer = cv2.imencode('.jpg', thermal_frame,
                                          [cv2.IMWRITE_JPEG_QUALITY, 85])
        
        if ret:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        time.sleep(0.033)

def gen_hd():
    """Generate HD stream"""
    while True:
        with hd_lock:
            if hd_frame is None:
                blank = np.zeros((1080, 1920, 3), dtype=np.uint8)
                ret, buffer = cv2.imencode('.jpg', blank)
            else:
                ret, buffer = cv2.imencode('.jpg', hd_frame,
                                          [cv2.IMWRITE_JPEG_QUALITY, 85])
        
        if ret:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        time.sleep(0.033)

@app.route('/')
def index():
    return """<h1>🚁 Camera Server Online</h1>
    <p>Thermal: <a href="/thermal">http://172.20.10.2:5000/thermal</a></p>
    <p>HD: <a href="/hd">http://172.20.10.2:5000/hd</a></p>
    <p>Status: <a href="/status">http://172.20.10.2:5000/status</a></p>"""

@app.route('/thermal')
def thermal():
    return Response(gen_thermal(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/hd')
def hd():
    return Response(gen_hd(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/status')
def status():
    return jsonify(camera_status)

if __name__ == '__main__':
    print("=" * 60)
    print("Starting Dual Camera Server")
    print("=" * 60)
    
    # Start camera threads
    threading.Thread(target=thermal_thread, daemon=True).start()
    threading.Thread(target=hd_thread, daemon=True).start()
    
    time.sleep(2)
    
    import socket
    ip = socket.gethostbyname(socket.gethostname())
    
    print(f"\nServer ready at: http://{ip}:5000")
    print("=" * 60)
    
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
EOF
