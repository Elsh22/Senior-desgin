from pymavlink import mavutil
import time

# Connect to Pixhawk via USB
print("Connecting to Pixhawk...")
master = mavutil.mavlink_connection('/dev/ttyACM1', baud=57600)
master.wait_heartbeat()
print("Connected! System ID:", master.target_system)

# Wait for gyros to settle
print("Waiting for gyros to settle (30 seconds)...")
time.sleep(30)

# Now try to arm
print("Arming motors...")
master.arducopter_arm()
master.motors_armed_wait()
print("ARMED - Motors will spin!")

# Spin motors at 50% throttle for 3 seconds
print("Spinning motors at 50% throttle...")
master.mav.rc_channels_override_send(
    master.target_system,
    master.target_component,
    0, 0, 1500, 0, 0, 0, 0, 0)

time.sleep(3)

# Stop and disarm
print("Stopping motors...")
master.mav.rc_channels_override_send(
    master.target_system,
    master.target_component,
    0, 0, 1000, 0, 0, 0, 0, 0)

time.sleep(0.5)
master.arducopter_disarm()
print("Disarmed!")