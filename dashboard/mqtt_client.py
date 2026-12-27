import json
import random
import threading
import time
from collections import deque
from datetime import datetime

import paho.mqtt.client as mqtt

BROKER, PORT = "broker.hivemq.com", 1883
BASE = "smarthome/iliya/esp32/7f3a91c2/"


class HomeClient:
    """Receives ESP32 messages in a background thread and keeps the latest data."""

    def __init__(self):
        self.lock = threading.Lock()
        self.connected = False
        self.availability = "offline"
        self.state = {}
        self.telemetry = {}
        self.last_seen = 0.0
        self.history = deque(maxlen=900)  # about 30 minutes
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
        self.client.connect_async(BROKER, PORT, keepalive=30)
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            return
        self.connected = True
        for name in ("state", "telemetry", "availability"):
            client.subscribe(BASE + name)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected = False

    def _on_message(self, client, userdata, msg):
        name = msg.topic.removeprefix(BASE)
        text = msg.payload.decode(errors="replace")
        if name == "availability":
            self.availability = text
            return
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return
        if not isinstance(data, dict):
            return
        with self.lock:
            if name == "state":
                self.state = data
            elif name == "telemetry":
                self.telemetry = data
                self.last_seen = time.time()
                self.history.append({"time": datetime.now(), **data})

    def snapshot(self):
        with self.lock:
            return dict(self.state), dict(self.telemetry), list(self.history)

    def esp_online(self):
        fresh = time.time() - self.last_seen < 8
        return self.connected and self.availability == "online" and fresh

    def send(self, **command):
        command["id"] = random.randint(1, 2_000_000_000)
        self.client.publish(BASE + "command", json.dumps(command), qos=1)
        return command["id"]
