# ROS2関連のインポートを有効化
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2

# 既存のインポート
import paho.mqtt.client as mqtt
from time import sleep
import pandas as pd
import json, os, sys
from io import BytesIO
import PIL
import base64
import tempfile
from datetime import datetime 
from PIL import Image as PILImage   # ROS2のImageと名前衝突を避ける

# ROS2パブリッシャーノードクラス
class CameraPublisherNode(Node):
    def __init__(self):
        super().__init__('camera_publisher')
        # ROS2パブリッシャーの設定
        self.publisher = self.create_publisher(
            Image,
            'camera/image_raw',  # ROSで標準的なカメラトピック名
            10)
        self.bridge = CvBridge()
        self.get_logger().info('ROS2 カメラパブリッシャーが初期化されました')
    
    def publish_image(self, frame):
        try:
            # OpenCV画像をROS2メッセージに変換
            ros_image = self.bridge.cv2_to_imgmsg(frame, encoding="bgr8")
            ros_image.header.stamp = self.get_clock().now().to_msg()
            ros_image.header.frame_id = "camera_frame"
            
            # ROS2トピックにパブリッシュ
            self.publisher.publish(ros_image)
            self.get_logger().debug('ROS2に画像をパブリッシュしました')
            return True
        except Exception as e:
            self.get_logger().error(f'ROS2パブリッシュエラー: {e}')
            return False

# グローバル変数
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
_w = 0
_h = 0
_ch = 0
_scale = 0
_send_json = {}
_QOS = 0
ros_node = None  # ROS2ノード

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
    pass

# メッセージ受信時のコールバック
def on_mqtt_message(client, userdata, msg):
    # "request_full_image"トピックからのリクエストを処理
    if msg.topic == "request_full_image":
        print("Received full_image request")
        publish_full_image()

def make_json():
    pass

def publish_full_image():
    # フルサイズ画像を取得して publish
    frame = cv2.imread("image.jpg")
    
    # フルサイズなのでリサイズせずに処理
    input_image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = PILImage.fromarray(input_image)

    bufferd = BytesIO()
    img.save(bufferd, format='PNG')
    img_byte = bufferd.getvalue()
    img_base64 = base64.b64encode(img_byte)
    img_str = img_base64.decode('utf-8')

    tm = datetime.now().strftime('%Y%m%d_%H%M%S')
    obj = {
        "time": tm,
        "name": "whole",
        "width": frame.shape[1],  # 正確な幅
        "height": frame.shape[0],  # 正確な高さ
        "image": img_str
    }
    json_data = json.dumps(obj)
    client.publish("full_image", json_data, qos=_QOS, retain=True)
    print("Published full-size image")

    # ROS2にも同じ画像をパブリッシュ
    if ros_node:
        ros_node.publish_image(frame)
        print("Published full-size image to ROS2")

def init():
    global _w, _h, _ch, _scale, _send_json, _QOS, ros_node
    
    # ROS2の初期化
    rclpy.init(args=None)
    ros_node = CameraPublisherNode()
    print("ROS2ノードが初期化されました")
    
    # 画像サイズの取得
    frame = cv2.imread("image.jpg")
    _h = frame.shape[0]
    _w = frame.shape[1]
    _ch = frame.shape[2]
    print(f"画像サイズ: {_w}x{_h}x{_ch}")

    # MQTT設定
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_publish = on_publish
    client.on_message = on_mqtt_message

    _scale = config['camera']['scale']

    # MQTT接続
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
    client.subscribe("request_full_image", qos=_QOS)
    client.loop_start()

# タイマーコールバック関数
def timer_callback():
    global ros_node
    
    # ビデオフレームの取得
    ret, frame = cap.read()
    if not ret:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = cap.read()
    
    # 画像サイズ取得、スケールはconfigから
    scale = config['camera']['scale']
    (h, w) = frame.shape[0:2]
    resized = cv2.resize(frame, (int(w*scale), int(h*scale)))
    
    # MQTT用の処理: BGR→RGB変換
    image_rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    img = PILImage.fromarray(image_rgb)
    bufferd = BytesIO()
    img.save(bufferd, format='PNG')
    img_str = base64.b64encode(bufferd.getvalue()).decode('utf-8')
    tm = datetime.now().strftime('%Y%m%d_%H%M%S')
    payload_obj = {"time": tm, "name": "whole", "width": int(w*scale), "height": int(h*scale), "image": img_str}
    message = json.dumps(payload_obj, ensure_ascii=False, separators=(',', ':'))
    client.publish("image", message, qos=_QOS, retain=True)
    print("Published image frame via MQTT")
    
    # ROS2にも画像をパブリッシュ（リサイズ前の元画像）
    if ros_node:
        ros_node.publish_image(frame)  # 元の解像度で送信
        # print("Published image frame to ROS2")

def main(args=None):
    global ros_node
    
    # 初期化
    init()
    
    try:
        while True:
            # ROS2メッセージを処理
            if ros_node:
                rclpy.spin_once(ros_node, timeout_sec=0.01)
            
            # MQTT送信とROS2パブリッシュ
            timer_callback()
            sleep(0.1)  # 10Hz程度
    except KeyboardInterrupt:
        print("プログラムを終了します...")
    except Exception as e:
        print(f"エラーが発生しました: {e}")
    finally:
        # クリーンアップ
        if ros_node:
            ros_node.destroy_node()
        rclpy.shutdown()
        client.loop_stop()
        client.disconnect()
        cap.release()
        print("終了処理が完了しました")

if __name__ == '__main__':
    # VideoCapture初期化はmain関数の外で
    cap = cv2.VideoCapture("dummy.mp4")
    if not cap.isOpened():
        print("Error: dummy.mp4が読み込めません。")
        sys.exit(1)
        
    main()
