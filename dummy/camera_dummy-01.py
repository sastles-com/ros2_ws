# import rclpy
# from rclpy.node import Node
# # from sensor_msgs.msg import Image
# from cv_bridge import CvBridge
import cv2

# from picamera2 import Picamera2
# from libcamera import controls

import paho.mqtt.client as mqtt
# import requests

from time import sleep
import pandas as pd
import json, os, sys


from io import BytesIO
# from PIL import Image
import PIL
import base64
import tempfile

from datetime import datetime 

from PIL import Image   # 追加


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
_w = 0
_h = 0
_ch = 0
_scale = 0
_send_json = {}
_QOS = 0


with open('config.json') as f:
    config = json.load(f)






# ブローカーが接続に応答した際の呼び出し関数
def on_connect(client, userdata, flags, rc):
    print('Connection Success')
    pass

# ブローカーから切断された際の呼び出し関数
def on_disconnect(client, userdata, rc):
    if rc != 0:
        print("Unexpected disconnection.")

# ブローカーへの送信を完了した時の呼び出し関数
def on_publish(client, userdata, mid):
    # print("mid: " + str(mid)) # midはパブリッシュ要求のID
    #print("Published")
    pass

# メッセージ受信時のコールバック
def on_mqtt_message(client, userdata, msg):
    # 新たに "request_full_image" トピックからのリクエストを処理
    if msg.topic == "request_full_image":
        print("Received full_image request")
        publish_full_image()


def make_json():
    pass

# def camera_capture(num = 0):
#     return img


def publish_full_image():  # selfパラメータを削除
    # フルサイズ画像を取得して publish
    # frame = _picam2.capture_array()
    frame = cv2.imread("image.jpg")
    # フルサイズなのでリサイズせずに処理
    input_image = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
    input_image = cv2.cvtColor(input_image, cv2.COLOR_BGR2RGB)
    img = PIL.Image.fromarray(input_image)

    bufferd = BytesIO()
    img.save(bufferd, format='PNG')
    img_byte = bufferd.getvalue()
    img_base64 = base64.b64encode(img_byte)
    img_str = img_base64.decode('utf-8')

    tm = datetime.now().strftime('%Y%m%d_%H%M%S')
    obj = {
        "time": tm,
        "name": "whole",
        "width": _w,  # フル解像度
        "height": _h,
        "image": img_str
    }
    json_data = json.dumps(obj)
    client.publish("full_image", json.dumps(json_data, ensure_ascii=False, indent=2), qos=_QOS, retain=True)
    print("Published full-size image")




def init():
    
    # _picam2 = Picamera2()
    # _picam2.configure(_picam2.create_preview_configuration(main={"format": 'XRGB8888', "size": (2304, 1296)}))
    # _picam2.start()
    # _picam2.set_controls({"AfMode": controls.AfModeEnum.Continuous})

    # frame = _picam2.capture_array()
    frame = cv2.imread("image.jpg")
    _h  = frame.shape[0]
    _w  = frame.shape[1]
    _ch = frame.shape[2]
    print("-------------------", _h, _w, _ch )

    # _bridge = CvBridge()

    with open('config.json') as f:
        config = json.load(f)
    
    # client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_publish = on_publish
    # 追加: on_message の設定
    client.on_message = on_mqtt_message




    _scale = config['camera']['scale']

    _send_json = {}
    # url = str(config['RestAPI']['host'])
    # port = config['RestAPI']['port']
    # url_port = "http://" + url + ':' + str(port)

    BROKER_IP_ADDR = config['mqtt']['host']
    PORT = int(config['mqtt']['port'])
    MAX_SECOND_CONECT = 60

    connected = False
    while not connected:
        try:
            client.connect(BROKER_IP_ADDR, PORT, MAX_SECOND_CONECT)
            connected = True
        except Exception as e:
            print(f"MQTT connection error: {e}. Retrying in 5 seconds...")
            sleep(5)

    _TOPIC = 'image'
    _QOS = 0



# --- VideoCapture の初期化 ---
cap = cv2.VideoCapture("dummy.mp4")
if not cap.isOpened():
    print("Error: dummy.mp4が読み込めません。")
    sys.exit(1)

# MQTTクライアント設定
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_publish = on_publish
client.on_message = on_mqtt_message
BROKER_IP_ADDR = config['mqtt']['host']
PORT = int(config['mqtt']['port'])
while True:
    try:
        client.connect(BROKER_IP_ADDR, PORT, 60)
        break
    except Exception as e:
        print(f"MQTT connection error: {e}. Retrying in 5 seconds...")
        sleep(1)
client.subscribe("request_full_image", qos=_QOS)
client.loop_start()

def timer_callback():
    ret, frame = cap.read()
    if not ret:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = cap.read()
    # 画像サイズ取得、スケールはconfigから
    scale = config['camera']['scale']
    (h, w) = frame.shape[0:2]
    resized = cv2.resize(frame, (int(w*scale), int(h*scale)))
    # BGR→RGB変換
    image_rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(image_rgb)
    bufferd = BytesIO()
    img.save(bufferd, format='PNG')
    img_str = base64.b64encode(bufferd.getvalue()).decode('utf-8')
    tm = datetime.now().strftime('%Y%m%d_%H%M%S')
    payload_obj = {"time": tm, "name": "whole", "width": int(w*scale), "height": int(h*scale), "image": img_str}
    message = json.dumps(payload_obj, ensure_ascii=False, separators=(',', ':'))
    client.publish("image", message, qos=_QOS, retain=True)
    print("Published image frame.")

def main(args=None):
    init()

    while True:
        timer_callback()
        sleep(0.1)



if __name__ == '__main__':
    main()
