#!/usr/bin/env python3
"""
Optimized Dual Camera Server - High FPS, Low Latency
Compatible with Tactical UAV Inspection Dashboard GUI
"""
import cv2
import numpy as np
from flask import Flask, Response, jsonify
from flask_cors import CORS
import threading
import time

app = Flask(__name__)
CORS(app)  # Enable CORS so the GUI can access from different origin

# Global variables
thermal_frame = None
hd_frame = None
thermal_lock = threading.Lock()
hd_lock = threading.Lock()

camera_status = {
    'thermal': {'connected': False, 'fps': 0, 'max_temp': 0, 'min_temp': 0},
    'hd': {'connected': False, 'fps': 0, 'resolution': ''}
}

# Optimization settings
THERMAL_WIDTH = 640
THERMAL_HEIGHT = 480
HD_WIDTH = 1280  # Reduced from 1920 for faster encoding
HD_HEIGHT = 720  # Reduced from 1080 for faster encoding
JPEG_QUALITY = 60  # Lower = faster encoding, smaller files
SKIP_FRAMES = 1  # Process every Nth frame (1 = all frames, 2 = every other frame)

def thermal_thread():
    """Capture thermal camera (device 2) - OPTIMIZED"""
    global thermal_frame
    
    print("Opening thermal camera (device 2)...")
    cam = cv2.VideoCapture(2, cv2.CAP_V4L2)  # Use V4L2 backend for better performance
    
    if not cam.isOpened():
        print("✗ Failed to open thermal camera")
        return
    
    # Set camera properties for speed
    cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer to minimize latency
    cam.set(cv2.CAP_PROP_FPS, 30)  # Request higher FPS
    
    width = int(cam.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cam.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"✓ Thermal camera: {width}x{height}")
    camera_status['thermal']['connected'] = True
    
    fps_counter = 0
    fps_time = time.time()
    frame_count = 0
    
    # Pre-allocate resize buffers for speed
    resize_needed = (width != THERMAL_WIDTH or height != THERMAL_HEIGHT)
    
    while True:
        ret, frame = cam.read()
        if not ret:
            time.sleep(0.001)  # Very short sleep to retry quickly
            continue
        
        frame_count += 1
        if frame_count % SKIP_FRAMES != 0:
            continue  # Skip frames for higher effective FPS
        
        # Fast conversion to thermal colormap
        if len(frame.shape) == 3 and frame.shape[2] == 3:  # If color, convert to gray first
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame
        
        # Apply thermal colormap
        colored = cv2.applyColorMap(gray, cv2.COLORMAP_JET)
        
        # Only resize if needed
        if resize_needed:
            resized = cv2.resize(colored, (THERMAL_WIDTH, THERMAL_HEIGHT), 
                               interpolation=cv2.INTER_NEAREST)  # Fastest interpolation
        else:
            resized = colored
        
        # Update FPS counter
        fps_counter += 1
        current_time = time.time()
        if current_time - fps_time >= 1.0:
            camera_status['thermal']['fps'] = fps_counter
            fps_counter = 0
            fps_time = current_time
        
        # Simulate temperature (you can replace with real temp data later)
        camera_status['thermal']['max_temp'] = 30.0 + (fps_counter % 10)
        camera_status['thermal']['min_temp'] = 20.0 + (fps_counter % 5)
        
        with thermal_lock:
            thermal_frame = resized

def hd_thread():
    """Capture HD camera (device 0) - OPTIMIZED"""
    global hd_frame
    
    print("Opening HD camera (device 0)...")
    cam = cv2.VideoCapture(0, cv2.CAP_V4L2)  # Use V4L2 backend
    
    if not cam.isOpened():
        print("✗ Failed to open HD camera")
        return
    
    # Set optimized properties
    cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Minimize latency
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, HD_WIDTH)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, HD_HEIGHT)
    cam.set(cv2.CAP_PROP_FPS, 30)
    cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('M','J','P','G'))  # Use MJPEG format for speed
    
    width = int(cam.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cam.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"✓ HD camera: {width}x{height}")
    camera_status['hd']['connected'] = True
    camera_status['hd']['resolution'] = f"{width}x{height}"
    
    fps_counter = 0
    fps_time = time.time()
    frame_count = 0
    
    while True:
        ret, frame = cam.read()
        if not ret:
            time.sleep(0.001)
            continue
        
        frame_count += 1
        if frame_count % SKIP_FRAMES != 0:
            continue
        
        fps_counter += 1
        current_time = time.time()
        if current_time - fps_time >= 1.0:
            camera_status['hd']['fps'] = fps_counter
            fps_counter = 0
            fps_time = current_time
        
        with hd_lock:
            hd_frame = frame

