#!/usr/bin/env python3
"""
UAV Dual Camera Streaming Server for Raspberry Pi 5
Streams HTI HT-301 Thermal Camera + HD USB Camera
"""

import cv2
import numpy as np
from flask import Flask, Response, render_template, jsonify
from flask_cors import CORS
import threading
import time
import sys
import os

# Import HT-301 library
try:
    import ht301_hacklib as ht301
except ImportError:
    print("ERROR: ht301_hacklib not found!")
    print("Install with: pip install git+https://github.com/stawel/ht301_hacklib.git")
    sys.exit(1)

app = Flask(__name__)
CORS(app)  # Enable CORS for web clients

# Global variables for camera frames
thermal_frame = None
hd_frame = None
thermal_lock = threading.Lock()
hd_lock = threading.Lock()

# Camera status
camera_status = {
    'thermal': {'connected': False, 'fps': 0, 'max_temp': 0, 'min_temp': 0},
    'hd': {'connected': False, 'fps': 0, 'resolution': ''}
}

class ThermalCamera:
    """Wrapper for HTI HT-301 thermal camera using ht301_hacklib"""
    
    def __init__(self):
        self.camera = None
        self.running = False
        self.fps_counter = 0
        self.fps_time = time.time()
        
    def connect(self):
        """Connect to HT-301 thermal camera"""
        try:
            print("Connecting to HTI HT-301 thermal camera...")
            # Initialize the thermal camera
            self.camera = ht301.HT301()
            
            if self.camera.is_opened():
                print(f"✓ Thermal camera connected: {self.camera.get_resolution()}")
                camera_status['thermal']['connected'] = True
                return True
            else:
                print("✗ Failed to open thermal camera")
                return False
                
        except Exception as e:
            print(f"✗ Thermal camera error: {e}")
            return False
    
    def read_frame(self):
        """Read a frame from the thermal camera"""
        if not self.camera or not self.camera.is_opened():
            return None
            
        try:
            # Get thermal frame
            frame = self.camera.read()
            
            if frame is None:
                return None
            
            # Update FPS
            self.fps_counter += 1
            if time.time() - self.fps_time >= 1.0:
                camera_status['thermal']['fps'] = self.fps_counter
                self.fps_counter = 0
                self.fps_time = time.time()
            
            # Update temperature stats
            camera_status['thermal']['max_temp'] = float(np.max(frame))
            camera_status['thermal']['min_temp'] = float(np.min(frame))
            
            # Convert to colorized 8-bit image for display
            # Normalize to 0-255 range
            frame_normalized = cv2.normalize(frame, None, 0, 255, cv2.NORM_MINMAX)
            frame_8bit = frame_normalized.astype(np.uint8)
            
            # Apply colormap (COLORMAP_JET gives purple to red thermal look)
            frame_colored = cv2.applyColorMap(frame_8bit, cv2.COLORMAP_JET)
            
            # Resize to standard size (original is 384x288, upscale for better viewing)
            frame_resized = cv2.resize(frame_colored, (640, 480), interpolation=cv2.INTER_LINEAR)
            
            return frame_resized
            
        except Exception as e:
            print(f"Error reading thermal frame: {e}")
            return None
    
    def release(self):
        """Release the thermal camera"""
        if self.camera:
            self.camera.release()
            camera_status['thermal']['connected'] = False
            print("Thermal camera released")


