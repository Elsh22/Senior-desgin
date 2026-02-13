from pymavlink import mavutil

# Connect to Pixhawk
master = mavutil.mavlink_connection('/dev/ttyACM1', baud=57600)

# Wait for heartbeat
print("Waiting for heartbeat...")
master.wait_heartbeat()
print("Heartbeat received!")

# Request GPS data stream
master.mav.request_data_stream_send(
    master.target_system,
    master.target_component,
    mavutil.mavlink.MAV_DATA_STREAM_POSITION,
    4,  # Hz
    1   # Enable
)

# Read GPS messages
while True:
    msg = master.recv_match(type='GPS_RAW_INT', blocking=True, timeout=3)
    if msg:
        print(f"GPS Fix: {msg.fix_type}")
        print(f"Sats: {msg.satellites_visible}")
        print(f"Lat: {msg.lat/1e7}, Lon: {msg.lon/1e7}")
        print(f"Alt: {msg.alt/1000}m")
        print("---")