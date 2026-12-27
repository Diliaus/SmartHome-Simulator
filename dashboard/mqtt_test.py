
import time
import paho.mqtt.client as mqtt

BROKER = "broker.hivemq.com"
PORT = 1883

BASE_TOPIC = "smarthome/iliya/esp32/7f3a91c2"

COMMAND_TOPIC = BASE_TOPIC + "/command"
STATE_TOPIC = BASE_TOPIC + "/state"


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connected to MQTT Broker!")

        client.subscribe(STATE_TOPIC)
        print("Subscribed to state topic.")

    else:
        print("Connection failed:", reason_code)


def on_message(client, userdata, message):
    state = message.payload.decode()

    print("ESP32 reported LED state:", state)


client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id="SmartHome_Python_7f3a91c2"
)

client.on_connect = on_connect
client.on_message = on_message

print("Connecting to MQTT Broker...")

client.connect(BROKER, PORT, 60)

client.loop_start()

time.sleep(2)

print("\nSmart Home Controller")
print("Commands: ON / OFF / EXIT")

try:
    while True:
        command = input("\nEnter command: ").strip().upper()

        if command == "EXIT":
            break

        if command not in ["ON", "OFF"]:
            print("Invalid command!")
            continue

        result = client.publish(COMMAND_TOPIC, command)

        if result.rc == mqtt.MQTT_ERR_SUCCESS:
            print("Command sent:", command)
        else:
            print("Failed to send command.")

        time.sleep(1)

finally:
    client.loop_stop()
    client.disconnect()
    print("Disconnected.")