class HDCamera:
    """Wrapper for HD USB camera"""
    
    def __init__(self, device_id=0):
        self.camera = None
        self.device_id = device_id
        self.fps_counter = 0
        self.fps_time = time.time()
        
    def connect(self):
        """Connect to HD USB camera"""
        try:
            print(f"Connecting to HD camera (device {self.device_id})...")
            self.camera = cv2.VideoCapture(self.device_id)
            
            if self.camera.isOpened():
                # Set camera properties for best quality
                self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
                self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
                self.camera.set(cv2.CAP_PROP_FPS, 30)
                
                # Get actual resolution
                width = int(self.camera.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(self.camera.get(cv2.CAP_PROP_FRAME_HEIGHT))
                
                print(f"✓ HD camera connected: {width}x{height}")
                camera_status['hd']['connected'] = True
                camera_status['hd']['resolution'] = f"{width}x{height}"
                return True
            else:
                print("✗ Failed to open HD camera")
                return False
                
        except Exception as e:
            print(f"✗ HD camera error: {e}")
            return False
    
    def read_frame(self):
        """Read a frame from the HD camera"""
        if not self.camera or not self.camera.isOpened():
            return None
            
        try:
            ret, frame = self.camera.read()
            
            if not ret:
                return None
            
            # Update FPS
            self.fps_counter += 1
            if time.time() - self.fps_time >= 1.0:
                camera_status['hd']['fps'] = self.fps_counter
                self.fps_counter = 0
                self.fps_time = time.time()
            
            return frame
            
        except Exception as e:
            print(f"Error reading HD frame: {e}")
            return None
    
    def release(self):
        """Release the HD camera"""
        if self.camera:
            self.camera.release()
            camera_status['hd']['connected'] = False
            print("HD camera released")


# Initialize cameras
thermal_cam = ThermalCamera()
hd_cam = HDCamera(device_id=0)  # Adjust device_id if needed


def thermal_capture_thread():
    """Thread for continuously capturing thermal camera frames"""
    global thermal_frame
    
    if not thermal_cam.connect():
        print("Failed to initialize thermal camera")
        return
    
    print("Thermal camera thread started")
    
    while True:
        frame = thermal_cam.read_frame()
        
        if frame is not None:
            with thermal_lock:
                thermal_frame = frame.copy()
        else:
            time.sleep(0.1)  # Wait a bit if frame read failed


def hd_capture_thread():
    """Thread for continuously capturing HD camera frames"""
    global hd_frame
    
    if not hd_cam.connect():
        print("Failed to initialize HD camera")
        return
    
    print("HD camera thread started")
    
    while True:
        frame = hd_cam.read_frame()
        
        if frame is not None:
            with hd_lock:
                hd_frame = frame.copy()
        else:
            time.sleep(0.1)  # Wait a bit if frame read failed


def generate_thermal_stream():
    """Generator for thermal camera MJPEG stream"""
    while True:
        with thermal_lock:
            if thermal_frame is None:
                # Send a black frame if no frame available
                blank = np.zeros((480, 640, 3), dtype=np.uint8)
                ret, buffer = cv2.imencode('.jpg', blank)
            else:
                ret, buffer = cv2.imencode('.jpg', thermal_frame, 
                                          [cv2.IMWRITE_JPEG_QUALITY, 85])
        
        if ret:
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        
        time.sleep(0.033)  # ~30 FPS


def generate_hd_stream():
    """Generator for HD camera MJPEG stream"""
    while True:
        with hd_lock:
            if hd_frame is None:
                # Send a black frame if no frame available
                blank = np.zeros((1080, 1920, 3), dtype=np.uint8)
                ret, buffer = cv2.imencode('.jpg', blank)
            else:
                ret, buffer = cv2.imencode('.jpg', hd_frame,
                                          [cv2.IMWRITE_JPEG_QUALITY, 85])
        
        if ret:
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        
        time.sleep(0.033)  # ~30 FPS


@app.route('/')
def index():
    """Serve main page"""
    return """
    <html>
    <head><title>UAV Camera Server</title></head>
    <body style="background: #000; color: #0f0; font-family: monospace; padding: 20px;">
        <h1>🚁 UAV Dual Camera Server - ONLINE</h1>
        <p>Server is running. Connect your GUI client to:</p>
        <ul>
            <li>Thermal Feed: <code>http://PI_IP:5000/thermal</code></li>
            <li>HD Feed: <code>http://PI_IP:5000/hd</code></li>
            <li>Status API: <code>http://PI_IP:5000/status</code></li>
        </ul>
        <h2>Camera Status:</h2>
        <pre id="status">Loading...</pre>
        <script>
            setInterval(() => {
                fetch('/status')
                    .then(r => r.json())
                    .then(data => {
                        document.getElementById('status').textContent = JSON.stringify(data, null, 2);
                    });
            }, 1000);
        </script>
    </body>
    </html>
    """


@app.route('/thermal')
def thermal_feed():
    """Thermal camera video feed endpoint"""
    return Response(generate_thermal_stream(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/hd')
def hd_feed():
    """HD camera video feed endpoint"""
    return Response(generate_hd_stream(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/status')
def status():
    """Camera status API endpoint"""
    return jsonify(camera_status)


def main():
    """Main function"""
    print("=" * 60)
    print("UAV Dual Camera Streaming Server")
    print("=" * 60)
    
    # Start camera capture threads
    thermal_thread = threading.Thread(target=thermal_capture_thread, daemon=True)
    hd_thread = threading.Thread(target=hd_capture_thread, daemon=True)
    
    thermal_thread.start()
    hd_thread.start()
    
    # Give cameras time to initialize
    time.sleep(2)
    
    # Get Pi's IP address
    import socket
    hostname = socket.gethostname()
    ip_address = socket.gethostbyname(hostname)
    
    print("\n" + "=" * 60)
    print(f"Server ready at: http://{ip_address}:5000")
    print("=" * 60)
    print(f"\nThermal feed: http://{ip_address}:5000/thermal")
    print(f"HD feed:      http://{ip_address}:5000/hd")
    print(f"Status API:   http://{ip_address}:5000/status")
    print("\nPress Ctrl+C to stop")
    print("=" * 60 + "\n")
    
    try:
        # Run Flask server
        app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
    except KeyboardInterrupt:
        print("\nShutting down...")
        thermal_cam.release()
        hd_cam.release()
        print("Server stopped")


if __name__ == '__main__':
    main()