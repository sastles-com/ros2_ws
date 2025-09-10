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

from Meter import Meter

class MeterPublisher(Node):
    """メーター検出とMQTT通信を行うROSノード"""

    def __init__(self):
        super().__init__('meter_subscriber')
        self._initialize_ros()
        self._initialize_variables()
        self._load_configs()
        self._setup_mqtt()

    def _initialize_ros(self):
        self.subscription = self.create_subscription(
            Image,
            'camera/image_raw',
            self.listener_callback,
            10)
        self.bridge = CvBridge()

    def _initialize_variables(self):
        self.measuring = False
        self.meters = []

    def _load_configs(self):
        try:
            # config.jsonの読み込み
            config_path = sys.argv[1] if len(sys.argv) > 1 else "config.json"
            with open(config_path) as f:
                self.config = json.load(f)
            self.get_logger().info(f'Loaded config from {config_path}')

            # vehicle.jsonの読み込み
            with open('vehicle.json') as f:
                data = json.load(f)
                self.data_json = data

            # カメラ設定の取得
            camera_config = self.config.get('camera', {})
            self.w = camera_config.get('width', 640)
            self.h = camera_config.get('height', 480)
            self.scale = float(camera_config.get('scale', 1.0))

            self.initialize_meter()

        except Exception as e:
            self.get_logger().error(f'Configuration error: {e}')
            raise

    def _setup_mqtt(self):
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

    def initialize_meter(self):
        try:
            self.meters.clear()
            for category in ["meter"]:
                self.get_logger().info(f'Initializing meter category: {category}')
                if category in self.data_json:
                    for obj in self.data_json[category]:
                        try:
                            meter = Meter()
                            meter.init(obj)
                            meter.measuring = self.measuring
                            self.meters.append(meter)
                        except Exception as e:
                            self.get_logger().error(f"meter initialization error for {obj.get('name')}: {e}")
            self.get_logger().info(f'Initialized {len(self.meters)} meter objects')

        except Exception as e:
            self.get_logger().error(f"meter initialization error: {e}")

    def on_connect(self, client, obj, flags, rc):
        if rc == 0:
            self.get_logger().info(f'Connected to MQTT broker at {self.BROKER_IP_ADDR}')
            client.subscribe("response/start", qos=self.QOS)
            client.subscribe("response", qos=self.QOS)
            client.subscribe("vehicle", qos=self.QOS)  # vehicleトピックも追加
        else:
            self.get_logger().error(f'MQTT connection failed with code {rc}')

    def on_message(self, client, userdata, msg):
        try:
            if msg.topic == "response/start":
                payload = json.loads(msg.payload.decode())
                new_state = bool(payload.get("value", False))
                self.get_logger().info(f'Received measurement command: {payload}, new_state: {new_state}, current: {self.measuring}')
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
                    
                    # vehicle.jsonを再読み込みしてメーター設定を更新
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

            # メーター設定の再初期化
            self.initialize_meter()

            # 計測状態の更新
            for meter in self.meters:
                meter.measuring = self.measuring

            self.get_logger().info("Configuration reload completed successfully")

        except Exception as e:
            self.get_logger().error(f"Error reloading configuration: {e}")

    def reload_vehicle_configuration(self, vehicle_data=None):
        """vehicle.jsonを再読み込みしてメーター設定を更新"""
        try:
            if vehicle_data is None:
                # ファイルから読み込み
                with open('vehicle.json') as f:
                    vehicle_data = json.load(f)
            
            self.data_json = vehicle_data
            self.get_logger().info("Reloaded vehicle.json for meter configuration")
            
            # メーター設定の再初期化
            self.initialize_meter()
            
            # 計測状態の更新
            for meter in self.meters:
                meter.measuring = self.measuring
            
            self.get_logger().info("Vehicle configuration reload completed successfully")
            
        except Exception as e:
            self.get_logger().error(f"Error reloading vehicle configuration: {e}")

    def _handle_measurement_state_change(self, new_state):
        """計測状態変更時の処理"""
        self.measuring = new_state
        if self.measuring:
            self._load_configs()  # 再読み込み
            self.get_logger().info('Measurement started')
        else:
            self.get_logger().info('Measurement stopped')
        for meter in self.meters:
            meter.measuring = self.measuring

    def on_publish(self, client, obj, mid):
        pass

    def listener_callback(self, msg):
        if not self.measuring:
            tm = datetime.now().strftime('%Y%m%d_%H%M%S')
            message = {
                "time": tm,
                "name": "no_connect_meter",
                "type": "int",
                "data": -1
            }
            self.client.publish(
                self.TOPIC,
                json.dumps(message, ensure_ascii=False, indent=2),
                qos=self.QOS,
                retain=True
            )
            sleep(1.0)
            return

        self.get_logger().info(f'Processing frame with {len(self.meters)} meter objects')

        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            self._process_frame(frame)
        except Exception as e:
            self.get_logger().error(f"Frame processing error: {e}")

    def _process_frame(self, frame):
        for meter in self.meters:
            try:
                tm = datetime.now().strftime('%Y%m%d_%H%M%S')
                success, number = meter.read(frame)
                self._publish_detection_result(meter, tm, number)
            except Exception as e:
                self.get_logger().error(f"Error processing meter {meter.name}: {e}")

    def _publish_detection_result(self, meter, timestamp, number):
        try:
            if meter.shape == "circle":
                self._publish_circle_detection_result(meter, timestamp, number)
            elif meter.shape == "bar":
                self._publish_bar_detection_result(meter, timestamp, number)
            else:
                self._publish_default_detection_result(meter, timestamp, number)
        except Exception as e:
            self.get_logger().error(f"Error publishing results for {meter.name}: {e}")

    def _publish_circle_detection_result(self, meter, timestamp, number):
        try:
            message = {
                "time": timestamp,
                "name": meter.name,
                "type": meter.type,
                "data": number
            }
            self.client.publish(
                self.TOPIC,
                json.dumps(message, ensure_ascii=False, indent=2),
                qos=self.QOS,
                retain=True
            )
            sleep(0.01)
        except Exception as e:
            self.get_logger().error(f"Error publishing results for {meter.name}: {e}")

    def _publish_bar_detection_result(self, meter, timestamp, number):
        try:
            # バーメーターの場合は直線的なスケールで調整が必要な場合がある
            adjusted_number = number
            
            message = {
                "time": timestamp,
                "name": meter.name,
                "type": meter.type,
                "data": adjusted_number
            }
            self.client.publish(
                self.TOPIC,
                json.dumps(message, ensure_ascii=False, indent=2),
                qos=self.QOS,
                retain=True
            )
            sleep(0.01)
        except Exception as e:
            self.get_logger().error(f"Error publishing results for bar meter {meter.name}: {e}")

    def _publish_default_detection_result(self, meter, timestamp, number):
        try:
            message = {
                "time": timestamp,
                "name": meter.name,
                "type": meter.type,
                "data": number
            }
            self.client.publish(
                self.TOPIC,
                json.dumps(message, ensure_ascii=False, indent=2),
                qos=self.QOS,
                retain=True
            )
            sleep(0.01)
        except Exception as e:
            self.get_logger().error(f"Error publishing results for {meter.name}: {e}")

    def __del__(self):
        if hasattr(self, 'client'):
            self.client.loop_stop()
            self.client.disconnect()

def main(args=None):
    rclpy.init(args=args)
    try:
        meter_publisher = MeterPublisher()
        rclpy.spin(meter_publisher)
    except KeyboardInterrupt:
        pass
    finally:
        if 'meter_publisher' in locals():
            meter_publisher.destroy_node()
        rclpy.shutdown()
        cv2.destroyAllWindows()

if __name__ == '__main__':
    main()

