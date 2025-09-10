import cv2
import paho.mqtt.client as mqtt
import json
import sys
from datetime import datetime
from time import sleep
import random  # 追加: 乱数モジュールのインポート

measuring = False

# config.jsonの読み込み
try:
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.json"
    with open(config_path) as f:
        config = json.load(f)
    print(f'Loaded config from {config_path}')

# vehicle.jsonの読み込み
    with open('vehicle.json') as f:
        data_json = json.load(f)
        # data_json = data_json["data"]
    print('Loaded vehicle config')

# カメラ設定の取得
    camera_config = config.get('camera', {})
    w = camera_config.get('width', 640)
    h = camera_config.get('height', 480)
    scale = float(camera_config.get('scale', 1.0))

except Exception as e:
    print(f'Configuration error: {e}')
    raise








def on_connect(client, obj, flags, rc):
    """MQTT接続時のコールバック"""
    if rc == 0:
        print(f'Connected to MQTT broker at {BROKER_IP_ADDR}')
        client.subscribe("response/start", qos=QOS)
    else:
        print(f'MQTT connection failed with code {rc}')

def on_message(self, client, userdata, msg):
    """MQTTメッセージ受信時のコールバック"""
    try:
        if msg.topic == "response/start":
            payload = json.loads(msg.payload.decode())
            new_state = bool(payload.get("value", False))
            # new_state = bool(payload.get("ve", False))
            
            if new_state != measuring:
                _handle_measurement_state_change(new_state)
        pass
    except Exception as e:
        print(f'MQTT message error: {e}')

def on_publish(client, obj, mid):
    """MQTT公開時のコールバック"""
    pass



def publish_topic(topic, message):
    """検出結果のMQTT配信"""
    try:
        client.publish(
            topic,
            json.dumps(message, ensure_ascii=False, indent=2),
            qos=QOS,
            retain=True
        )
        sleep(0.01)
        
    except Exception as e:
        print(f"Error publishing results for: {e}")




"""MQTT通信の設定"""
try:
    mqtt_config = config.get('mqtt', {})
    BROKER_IP_ADDR = mqtt_config.get('host', 'localhost')
    PORT = int(mqtt_config.get('port', 1883))
    QOS = 0
    TOPIC = 'data'

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
    client.on_connect = on_connect
    client.on_publish = on_publish
    client.on_message = on_message

    connected = False
    while not connected:
        try:
            client.connect(BROKER_IP_ADDR, PORT, 60)
            connected = True
        except Exception as e:
            print(f"MQTT connection error: {e}. Retrying in 5 seconds...")
            sleep(5)

    client.subscribe("response/start", qos=QOS)
    client.loop_start()
except Exception as e:
    print(f'MQTT setup error: {e}')
    raise

state_flg = False
import time
last_toggle = time.time()

while True:
    current_time = time.time()
    if current_time - last_toggle >= 3:
        state_flg = not state_flg
        print(f"state_flg is now {state_flg}")
        last_toggle = current_time

    if state_flg:
        print('state_flg is True')
        # print(data_json)
        for parts in data_json['icon']:
            result = True if random.random() < 0.1 else False  # 10%の確率でTrueに設定
            message = {
                "time": datetime.now().strftime('%Y%m%d_%H%M%S'),
                "name": parts['name'],
                "type": parts['type'],
                "data": result
            }
            print(message)
            publish_topic(TOPIC, message)
    else:
        print('state_flg is False')
        message = {
            "time": datetime.now().strftime('%Y%m%d_%H%M%S'),
            "name": "no_connect_icon",
            "type": "bool",
            "data": False
        }
        publish_topic(TOPIC, message)
    time.sleep(0.1)  # 1秒待機


