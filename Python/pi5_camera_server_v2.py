#!/usr/bin/env python3
"""
UAV Dual Camera Streaming Server for Raspberry Pi 5
Streams HTI HT-301 Thermal Camera + HD USB Camera
CORRECTED VERSION - Fixed ht301 import
"""

import cv2
import numpy as np
from flask import Flask, Response, render_template, jsonify
from flask_cors import CORS
import threading
import time
import sys
import os

# Add local ht301_hacklib to path if it exists
local_ht301_path = os.path.join(os.path.dirname(__file__), 'ht301_hacklib')
if os.path.exists(local_ht301_path):
    sys.path.insert(0, local_ht301_path)
    print(f"Using local ht301_hacklib from: {local_ht301_path}")

# Import HT-301 library - CORRECTED IMPORT
try:
    # The library is a single file ht301_hacklib.py with HT301 class
    from ht301_hacklib import HT301
    HT301_AVAILABLE = True
    print("✓ HT301 class imported successfully")
except ImportError as e:
    print("=" * 60)
    print("WARNING: HT301 thermal camera library not found!")
    print("=" * 60)
    print("\nTo install, run:")
    print("  cd ~/Senior-desgin/Python")
    print("  git clone https://github.com/stawel/ht301_hacklib.git")
    print("  pip install pyusb hidapi --break-system-packages")
    print("\n" + "=" * 60)
    print("\nContinuing with HD camera only mode...\n")
    HT301_AVAILABLE = False
    HT301 = None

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
    """Wrapper for HTI HT-301 thermal camera"""
    
    def __init__(self):
        self.camera = None
        self.running = False
        self.fps_counter = 0
        self.fps_time = time.time()
        self.dummy_mode = False
        
    def connect(self):
        """Connect to HT-301 thermal camera"""
        if not HT301_AVAILABLE:
            print("⚠ HT-301 library not available - running in dummy mode")
            self.dummy_mode = True
            camera_status['thermal']['connected'] = True
            return True
            
        try:
            print("Connecting to HTI HT-301 thermal camera...")
            # Initialize the thermal camera - CORRECTED USAGE
            self.camera = HT301()
            
            if self.camera.is_opened():
                print(f"✓ Thermal camera connected: {self.camera.get_resolution()}")
                camera_status['thermal']['connected'] = True
                return True
            else:
                print("✗ Failed to open thermal camera")
                print("⚠ Running in dummy mode - generating test thermal pattern")
                self.dummy_mode = True
                camera_status['thermal']['connected'] = True
                return True
                
        except Exception as e:
            print(f"✗ Thermal camera error: {e}")
            print("⚠ Running in dummy mode - generating test thermal pattern")
            self.dummy_mode = True
            camera_status['thermal']['connected'] = True
            return True
    
    def generate_dummy_frame(self):
        """Generate a dummy thermal frame for testing"""
        # Create a gradient pattern that looks like thermal imagery
        frame = np.zeros((288, 384), dtype=np.float32)
        
        # Add some interesting patterns
        x, y = np.meshgrid(np.linspace(0, 2*np.pi, 384), np.linspace(0, 2*np.pi, 288))
        pattern = (np.sin(x + time.time()) * np.cos(y + time.time()) * 127 + 127).astype(np.float32)
        
        # Add a hot spot in the center
        center_y, center_x = 144, 192
        for i in range(288):
            for j in range(384):
                dist = np.sqrt((i - center_y)**2 + (j - center_x)**2)
                if dist < 50:
                    pattern[i, j] = min(255, pattern[i, j] + (50 - dist) * 3)
        
        # Simulate temperature range (20°C to 60°C)
        camera_status['thermal']['max_temp'] = 60.0 + np.random.randn() * 2
        camera_status['thermal']['min_temp'] = 20.0 + np.random.randn() * 2
        
        return pattern
    
    def read_frame(self):
        """Read a frame from the thermal camera"""
        if self.dummy_mode:
            # Generate dummy frame
            frame = self.generate_dummy_frame()
            
            # Update FPS
            self.fps_counter += 1
            if time.time() - self.fps_time >= 1.0:
                camera_status['thermal']['fps'] = self.fps_counter
                self.fps_counter = 0
                self.fps_time = time.time()
            
            # Convert to 8-bit and colorize
            frame_8bit = frame.astype(np.uint8)
            frame_colored = cv2.applyColorMap(frame_8bit, cv2.COLORMAP_JET)
            frame_resized = cv2.resize(frame_colored, (640, 480), interpolation=cv2.INTER_LINEAR)
            
            # Add "DEMO MODE" text
            cv2.putText(frame_resized, "DEMO MODE - No HT-301 Connected", (10, 30), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            
            return frame_resized
            
        if not self.camera or not self.camera.is_opened():
            return None
            
        try:
            # Get thermal frame from real camera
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
            frame_normalized = cv2.normalize(frame, None, 0, 255, cv2.NORM_MINMAX)
            frame_8bit = frame_normalized.astype(np.uint8)
            frame_colored = cv2.applyColorMap(frame_8bit, cv2.COLORMAP_JET)
            frame_resized = cv2.resize(frame_colored, (640, 480), interpolation=cv2.INTER_LINEAR)
            
            return frame_resized
            
        except Exception as e:
            print(f"Error reading thermal frame: {e}")
            return None
    
    def release(self):
        """Release the thermal camera"""
        if self.camera and not self.dummy_mode:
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