import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2
import paho.mqtt.client as mqtt
import json
import sys
from datetime import datetime
from time import sleep

from Icon import Icon

class IconPublisher(Node):
    """アイコン検出とMQTT通信を行うROSノード"""
    
    def __init__(self):
        super().__init__('icon_subscriber')
        self._initialize_ros()
        self._initialize_variables()
        self._load_configs()
        self._setup_mqtt()

    def _initialize_ros(self):
        """ROS関連の初期化"""
        self.subscription = self.create_subscription(
            Image,
            'camera/image_raw',
            self.listener_callback,
            10)
        self.bridge = CvBridge()

    def _initialize_variables(self):
        """変数の初期化"""
        self.measuring = False
        self.icons = []

    def _load_configs(self):
        """設定ファイルの読み込み"""
        try:
            # config.jsonの読み込み
            config_path = sys.argv[1] if len(sys.argv) > 1 else "config.json"
            with open(config_path) as f:
                self.config = json.load(f)

            self.get_logger().info(f'Loaded config from {config_path}')
            print('config', self.config['mqtt'])

            # vehicle.jsonの読み込みと"data"キーの展開
            with open('vehicle.json') as f:
                data = json.load(f)
                # self.data_json = data["data"]
                self.data_json = data
            

            # カメラ設定の取得
            camera_config = self.config.get('camera', {})
            self.w = camera_config.get('width', 640)
            self.h = camera_config.get('height', 480)
            self.scale = float(camera_config.get('scale', 1.0))

            self.initialize_icons()

        except Exception as e:
            self.get_logger().error(f'Configuration error: {e}')
            raise

    def _setup_mqtt(self):
        """MQTT通信の設定"""
        try:
            mqtt_config = self.config.get('mqtt', {})
            self.BROKER_IP_ADDR = mqtt_config.get('host', 'localhost')
            self.PORT = int(mqtt_config.get('port', 1883))
            self.QOS = 0
            self.TOPIC = 'data'

            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
            self.client.on_connect = self.on_connect
            self.client.on_publish = self.on_publish
            self.client.on_message = self.on_message

            connected = False
            while not connected:
                try:
                    self.client.connect(self.BROKER_IP_ADDR, self.PORT, 60)
                    connected = True
                except Exception as e:
                    self.get_logger().error(f"MQTT connection error: {e}. Retrying in 5 seconds...")
                    sleep(5)

            self.client.subscribe("response/start", qos=self.QOS)
            self.client.subscribe("response", qos=self.QOS)
            self.client.subscribe("vehicle", qos=self.QOS)  # vehicleトピックを追加
            self.client.loop_start()
        except Exception as e:
            self.get_logger().error(f'MQTT setup error: {e}')
            raise

    def initialize_icons(self):
        """アイコン検出器の初期化"""
        try:
            self.icons.clear()
            for category in ["icon"]:
                print(category, '---------------------')
                if category in self.data_json:
                    for obj in self.data_json[category]:
                        print(obj)
                        if obj.get('shape') == 'box':
                            try:
                                icon = Icon()
                                icon.init(
                                    obj,
                                    self.data_json["threshold"],
                                    self.data_json["offset"],
                                    self.data_json.get("gray", True),
                                    self.config['bench']
                                )
                                icon.measuring = self.measuring
                                self.icons.append(icon)
                                print('icons      ', len(self.icons), type(self.icons))
                            except Exception as e:
                                self.get_logger().error(f"Icon initialization error for {obj.get('name')}: {e}")

            self.get_logger().info(f'Initialized {len(self.icons)} icons')

        except Exception as e:
            self.get_logger().error(f"Icons initialization error: {e}")

    def on_connect(self, client, obj, flags, rc):
        """MQTT接続時のコールバック"""
        if rc == 0:
            self.get_logger().info(f'Connected to MQTT broker at {self.BROKER_IP_ADDR}')
            client.subscribe("response/start", qos=self.QOS)
            client.subscribe("response", qos=self.QOS)
            client.subscribe("vehicle", qos=self.QOS)  # vehicleトピックも追加
        else:
            self.get_logger().error(f'MQTT connection failed with code {rc}')

    def on_message(self, client, userdata, msg):
        """MQTTメッセージ受信時のコールバック"""
        try:
            if msg.topic == "response/start":
                payload = json.loads(msg.payload.decode())

                new_state = bool(payload.get("value", False))
                # new_state = bool(payload.get("ve", False))
                print('new_state', payload)
                
                if new_state != self.measuring:
                    self._handle_measurement_state_change(new_state)
            
            elif msg.topic == "response":
                data = json.loads(msg.payload.decode("utf-8"))
                if data.get("reset") == True:
                    self.get_logger().info("Reset signal received. Reloading configuration...")
                    self.reload_configuration()
            
            elif msg.topic == "vehicle":
                self.get_logger().info("Vehicle data received. Reloading vehicle configuration...")
                try:
                    # MQTTで受信したvehicleデータを保存
                    vehicle_data = json.loads(msg.payload.decode("utf-8"))
                    with open('vehicle.json', 'w', encoding='utf-8') as f:
                        json.dump(vehicle_data, f, ensure_ascii=False, indent=2)
                    self.get_logger().info("Saved received vehicle data to vehicle.json")
                    
                    # vehicle.jsonを再読み込みしてアイコン設定を更新
                    self.reload_vehicle_configuration(vehicle_data)
                    
                except Exception as e:
                    self.get_logger().error(f"Error processing vehicle message: {e}")
                    
        except Exception as e:
            self.get_logger().error(f'MQTT message error: {e}')

    def reload_configuration(self):
        """設定ファイルを再読み込みして初期化を実行"""
        try:
            # config.jsonの再読み込み
            config_path = sys.argv[1] if len(sys.argv) > 1 else "config.json"
            with open(config_path) as f:
                self.config = json.load(f)
            self.get_logger().info(f'Reloaded config from {config_path}')

            # vehicle.jsonの再読み込み
            with open('vehicle.json') as f:
                data = json.load(f)
                self.data_json = data
            self.get_logger().info("Reloaded vehicle.json")

            # カメラ設定の更新
            camera_config = self.config.get('camera', {})
            self.w = camera_config.get('width', 640)
            self.h = camera_config.get('height', 480)
            self.scale = float(camera_config.get('scale', 1.0))

            # MQTT設定の更新
            mqtt_config = self.config.get('mqtt', {})
            self.BROKER_IP_ADDR = mqtt_config.get('host', 'localhost')
            self.PORT = int(mqtt_config.get('port', 1883))
            self.TOPIC = 'data'

            # アイコン設定の再初期化
            self.initialize_icons()

            # 計測状態の更新
            for icon in self.icons:
                icon.measuring = self.measuring

            self.get_logger().info("Configuration reload completed successfully")

        except Exception as e:
            self.get_logger().error(f"Error reloading configuration: {e}")

    def reload_vehicle_configuration(self, vehicle_data=None):
        """vehicle.jsonを再読み込みしてアイコン設定を更新"""
        try:
            if vehicle_data is None:
                # ファイルから読み込み
                with open('vehicle.json') as f:
                    vehicle_data = json.load(f)
            
            self.data_json = vehicle_data
            self.get_logger().info("Reloaded vehicle.json for icon configuration")
            
            # アイコン設定の再初期化
            self.initialize_icons()
            
            # 計測状態の更新
            for icon in self.icons:
                icon.measuring = self.measuring
            
            self.get_logger().info("Vehicle configuration reload completed successfully")
            
        except Exception as e:
            self.get_logger().error(f"Error reloading vehicle configuration: {e}")

    def _handle_measurement_state_change(self, new_state):
        """計測状態変更時の処理"""
        self.measuring = new_state
        if self.measuring:
            # sleep(1.0)  # 計測開始時に1秒待つ
            self._load_configs()  # 設定の再読み込み
            self.get_logger().info('Measurement started')
        else:
            self.get_logger().info('Measurement stopped')
        
        # アイコンの計測状態を更新
        for icon in self.icons:
            icon.measuring = self.measuring

    def on_publish(self, client, obj, mid):
        """MQTT公開時のコールバック"""
        pass

    def listener_callback(self, msg):
        """カメラ画像受信時のコールバック"""
        if not self.measuring:
            # for icon in self.icons:
            #     # try:
            tm = datetime.now().strftime('%Y%m%d_%H%M%S')      
            #     icon.isDetect = False              
            #     # 結果の送信
            #     self._publish_detection_result(icon, tm)
            message = {
                "time": tm,
                "name": "no_connect_icon",
                "type": "bool",
                "data": False
            }
            
            self.client.publish(
                self.TOPIC,
                json.dumps(message, ensure_ascii=False, indent=2),
                qos=self.QOS,
                retain=True
            )
            sleep(1.0)


            return

        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            self._process_frame(frame)
        except Exception as e:
            self.get_logger().error(f"Frame processing error: {e}")

    def _process_frame(self, frame):
        """フレーム処理"""
        print('connect_icon', self.icons)

        for icon in self.icons:
            try:
                tm = datetime.now().strftime('%Y%m%d_%H%M%S')
                # print('_process_frame', frame.shape)
                # print(icon.area_top_left, icon.area_bottom_right)
                
                # 検出領域の切り出し
                roi = frame[icon.area_top_left[1]:icon.area_bottom_right[1], 
                          icon.area_top_left[0]:icon.area_bottom_right[0]]
                # デバッグ用に保存
                cv2.imwrite(f"_current_{icon.name}.jpg", roi)
                
                # 検出処理
                is_detected = icon.detect(roi)
                
                # 結果の送信
                self._publish_detection_result(icon, tm)
                
            except Exception as e:
                self.get_logger().error(f"Error processing icon {icon.name}: {e}")

    def _publish_detection_result(self, icon, timestamp):
        """検出結果のMQTT配信"""
        try:
            message = {
                "time": timestamp,
                "name": icon.name,
                "type": icon.type,
                "data": icon.isDetect
            }
            
            self.client.publish(
                self.TOPIC,
                json.dumps(message, ensure_ascii=False, indent=2),
                qos=self.QOS,
                retain=True
            )
            sleep(0.01)
            
        except Exception as e:
            self.get_logger().error(f"Error publishing results for {icon.name}: {e}")

    def __del__(self):
        """終了処理"""
        if hasattr(self, 'client'):
            self.client.loop_stop()
            self.client.disconnect()

def main(args=None):
    """メイン関数"""
    rclpy.init(args=args)
    try:
        icon_publisher = IconPublisher()
        rclpy.spin(icon_publisher)
    except KeyboardInterrupt:
        pass
    finally:
        if 'icon_publisher' in locals():
            icon_publisher.destroy_node()
        rclpy.shutdown()
        cv2.destroy_all_windows()

if __name__ == '__main__':
    main()