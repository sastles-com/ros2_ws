import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2

from picamera2 import Picamera2
from libcamera import controls

import paho.mqtt.client as mqtt
import requests

from time import sleep
import pandas as pd
import json, os, sys


from io import BytesIO
# from PIL import Image
import PIL
import base64
import tempfile

from datetime import datetime 
import time

import pickle



class CameraPublisher(Node):
    # ブローカーが接続に応答した際の呼び出し関数
    def on_connect(self, client, obj, flags, rc):
        self.get_logger().info('Connection Success')

    # ブローカーから切断された際の呼び出し関数
    def on_disconnect(self, client, userdata, rc):
        if rc != 0:
            print("Unexpected disconnection.")

    # ブローカーへの送信を完了した時の呼び出し関数
    def on_publish(self, client, obj, mid):
        # print("mid: " + str(mid)) # midはパブリッシュ要求のID
        pass
    def make_json():
        pass

    def camera_capture(num = 0):
        return img


    def on_mqtt_message(self, client, userdata, msg):
        # 新たに "request_full_image" トピックからのリクエストを処理
        print('---------------------------------', msg.topic)
        if msg.topic == "request_full_image":
            self.get_logger().info("Received full_image request")
            self.publish_full_image()

    def publish_full_image(self):
        # フルサイズ画像を取得して publish
        # frame = self.picam2.capture_array()


        # フルサイズなのでリサイズせずに処理
        input_image = cv2.cvtColor(self.frame, cv2.COLOR_BGRA2BGR)
        # input_image = cv2.cvtColor(input_image, cv2.COLOR_BGR2RGB)        
        input_image = cv2.undistort(input_image, self.cameraMatrix, self.dist, None)

        # 画像をJPGとして保存
        cv2.imwrite("image.jpg", input_image)
        
        # 保存した画像ファイルを読み込む
        with open("image.jpg", "rb") as image_file:
            img_byte = image_file.read()
            img_base64 = base64.b64encode(img_byte)
            img_str = img_base64.decode('utf-8')
        
        
        
        height, width, channels = input_image.shape[:3]
        print("height, width, channels", height, width, channels)
        
        tm = datetime.now().strftime('%Y%m%d_%H%M%S')
        obj = {
            "time": tm,
            "name": "full",
            "width": width,
            "height": height,
            "image": img_str
        }
        
        json_data = json.dumps(obj)
        
        # # MQTTv5が利用可能であれば、プロパティを設定して送信
        # if self.use_mqtt_v5:
        #     self.client.publish("full_image", json_data, qos=self.QOS, retain=False, properties=self.mqtt_props)
        # else:
        #     self.client.publish("full_image", json_data, qos=self.QOS, retain=False)
        
        self.client.publish("full_image", json_data, qos=1, retain=True)
        self.get_logger().info("Published full-size image from saved file")

    # サブスクライブ完了コールバックを追加
    def on_subscribe(self, client, userdata, mid, granted_qos):
        self.get_logger().info('Subscription confirmed')
        self.subscription_completed = True

    def __init__(self):
        super().__init__('camera_publisher')
        self.publisher_ = self.create_publisher(Image, 'camera/image_raw', 10)
        self.timer = self.create_timer(0.01, self.timer_callback)  # 10 Hzで配信

        with open('./calib_files/calibration.pkl', 'rb') as f:
            self.cameraMatrix, self.dist = pickle.load(f)

        # --- VideoCapture の初期化 ---
        self.declare_parameter('video_file', 'dummy.mp4')
        self.declare_parameter('loop', True)
        video_file = self.get_parameter('video_file').get_parameter_value().string_value
        self.loop = self.get_parameter('loop').get_parameter_value().bool_value
        self.get_logger().info(f"Video file: {video_file}, loop: {self.loop}")
        self.cap = cv2.VideoCapture(video_file)
        if not self.cap.isOpened():
            print(f"Error: {video_file}が読み込めません。")
            sys.exit(1)

        ret, frame = self.cap.read()
        # self.picam2 = Picamera2()
        # self.picam2.configure(self.picam2.create_preview_configuration(main={"format": 'XRGB8888', "size": (2304, 1296)}))
        # self.picam2.start()
        # self.picam2.set_controls({"AfMode": controls.AfModeEnum.Continuous})

        # frame = self.picam2.capture_array()
        self.h  = frame.shape[0]
        self.w  = frame.shape[1]
        self.ch = frame.shape[2]
        print("-------------------", self.h, self.w, self.ch )

        self.bridge = CvBridge()

        self.count = 0


        with open('config.json') as f:
            config = json.load(f)
        
        # self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
        # clean_session を True に設定してクライアントを生成
        self.client = mqtt.Client(client_id="camera_publisher", clean_session=True)

        self.client.max_inflight_messages_set(1)
        self.client.max_queued_messages_set(1)

        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_publish = self.on_publish
        # 追加: on_message の設定
        self.client.on_message = self.on_mqtt_message

        # サブスクリプション完了フラグを追加
        self.subscription_completed = False
        
        # コールバックに on_subscribe を追加
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_publish = self.on_publish
        self.client.on_message = self.on_mqtt_message
        self.client.on_subscribe = self.on_subscribe  # 追加

        self.scale = config['camera']['scale']

        self.send_json = {}
        url = str(config['RestAPI']['host'])
        port = config['RestAPI']['port']
        url_port = "http://" + url + ':' + str(port)

        BROKER_IP_ADDR = config['mqtt']['host']
        PORT = int(config['mqtt']['port'])
        MAX_SECOND_CONECT = 60

        connected = False
        while not connected:
            try:
                self.client.connect(BROKER_IP_ADDR, PORT, MAX_SECOND_CONECT)
                connected = True
            except Exception as e:
                self.get_logger().error(f"MQTT connection error: {e}. Retrying in 5 seconds...")
                sleep(5)

        self.TOPIC = "image"
        self.QOS = 0

        # 追加: "request_full_image"トピックをsubscribe
        self.client.subscribe("request_full_image", qos=self.QOS)
        # 追加: MQTTループを開始
        self.client.loop_start()

        # サブスクリプションが完了するまで待つ
        timeout = 10  # 10秒のタイムアウト
        start_time = time.time()
        while not self.subscription_completed:
            if time.time() - start_time > timeout:
                self.get_logger().warning("Subscription wait timed out")
                break
            sleep(0.1)
        
        self.get_logger().info("MQTT setup completed")

    def timer_callback(self):
        # ret, frame = self.cap.read()
        # frame = self.picam2.capture_array()

        ret, self.frame = self.cap.read()
        if not ret:
            if self.loop:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, self.frame = self.cap.read()
            else:
                self.get_logger().info("Video ended. Shutting down.")
                rclpy.shutdown()
                return


        # BGRA (8UC4) ?? BGR (8UC3) ???
        input_image = cv2.cvtColor(self.frame, cv2.COLOR_BGRA2BGR)
        # input_image = cv2.cvtColor(input_image, cv2.COLOR_BGR2RGB)    
        input_image = cv2.undistort(input_image, self.cameraMatrix, self.dist, None)


        # OpenCV画像をROSのImageメッセージに変換
        msg = self.bridge.cv2_to_imgmsg(input_image, encoding='bgr8')
        self.publisher_.publish(msg)
        # -----------------------------------------------------        # ret, frame = self.cap.read()
        # self.get_logger().info('Publishing image')        frame = self.picam2.capture_array()

        # cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        # image = cv2.resize(cv_image, (int(self.w*self.scale), int(self.h*self.scale)))


        image = cv2.resize(input_image, (int(self.w*self.scale), int(self.h*self.scale)))
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        # img = Image.fromarray(image)
        img = PIL.Image.fromarray(image)
        # self.get_logger().info(f'Publishing image: {image.shape}')

        bufferd = BytesIO()
        img.save(bufferd, format='PNG')
        # img.save(bufferd, format='JPEG')
        img_byte = bufferd.getvalue()
        img_base64 = base64.b64encode(img_byte)
        img_str = img_base64.decode('utf-8')

        tm = datetime.now().strftime('%Y%m%d_%H%M%S')
        obj = {
            "time": tm,
            "name": "whole",
            "width": int(self.w*self.scale),
            "height": int(self.h*self.scale),
            "image": img_str
        }
        json_data = json.dumps(obj)
        # print(self.TOPIC)
        # print(json_data)
        # json_data = json.dumps(obj).encode('utf-8')
        # self.client.publish(self.TOPIC, json.dumps(json_data, ensure_ascii=False, indent=2), qos=self.QOS, retain=True) # メッセージ送信
        # self.client.publish("image", json.dumps(json_data, ensure_ascii=False, indent=2), qos=self.QOS, retain=True) # メッセージ送信
        # self.client.publish(self.TOPIC, json.dumps(json_data, ensure_ascii=False, indent=2), qos=self.QOS, retain=False) # メッセージ送信

        payload_obj = {"time": tm, "name": "whole", "width": int(self.w*self.scale), "height": int(self.h*self.scale), "image": img_str}
        message = json.dumps(payload_obj, ensure_ascii=False, separators=(',', ':'))
        self.client.publish("image", message, qos=self.QOS, retain=True)






def main(args=None):
    rclpy.init(args=args)
    camera_publisher = CameraPublisher()
    rclpy.spin(camera_publisher)
    camera_publisher.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