def gen_thermal():
    """Generate thermal stream - OPTIMIZED"""
    # Pre-define JPEG encoding parameters for speed
    encode_param = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY,
                   cv2.IMWRITE_JPEG_OPTIMIZE, 0,  # Disable optimization for speed
                   cv2.IMWRITE_JPEG_PROGRESSIVE, 0]  # Disable progressive for speed
    
    blank = np.zeros((THERMAL_HEIGHT, THERMAL_WIDTH, 3), dtype=np.uint8)
    
    while True:
        with thermal_lock:
            frame = thermal_frame
        
        if frame is None:
            ret, buffer = cv2.imencode('.jpg', blank, encode_param)
        else:
            ret, buffer = cv2.imencode('.jpg', frame, encode_param)
        
        if ret:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        
        time.sleep(0.001)  # Very short sleep, not 0.033!

def gen_hd():
    """Generate HD stream - OPTIMIZED"""
    encode_param = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY,
                   cv2.IMWRITE_JPEG_OPTIMIZE, 0,
                   cv2.IMWRITE_JPEG_PROGRESSIVE, 0]
    
    blank = np.zeros((HD_HEIGHT, HD_WIDTH, 3), dtype=np.uint8)
    
    while True:
        with hd_lock:
            frame = hd_frame
        
        if frame is None:
            ret, buffer = cv2.imencode('.jpg', blank, encode_param)
        else:
            ret, buffer = cv2.imencode('.jpg', frame, encode_param)
        
        if ret:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        
        time.sleep(0.001)

@app.route('/')
def index():
    return """<h1>🚁 Dual Camera Server - Running</h1>
    <p>Thermal: <a href="/thermal">/thermal</a></p>
    <p>HD: <a href="/hd">/hd</a></p>
    <p>Status: <a href="/status">/status</a></p>
    <p style="margin-top:20px;">Open the GUI.html file in your browser and enter this Pi's IP address.</p>
    <style>body{background:#000;color:#0f0;font-family:monospace;padding:20px;}</style>"""

@app.route('/thermal')
def thermal():
    return Response(gen_thermal(), 
                   mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/hd')
def hd():
    return Response(gen_hd(), 
                   mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/status')
def status():
    """Return status in the format expected by the GUI"""
    return jsonify(camera_status)

if __name__ == '__main__':
    print("=" * 60)
    print("Tactical UAV Dual Camera Server")
    print("=" * 60)
    print(f"Thermal: {THERMAL_WIDTH}x{THERMAL_HEIGHT}")
    print(f"HD: {HD_WIDTH}x{HD_HEIGHT}")
    print(f"JPEG Quality: {JPEG_QUALITY}%")
    print("=" * 60)
    
    # Start camera threads with high priority
    t1 = threading.Thread(target=thermal_thread, daemon=True)
    t2 = threading.Thread(target=hd_thread, daemon=True)
    
    t1.start()
    t2.start()
    
    time.sleep(2)
    
    import socket
    try:
        # Get the Pi's IP address
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except:
        ip = "localhost"
    
    print(f"\n✓ Server ready at: http://{ip}:5000")
    print(f"✓ Thermal stream: http://{ip}:5000/thermal")
    print(f"✓ HD stream: http://{ip}:5000/hd")
    print(f"✓ Status API: http://{ip}:5000/status")
    print(f"\n📱 To use the GUI:")
    print(f"   1. Open GUI.html in your browser")
    print(f"   2. Enter IP address: {ip}")
    print(f"   3. Click 'Connect'")
    print("\nOptimized for maximum FPS!")
    print("=" * 60)
    
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)