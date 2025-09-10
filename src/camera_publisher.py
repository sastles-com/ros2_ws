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
import numpy as np
from collections import deque



class CameraPublisher(Node):
    # ブローカーが接続に応答した際の呼び出し関数
    def on_connect(self, client, obj, flags, rc):
        self.get_logger().info('Connection Success')
        # responseトピックとrequest_full_imageトピックをsubscribe
        client.subscribe("response", qos=0)
        client.subscribe("request_full_image", qos=self.QOS)
        client.subscribe("video_recording", qos=self.QOS)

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
        print('---------------------------------', msg.topic)
        if msg.topic == "request_full_image":
            self.get_logger().info("Received full_image request")
            self.publish_full_image()
        elif msg.topic == "video_recording":
            try:
                command = int(msg.payload.decode("utf-8"))
                if command == 1:
                    self.get_logger().info("Received video recording start command")
                    self.start_video_recording()
                elif command == 0:
                    self.get_logger().info("Received video recording stop command")
                    self.stop_video_recording()
                else:
                    self.get_logger().warning(f"Invalid video recording command: {command}")
            except Exception as e:
                self.get_logger().error(f"Error processing video_recording message: {e}")
        elif msg.topic == "response":
            try:
                data = json.loads(msg.payload.decode("utf-8"))
                if data.get("reset") == True:
                    self.get_logger().info("Reset signal received. Reloading configuration...")
                    self.reload_configuration()
            except Exception as e:
                self.get_logger().error(f"Error processing MQTT message: {e}")
    
    def reload_configuration(self):
        """設定ファイルを再読み込みして初期化を実行"""
        try:
            # config.jsonの再読み込み
            with open('config.json') as f:
                config = json.load(f)
            self.get_logger().info("Reloaded config.json")
            
            # カメラ設定の更新
            self.scale = config['camera']['scale']
            buffer_seconds = config['camera'].get('buffer_seconds', 15)
            new_maxlen = int(buffer_seconds * self.video_fps)
            if self.circular_buffer.maxlen != new_maxlen:
                self.circular_buffer = deque(maxlen=new_maxlen)
                self.get_logger().info(f"Ring buffer resized: {buffer_seconds}s ({new_maxlen} frames)")
            
            # REST API設定の更新
            url = str(config['RestAPI']['host'])
            port = config['RestAPI']['port']
            url_port = "http://" + url + ':' + str(port)
            
            # MQTT設定の更新
            BROKER_IP_ADDR = config['mqtt']['host']
            PORT = int(config['mqtt']['port'])
            MAX_SECOND_CONECT = 60
            
            # vehicle.jsonの読み込み（icon、ocr情報含む）
            try:
                with open('vehicle.json') as f:
                    vehicle_data = json.load(f)
                self.get_logger().info("Reloaded vehicle.json with icon and OCR data")
                
                # アイコンとOCRの情報をログ出力
                if 'icon' in vehicle_data:
                    self.get_logger().info(f"Found {len(vehicle_data['icon'])} icons")
                if 'ocr' in vehicle_data:
                    self.get_logger().info(f"Found {len(vehicle_data['ocr'])} OCR regions")
                if 'meter' in vehicle_data:
                    self.get_logger().info(f"Found {len(vehicle_data['meter'])} meters")
                    
            except Exception as e:
                self.get_logger().warning(f"Failed to load vehicle.json: {e}")
            
            # 必要に応じてMQTT接続を再接続
            # (現在の実装では接続は維持したまま設定のみ更新)
            
            self.get_logger().info("Configuration reload completed successfully")
            
        except Exception as e:
            self.get_logger().error(f"Error reloading configuration: {e}")
    
    def start_video_recording(self):
        """動画録画を開始（リングバッファの過去フレームを先頭に付加）"""
        if self.is_recording:
            self.get_logger().warning("Video recording is already in progress")
            return

        try:
            # 撮影開始時刻のフォルダを作成して保存
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            save_dir = os.path.join("movie", timestamp)
            os.makedirs(save_dir, exist_ok=True)
            self.video_filename = os.path.join(save_dir, "recording.mp4")

            # VideoWriterを初期化
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.video_writer = cv2.VideoWriter(
                self.video_filename,
                fourcc,
                self.video_fps,
                (self.w, self.h)
            )

            self.frame_count = 0

            if not self.video_writer.isOpened():
                self.get_logger().error("Failed to open video writer")
                return

            # リングバッファの過去フレームを先頭に書き出す
            buffered = list(self.circular_buffer)
            self.get_logger().info(f"Writing {len(buffered)} buffered frames from ring buffer")
            for jpeg_bytes in buffered:
                frame = cv2.imdecode(np.frombuffer(jpeg_bytes, np.uint8), cv2.IMREAD_COLOR)
                if frame is not None:
                    self.video_writer.write(frame)

            self.is_recording = True
            self.get_logger().info(f"Started video recording: {self.video_filename}")

            # 録画開始の応答をMQTTで送信
            response = {
                "status": "recording_started",
                "filename": self.video_filename,
                "timestamp": timestamp
            }
            self.client.publish("video_recording_status", json.dumps(response), qos=1)

        except Exception as e:
            self.get_logger().error(f"Error starting video recording: {e}")
    
    def stop_video_recording(self):
        """動画録画を停止"""
        if not self.is_recording:
            self.get_logger().warning("No video recording in progress")
            return
        
        try:
            self.is_recording = False
            
            if self.video_writer is not None:
                self.video_writer.release()
                self.video_writer = None
            
            self.get_logger().info(f"Stopped video recording: {self.video_filename}")
            
            # 録画停止の応答をMQTTで送信
            response = {
                "status": "recording_stopped",
                "filename": self.video_filename,
                "timestamp": datetime.now().strftime('%Y%m%d_%H%M%S')
            }
            self.client.publish("video_recording_status", json.dumps(response), qos=1)
            
        except Exception as e:
            self.get_logger().error(f"Error stopping video recording: {e}")
            # エラーが発生してもプログラムを続行
            self.is_recording = False
            if self.video_writer is not None:
                try:
                    self.video_writer.release()
                except:
                    pass
                self.video_writer = None

    def publish_full_image(self):
        # フルサイズ画像を取得して publish
        print("publish_full_image")
        # frame = self.picam2.capture_array()
        # # フルサイズなのでリサイズせずに処理
        # input_image = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        # input_image = cv2.cvtColor(input_image, cv2.COLOR_BGR2RGB)        
        # input_image = cv2.undistort(input_image, self.cameraMatrix, self.dist, None)

        # # 画像をJPGとして保存
        # cv2.imwrite("image.jpg", input_image)
        
        # # 保存した画像ファイルを読み込む
        # with open("image.jpg", "rb") as image_file:
        #     img_byte = image_file.read()
        #     img_base64 = base64.b64encode(img_byte)
        #     img_str = img_base64.decode('utf-8')
        
        
        
        # height, width, channels = input_image.shape[:3]
        # print("height, width, channels", height, width, channels)
        
        # tm = datetime.now().strftime('%Y%m%d_%H%M%S')
        # obj = {
        #     "time": tm,
        #     "name": "full",
        #     "width": width,
        #     "height": height,
        #     "image": img_str
        # }
        
        # json_data = json.dumps(obj)
        
        # # # MQTTv5が利用可能であれば、プロパティを設定して送信
        # # if self.use_mqtt_v5:
        # #     self.client.publish("full_image", json_data, qos=self.QOS, retain=False, properties=self.mqtt_props)
        # # else:
        # #     self.client.publish("full_image", json_data, qos=self.QOS, retain=False)
        
        # self.client.publish("full_image", json_data, qos=1, retain=True)
        # self.get_logger().info("Published full-size image from saved file")

    # サブスクライブ完了コールバックを追加
    def on_subscribe(self, client, userdata, mid, granted_qos):
        self.get_logger().info('Subscription confirmed')
        self.subscription_completed = True

    def __init__(self):
        super().__init__('camera_publisher')
        self.publisher_ = self.create_publisher(Image, 'camera/image_raw', 10)
        self.timer = self.create_timer(0.1, self.timer_callback)
        
        with open('./calib_files/calibration.pkl', 'rb') as f:
            self.cameraMatrix, self.dist = pickle.load(f)


        self.picam2 = Picamera2()
        self.picam2.configure(self.picam2.create_preview_configuration(main={"format": 'XRGB8888', "size": (2304, 1296)}))
        self.picam2.start()
        self.picam2.set_controls({"AfMode": controls.AfModeEnum.Continuous})

        frame = self.picam2.capture_array()
        self.h  = frame.shape[0]
        self.w  = frame.shape[1]
        self.ch = frame.shape[2]
        print("-------------------", self.h, self.w, self.ch )

        self.bridge = CvBridge()

        self.count = 0
        
        # 動画録画関連の初期化
        self.is_recording = False
        self.video_writer = None
        self.video_filename = None
        self.frame_count = 0
        self.video_fps = 10  # 固定FPS

        # circular_buffer は config.json 読み込み後に初期化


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

        buffer_seconds = config['camera'].get('buffer_seconds', 15)
        self.circular_buffer = deque(maxlen=int(buffer_seconds * self.video_fps))
        self.get_logger().info(f"Ring buffer: {buffer_seconds}s ({self.circular_buffer.maxlen} frames)")

        self.send_json = {}
        url = str(config['RestAPI']['host'])
        port = config['RestAPI']['port']
        url_port = "http://" + url + ':' + str(port)

        BROKER_IP_ADDR = config['mqtt']['host']
        PORT = int(config['mqtt']['port'])
        MAX_SECOND_CONECT = 60

        print(BROKER_IP_ADDR, PORT)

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

        # 追加: "request_full_image"と"response"トピックをsubscribe
        self.client.subscribe("request_full_image", qos=self.QOS)
        self.client.subscribe("response", qos=self.QOS)
        self.client.subscribe("video_recording", qos=self.QOS)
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
        frame = self.picam2.capture_array()
        # BGRA (8UC4) ?? BGR (8UC3) ???
        input_image = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        # input_image = cv2.cvtColor(input_image, cv2.COLOR_BGR2RGB)
    
        # filename = "movie/" + str(self.count).zfill(4) + ".jpg"信
        # # print(filename)
        # self.count = self.count + 1
        # cv2.imwrite(filename, input_image))
        input_image = cv2.undistort(input_image, self.cameraMatrix, self.dist, None)

        # 常時 JPEG 圧縮してリングバッファに蓄積（未録画時も蓄積し続ける）
        _, jpeg = cv2.imencode('.jpg', input_image, [cv2.IMWRITE_JPEG_QUALITY, 90])
        self.circular_buffer.append(jpeg.tobytes())

        # 動画録画中の場合、フレームを保存
        if self.is_recording and self.video_writer is not None:
            self.video_writer.write(input_image)
        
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
        # obj = {
        #     "time": tm,
        #     "name": "whole",
        #     "width": int(self.w*self.scale),
        #     "height": int(self.h*self.scale),
        #     "image": img_str
        # }
        # json_data = json.dumps(obj)
        # print(self.TOPIC)
        # print(json_data)
        # json_data = json.dumps(obj).encode('utf-8')
        # self.client.publish(self.TOPIC, json.dumps(json_data, ensure_ascii=False, indent=2), qos=self.QOS, retain=True) # メッセージ送信
        # self.client.publish("image", json.dumps(json_data, ensure_ascii=False, indent=2), qos=self.QOS, retain=True) # メッセージ送信
        # self.client.publish(self.TOPIC, json.dumps(json_data, ensure_ascii=False, indent=2), qos=self.QOS, retain=False) # メッセージ送信
        # print(img_str[:50])  # デバッグ用に最初の50文字を表示
        # payload_obj = {"time": tm, "name": "whole", "width": int(self.w*self.scale), "height": int(self.h*self.scale), "image": img_str}
        payload_obj = {"time": tm, "name": "whole", "width": int(self.w*self.scale), "height": int(self.h*self.scale), "image": img_str}  # 画像データを短縮して送信
        message = json.dumps(payload_obj, ensure_ascii=False, separators=(',', ':'))
        # self.client.publish("image", message, qos=self.QOS, retain=True)
        self.client.publish("image", message, qos=self.QOS, retain=False)
        # self.client.publish("image", {"test": 0}, qos=self.QOS, retain=True)
        # print(tm)
        # print(message)
        sleep(0.001)




def main(args=None):
    rclpy.init(args=args)
    camera_publisher = CameraPublisher()
    rclpy.spin(camera_publisher)
    camera_publisher.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
