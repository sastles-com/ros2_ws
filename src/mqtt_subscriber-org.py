import os
import json
import paho.mqtt.client as mqtt
import threading
import time
import cv2
import numpy as np
# fastapiとuvicornのインポート
from fastapi import FastAPI, Response, HTTPException, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# ros2関連のインポート
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

# グローバル変数
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
latest_image = None
last_image_time = 0
ros_initialized = False
ros_node = None
bridge = CvBridge()
mqtt_client = None  # MQTTクライアントをグローバル変数として管理

# FastAPIアプリケーションの作成
app = FastAPI(title="Raspberry Pi MQTT Data API")

# CORSミドルウェアの設定
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 本番環境では特定のオリジンを指定することをお勧めします
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ROS2ノードのクラス
class ImageCaptureNode(Node):
    def __init__(self):
        super().__init__('image_capture_node')
        self.latest_image = None
        self.image_received = False
        
        # 撮影準備状態管理
        self.capture_ready = False
        self.prepare_capture_system()
        
    def capture_single_image(self):
        """高速画像取得: ボタン押下瞬間の撮影用最適化"""
        import time
        
        capture_start_time = time.time()
        self.get_logger().info(f'⚡ 高速画像取得開始: {capture_start_time}')
        
        self.image_received = False
        self.latest_image = None
        
        # 一時的なサブスクライバーを作成（最速設定）
        def image_callback(msg):
            if not self.image_received:
                try:
                    callback_start_time = time.time()
                    # 画像変換（最速設定）
                    cv_image = bridge.imgmsg_to_cv2(msg, "bgr8")
                    self.latest_image = cv_image
                    self.image_received = True
                    
                    callback_duration = time.time() - callback_start_time
                    self.get_logger().info(f'✅ 画像変換完了: {callback_duration:.3f}秒')
                except Exception as e:
                    self.get_logger().error(f'❌ 画像変換エラー: {e}')

        subscription = self.create_subscription(
            Image,
            'camera/image_raw',
            image_callback,
            1  # QoSを最小に設定して高速化
        )
        
        # 画像を受信するまで最大3秒待機（短縮して高速化）
        timeout = 3.0  # 秒（5秒から3秒に短縮）
        start_time = time.time()
        
        # より短いスピン間隔で高速チェック
        while not self.image_received and time.time() - start_time < timeout:
            rclpy.spin_once(self, timeout_sec=0.05)  # 0.1秒から0.05秒に短縮
        
        # サブスクリプションを破棄（明示的なクリーンアップ）
        self.destroy_subscription(subscription)
        
        total_duration = time.time() - capture_start_time
        
        if not self.image_received:
            self.get_logger().warn(f'⚠️ 画像取得タイムアウト ({timeout}秒)')
            return None
        
        self.get_logger().info(f'🚀 高速画像取得完了: 総時間{total_duration:.3f}秒')
        return self.latest_image
    
    def prepare_capture_system(self):
        """撮影システムの準備・最適化"""
        try:
            self.get_logger().info('📋 撮影システム準備開始...')
            
            # ROS2接続状態確認
            import time
            start_time = time.time()
            
            # カメラトピックの確認（事前準備）
            topic_names = self.get_topic_names_and_types()
            camera_topics = [name for name, _ in topic_names if 'camera' in name]
            
            if camera_topics:
                self.get_logger().info(f'✅ カメラトピック確認: {camera_topics}')
                self.capture_ready = True
            else:
                self.get_logger().warn('⚠️ カメラトピック未検出')
                self.capture_ready = False
            
            preparation_time = time.time() - start_time
            self.get_logger().info(f'📋 撮影システム準備完了: {preparation_time:.3f}秒')
            
        except Exception as e:
            self.get_logger().error(f'❌ 撮影システム準備エラー: {e}')
            self.capture_ready = False

# MQTT接続完了時のコールバック
def on_connect(client, userdata, flags, rc):
    print("Connected with result code " + str(rc))
    client.subscribe("config", qos=0)
    client.subscribe("vehicle", qos=0)
    client.subscribe("response", qos=0)  # responseトピックを追加

# 受信メッセージ時のコールバック
def on_message(client, userdata, msg):
    global latest_image, last_image_time
    topic = msg.topic
    if topic == "config":
        json_data = json.dumps(msg.payload.decode("utf-8"))
        print(json_data)
        # with open(os.path.join(BASE_DIR, "config.json"), "w", encoding="utf-8") as f:
        #     f.write(msg.payload.decode("utf-8"))
        # print("Saved MQTT topic 'config' to config.json")
        
        # 設定変更通知をMQTTで送信
        send_reset_notification()
        
    elif topic == "vehicle":
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            print("--------------------------------------")
            print(f"受信したvehicleデータ: {data.keys()}")
            print("--------------------------------------")
            
            # vehicle.jsonを保存
            with open(os.path.join(BASE_DIR, "vehicle.json"), "w", encoding="utf-8") as f:
                f.write(json.dumps(data))
            print("Saved MQTT topic 'vehicle' to vehicle.json")
            
            # 設定変更通知をMQTTで送信
            send_reset_notification()
            
            # まずテスト描画を実行して描画機能を検証
            print("テスト描画を実行します...")
            test_result = run_test_drawing()
            
            # 実際のデータで描画
            if test_result:
                print("実際のデータで描画を実行します...")
                # 元画像の読み込み
                image_path = os.path.join(BASE_DIR, "image.jpg")
                if os.path.exists(image_path):
                    img = cv2.imread(image_path)
                    if img is not None:
                        # データ構造の調整（必要に応じて）
                        modified_data = data
                        # もしデータのキーが異なる場合は調整
                        if "icons" in data and "icon" not in data:
                            modified_data["icon"] = data["icons"]
                        if "meters" in data and "meter" not in data:
                            modified_data["meter"] = data["meters"]
                        
                        # 画像に各種オブジェクトを描画
                        draw_vehicle_objects(img, modified_data)
                        
                        # 描画した画像を保存
                        check_image_path = os.path.join(BASE_DIR, "image-check.jpg")
                        success = cv2.imwrite(check_image_path, img)
                        if success:
                            print(f"描画付き画像を保存しました: {check_image_path}")
                        else:
                            print("画像の保存に失敗しました")
                    else:
                        print("画像の読み込みに失敗しました")
                else:
                    print("画像ファイルが存在しません")
            else:
                print("テスト描画に失敗したため、実際のデータでの描画をスキップします")
                
        except Exception as e:
            print(f"vehicle処理エラー: {e}")
            import traceback
            traceback.print_exc()
        
        # vehicle.jsonをデバッグ出力
        debug_vehicle_json()
    elif topic == "response":
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            if data.get("reset") == True:
                print("Reset signal received. Reloading configuration...")
                reload_configuration()
        except Exception as e:
            print(f"Error processing response message: {e}")

def reload_configuration():
    """設定ファイルを再読み込みして初期化を実行"""
    try:
        # config.jsonの再読み込み
        config_path = os.path.join(BASE_DIR, "config.json")
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            print("Reloaded config.json successfully")
        
        # vehicle.jsonの再読み込み
        vehicle_path = os.path.join(BASE_DIR, "vehicle.json")
        if os.path.exists(vehicle_path):
            with open(vehicle_path, "r", encoding="utf-8") as f:
                vehicle_data = json.load(f)
            print("Reloaded vehicle.json successfully")
            
            # 各要素の数をログ出力
            if 'icon' in vehicle_data:
                print(f"Found {len(vehicle_data['icon'])} icons")
            if 'meter' in vehicle_data:
                print(f"Found {len(vehicle_data['meter'])} meters")
            if 'ocr' in vehicle_data:
                print(f"Found {len(vehicle_data['ocr'])} OCR regions")
            
            # 描画処理の再実行
            image_path = os.path.join(BASE_DIR, "image.jpg")
            if os.path.exists(image_path):
                img = cv2.imread(image_path)
                if img is not None:
                    modified_data = vehicle_data
                    # データ構造の調整（必要に応じて）
                    if "icons" in vehicle_data and "icon" not in vehicle_data:
                        modified_data["icon"] = vehicle_data["icons"]
                    if "meters" in vehicle_data and "meter" not in vehicle_data:
                        modified_data["meter"] = vehicle_data["meters"]
                    if "ocrs" in vehicle_data and "ocr" not in vehicle_data:
                        modified_data["ocr"] = vehicle_data["ocrs"]
                    
                    # 全ての要素を含む描画処理
                    draw_vehicle_objects(img, modified_data)
                    
                    check_image_path = os.path.join(BASE_DIR, "image-check.jpg")
                    cv2.imwrite(check_image_path, img)
                    print(f"Updated image with icons, meters, and OCR saved: {check_image_path}")
        
        print("Configuration reload completed successfully for all components")
        
    except Exception as e:
        print(f"Error reloading configuration: {e}")

# vehicle.jsonの情報を画像に描画する関数
def draw_vehicle_objects(img, data):
    """
    vehicle.jsonのデータを画像に描画する
    
    Args:
        img: OpenCV画像
        data: vehicle.jsonのデータ（icon、meter、ocrを含む）
    """
    height, width = img.shape[:2]
    
    # フォント設定
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.5
    font_thickness = 1
    
    print("描画処理を開始します（icon、meter、OCR対応）")
    print(f"データキー: {data.keys()}")
    
    # アイコンの描画
    if 'icon' in data:
        print(f"アイコン数: {len(data['icon'])}")
        for icon in data['icon']:
            try:
                if 'x' in icon and 'y' in icon and 'width' in icon and 'height' in icon:
                    x = int(icon['x'])
                    y = int(icon['y'])
                    w = int(icon['width'])
                    h = int(icon['height'])
                    
                    # 赤色の矩形で描画
                    cv2.rectangle(img, (x, y), (x + w, y + h), (0, 0, 255), 2)
                    
                    # アイコン名のラベル表示
                    if 'name' in icon:
                        label = str(icon['name'])
                        cv2.putText(img, label, (x, y - 5), font, font_scale, (0, 0, 255), font_thickness)
            except Exception as e:
                print(f"Error drawing icon {icon.get('name', 'unknown')}: {e}")
    
    # メーターの描画
    if 'meter' in data:
        print(f"メーター数: {len(data['meter'])}")
        for meter in data['meter']:
            try:
                # centerとradiusを使用する場合
                if 'center' in meter and 'radius' in meter:
                    center_x = int(meter['center']['x'])
                    center_y = int(meter['center']['y'])
                    r = int(meter['radius'])
                    
                    # 緑色の円で描画
                    cv2.circle(img, (center_x, center_y), r, (0, 255, 0), 2)
                    
                    # メーター名のラベル表示
                    if 'name' in meter:
                        label = str(meter['name'])
                        cv2.putText(img, label, (center_x - r, center_y - r - 5), font, font_scale, (0, 255, 0), font_thickness)
                
                # x, y, radiusを使用する場合（後方互換性）
                elif 'x' in meter and 'y' in meter and 'radius' in meter:
                    x = int(meter['x'])
                    y = int(meter['y'])
                    r = int(meter['radius'])
                    
                    # 緑色の円で描画
                    cv2.circle(img, (x, y), r, (0, 255, 0), 2)
                    
                    # メーター名のラベル表示
                    if 'name' in meter:
                        label = str(meter['name'])
                        cv2.putText(img, label, (x - r, y - r - 5), font, font_scale, (0, 255, 0), font_thickness)
                        
                # メーターの値表示
                if 'value' in meter:
                    value = f"値: {meter['value']}"
                    if 'center' in meter:
                        cv2.putText(img, value, (center_x - r, center_y + r + 15), font, font_scale, (0, 255, 0), font_thickness)
                    else:
                        cv2.putText(img, value, (x - r, y + r + 15), font, font_scale, (0, 255, 0), font_thickness)
            except Exception as e:
                print(f"Error drawing meter {meter.get('name', 'unknown')}: {e}")
    
    # OCR結果の描画
    if 'ocr' in data:
        print(f"OCR数: {len(data['ocr'])}")
        for ocr in data['ocr']:
            try:
                if 'x' in ocr and 'y' in ocr and 'width' in ocr and 'height' in ocr:
                    x = int(ocr['x'])
                    y = int(ocr['y'])
                    w = int(ocr['width'])
                    h = int(ocr['height'])
                    
                    # 青色の矩形で描画
                    cv2.rectangle(img, (x, y), (x + w, y + h), (255, 0, 0), 2)
                    
                    # OCRテキスト表示
                    if 'text' in ocr:
                        text = str(ocr['text'])
                        cv2.putText(img, text, (x, y - 5), font, font_scale, (255, 0, 0), font_thickness)
                    elif 'name' in ocr:
                        name = str(ocr['name'])
                        cv2.putText(img, name, (x, y - 5), font, font_scale, (255, 0, 0), font_thickness)
            except Exception as e:
                print(f"Error drawing OCR {ocr.get('name', 'unknown')}: {e}")
    
    # タイムスタンプを追加
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(img, timestamp, (10, height - 10), font, font_scale, (255, 255, 255), font_thickness)
    
    print("描画処理が完了しました（icon、meter、OCR対応）")

# vehicle.jsonをデバッグ出力するコードを追加
def debug_vehicle_json():
    try:
        vehicle_path = os.path.join(BASE_DIR, "vehicle.json")
        if os.path.exists(vehicle_path):
            with open(vehicle_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                print("======= VEHICLE JSON DEBUG =======")
                print(f"データ全体のキー: {data.keys()}")
                
                # データの詳細分析
                for key in data.keys():
                    if isinstance(data[key], list):
                        print(f"{key}: リスト ({len(data[key])}個の要素)")
                        if len(data[key]) > 0:
                            print(f"  最初の要素のキー: {data[key][0].keys() if isinstance(data[key][0], dict) else 'リストではなく値'}")
                            print(f"  最初の要素の値: {data[key][0]}")
                    elif isinstance(data[key], dict):
                        print(f"{key}: 辞書 ({len(data[key].keys())}個のキー)")
                        print(f"  キー一覧: {data[key].keys()}")
                    else:
                        print(f"{key}: 値 ({data[key]})")
                        
                print("=================================")
        else:
            print("vehicle.jsonファイルが存在しません")
    except Exception as e:
        print(f"デバッグ出力エラー: {e}")

# テスト用の描画を実行する関数
def run_test_drawing():
    try:
        # 元画像の読み込み
        image_path = os.path.join(BASE_DIR, "image.jpg")
        if not os.path.exists(image_path):
            print("テスト画像が存在しません")
            return
            
        img = cv2.imread(image_path)
        if img is None:
            print("テスト画像の読み込みに失敗しました")
            return
            
        # テスト用データの作成
        test_data = {
            "icon": [
                {"name": "テストアイコン1", "x": 100, "y": 100, "width": 50, "height": 50},
                {"name": "テストアイコン2", "x": 200, "y": 100, "width": 50, "height": 50}
            ],
            "meter": [
                {"name": "テストメーター", "x": 150, "y": 200, "radius": 40, "value": 75}
            ],
            "ocr": [
                {"text": "テストOCR", "x": 300, "y": 300, "width": 100, "height": 40}
            ]
        }
        
        # テスト描画の実行
        draw_vehicle_objects(img, test_data)
        
        # テスト画像の保存
        test_image_path = os.path.join(BASE_DIR, "test-drawing.jpg")
        cv2.imwrite(test_image_path, img)
        print(f"テスト描画を保存しました: {test_image_path}")
        
        return True
    except Exception as e:
        print(f"テスト描画エラー: {e}")
        import traceback
        traceback.print_exc()
        return False

# FastAPIエンドポイント
@app.get("/")
async def root():
    return {"message": "Raspberry Pi MQTT Data API", "status": "active"}

@app.get("/config")
async def get_config():
    try:
        config_path = os.path.join(BASE_DIR, "config.json")
        if not os.path.exists(config_path):
            return {"error": "Configuration file not found"}
        
        with open(config_path, "r", encoding="utf-8") as f:
            config_data = json.load(f)
        return config_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading config: {str(e)}")

@app.get("/vehicle")
async def get_vehicle():
    try:
        vehicle_path = os.path.join(BASE_DIR, "vehicle.json")
        if not os.path.exists(vehicle_path):
            return {"error": "Vehicle data file not found"}
        
        with open(vehicle_path, "r", encoding="utf-8") as f:
            vehicle_data = json.load(f)
        
        # vehicle.jsonをデバッグ出力
        debug_vehicle_json()
        
        return vehicle_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading vehicle data: {str(e)}")

@app.get("/image")
async def get_image():
    print("Requesting image...")
    try:
        image_path = os.path.join(BASE_DIR, "image.jpg")
        if not os.path.exists(image_path):
            raise HTTPException(status_code=404, detail="Image not found")
        
        with open(image_path, "rb") as f:
            image_data = f.read()
        return Response(content=image_data, media_type="image/jpeg")
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Error reading image: {str(e)}")

@app.get("/full_image")
async def get_full_image():
    """即座撮影エンドポイント: ボタン押下瞬間の画像を高速取得"""
    global ros_node
    
    import time
    request_start_time = time.time()
    print(f"⚡ /full_image リクエスト受信: {request_start_time}")
    
    try:
        # ROS2ノードから直接画像を取得（最優先・最速処理）
        if ros_node:
            print("📸 ROS2からの即座撮影開始...")
            capture_start_time = time.time()
            
            cv_image = ros_node.capture_single_image()
            
            capture_end_time = time.time()
            capture_duration = capture_end_time - capture_start_time
            
            if cv_image is not None:
                print(f"✅ ROS2撮影成功: {capture_duration:.3f}秒")
                
                # 画像保存（並行処理可能だが、レスポンス優先のため直列実行）
                save_start_time = time.time()
                image_path = os.path.join(BASE_DIR, "image.jpg")
                cv2.imwrite(image_path, cv_image)
                save_duration = time.time() - save_start_time
                
                print(f"💾 画像保存完了: {save_duration:.3f}秒 ({image_path})")
                
                # 画像データをメモリから直接レスポンス（ファイル読み込み回避で高速化）
                encode_start_time = time.time()
                _, encoded_image = cv2.imencode('.jpg', cv_image, [cv2.IMWRITE_JPEG_QUALITY, 95])
                image_data = encoded_image.tobytes()
                encode_duration = time.time() - encode_start_time
                
                total_duration = time.time() - request_start_time
                print(f"🚀 即座撮影完了: 総時間{total_duration:.3f}秒 (撮影:{capture_duration:.3f}s, 保存:{save_duration:.3f}s, エンコード:{encode_duration:.3f}s)")
                
                return Response(content=image_data, media_type="image/jpeg")
            else:
                print("❌ ROS2撮影失敗: 保存済み画像を使用")
        else:
            print("⚠️ ROS2ノード未初期化: 保存済み画像を使用")
        
        # フォールバック: ROS2から取得できなかった場合は既存の画像を使用
        print("📁 保存済み画像を返します...")
        image_path = os.path.join(BASE_DIR, "image.jpg")
        if not os.path.exists(image_path):
            raise HTTPException(status_code=404, detail="画像が見つかりません")
        
        with open(image_path, "rb") as f:
            image_data = f.read()
        
        total_duration = time.time() - request_start_time
        print(f"📋 保存済み画像レスポンス: {total_duration:.3f}秒")
        
        return Response(content=image_data, media_type="image/jpeg")
        
    except Exception as e:
        error_duration = time.time() - request_start_time
        print(f"❌ /full_image エラー ({error_duration:.3f}秒): {e}")
        
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"画像読み込みエラー: {str(e)}")

@app.get("/instant_capture")
async def instant_capture():
    """超高速撮影エンドポイント: 最速応答重視"""
    global ros_node
    
    import time
    request_time = time.time()
    print(f"⚡ /instant_capture 超高速リクエスト: {request_time}")
    
    try:
        if ros_node and ros_node.capture_ready:
            # 最速撮影実行
            cv_image = ros_node.capture_single_image()
            
            if cv_image is not None:
                # メモリ内で直接エンコード（ファイル保存スキップで最高速）
                _, encoded_image = cv2.imencode('.jpg', cv_image, [cv2.IMWRITE_JPEG_QUALITY, 90])
                image_data = encoded_image.tobytes()
                
                # バックグラウンドで非同期保存（レスポンス速度優先）
                import threading
                def save_background():
                    try:
                        image_path = os.path.join(BASE_DIR, "image.jpg")
                        cv2.imwrite(image_path, cv_image)
                        print(f"💾 バックグラウンド保存完了: {image_path}")
                    except Exception as e:
                        print(f"⚠️ バックグラウンド保存エラー: {e}")
                
                threading.Thread(target=save_background, daemon=True).start()
                
                response_time = time.time() - request_time
                print(f"🚀 超高速レスポンス: {response_time:.3f}秒")
                
                return Response(content=image_data, media_type="image/jpeg")
            else:
                print("❌ 超高速撮影失敗")
        
        # フォールバック: 既存画像
        image_path = os.path.join(BASE_DIR, "image.jpg")
        if os.path.exists(image_path):
            with open(image_path, "rb") as f:
                image_data = f.read()
            
            fallback_time = time.time() - request_time
            print(f"📁 フォールバック応答: {fallback_time:.3f}秒")
            return Response(content=image_data, media_type="image/jpeg")
        
        raise HTTPException(status_code=404, detail="画像が見つかりません")
        
    except Exception as e:
        error_time = time.time() - request_time
        print(f"❌ /instant_capture エラー ({error_time:.3f}秒): {e}")
        raise HTTPException(status_code=500, detail=str(e))

# MQTT通知機能を追加
def send_reset_notification():
    """設定変更通知をMQTTで送信"""
    global mqtt_client
    if mqtt_client:
        try:
            reset_message = {"reset": True}
            mqtt_client.publish("response", json.dumps(reset_message), qos=0, retain=False)
            print("Reset notification sent via MQTT")
        except Exception as e:
            print(f"Failed to send reset notification: {e}")

def send_alive_signal():
    """定期的にalive信号をMQTTで送信"""
    global mqtt_client
    while True:
        if mqtt_client:
            try:
                alive_message = {"alive": True}
                mqtt_client.publish("response", json.dumps(alive_message), qos=0, retain=False)
                # print("Alive signal sent via MQTT")
            except Exception as e:
                print(f"Failed to send alive signal: {e}")
        time.sleep(1.0)  # 1秒おきに送信

# MQTTクライアントを実行する関数
def run_mqtt_client():
    global mqtt_client
    try:
        # config.jsonからMQTT接続情報を読み込む
        config_path = os.path.join(BASE_DIR, "config.json")
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        BROKER_IP_ADDR = config["mqtt"]["host"]
        PORT = int(config["mqtt"]["port"])
        MAX_SECOND_CONECT = 60

        mqtt_client = mqtt.Client(client_id="mqtt_subscriber_" + str(time.time()), clean_session=True)
        mqtt_client.max_inflight_messages_set(10)  # インフライトメッセージ数を制限
        mqtt_client.on_connect = on_connect
        mqtt_client.on_message = on_message

        # MQTTブローカーへの接続
        connected = False
        while not connected:
            try:
                mqtt_client.connect(BROKER_IP_ADDR, PORT, MAX_SECOND_CONECT)
                print(f"BROKER_IP_ADDR:{BROKER_IP_ADDR}, PORT:{PORT}, MAX_SECOND_CONECT:{MAX_SECOND_CONECT}")
                connected = True
            except Exception as e:
                print(f"MQTT connection error: {e}. Retrying in 5 seconds...")
                time.sleep(5)

        # MQTTクライアントのループ開始
        mqtt_client.loop_forever()
    except Exception as e:
        print(f"MQTT client error: {e}")

# ROS2ノードを初期化する関数
def init_ros2():
    global ros_node
    
    if not rclpy.ok():
        rclpy.init(args=None)
    
    if ros_node is None:
        ros_node = ImageCaptureNode()
        print("ROS2ノードが初期化されました")

# FastAPIサーバーを実行する関数
def run_fastapi_server():
    uvicorn.run(app, host="0.0.0.0", port=8000)

# メイン処理
if __name__ == "__main__":
    # MQTTクライアントを別スレッドで実行
    mqtt_thread = threading.Thread(target=run_mqtt_client)
    mqtt_thread.daemon = True
    mqtt_thread.start()

    # アライブ信号を別スレッドで実行
    alive_thread = threading.Thread(target=send_alive_signal)
    alive_thread.daemon = True
    alive_thread.start()

    # ROS2の初期化
    init_ros2()

    # FastAPIサーバーをメインスレッドで実行
    run_fastapi_server()

@app.post("/config")
async def upload_config(file: UploadFile = File(...)):
    """config.jsonファイルをアップロードして保存する"""
    try:
        # ファイル名の検証
        if file.filename != "config.json":
            raise HTTPException(status_code=400, detail="ファイル名はconfig.jsonである必要があります")
        
        # ファイル内容を読み取り
        content = await file.read()
        
        # JSONとして有効かチェック
        try:
            json_data = json.loads(content.decode('utf-8'))
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"無効なJSONファイルです: {str(e)}")
        
        # config.jsonを保存
        config_path = os.path.join(BASE_DIR, "config.json")
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        
        print(f"config.jsonがアップロードされ保存されました: {config_path}")
        
        # 設定変更通知をMQTTで送信
        send_reset_notification()
        
        return {"message": "config.jsonが正常にアップロードされました", "filename": file.filename}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"config.jsonの保存中にエラーが発生しました: {str(e)}")

@app.post("/vehicle")
async def upload_vehicle(file: UploadFile = File(...)):
    """vehicle.jsonファイルをアップロードして保存し、描画処理を実行する"""
    try:
        # ファイル名の検証
        if file.filename != "vehicle.json":
            raise HTTPException(status_code=400, detail="ファイル名はvehicle.jsonである必要があります")
        
        # ファイル内容を読み取り
        content = await file.read()
        
        # JSONとして有効かチェック
        try:
            json_data = json.loads(content.decode('utf-8'))
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"無効なJSONファイルです: {str(e)}")
        
        # vehicle.jsonを保存
        vehicle_path = os.path.join(BASE_DIR, "vehicle.json")
        with open(vehicle_path, "w", encoding="utf-8") as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        
        print(f"vehicle.jsonがアップロードされ保存されました: {vehicle_path}")
        
        # 設定変更通知をMQTTで送信
        send_reset_notification()
        
        # アップロード後に描画処理を実行
        try:
            print("アップロード後の描画処理を実行します...")
            # 元画像の読み込み
            image_path = os.path.join(BASE_DIR, "image.jpg")
            if os.path.exists(image_path):
                img = cv2.imread(image_path)
                if img is not None:
                    # データ構造の調整（必要に応じて）
                    modified_data = json_data
                    # もしデータのキーが異なる場合は調整
                    if "icons" in json_data and "icon" not in json_data:
                        modified_data["icon"] = json_data["icons"]
                    if "meters" in json_data and "meter" not in json_data:
                        modified_data["meter"] = json_data["meters"]
                    
                    # 画像に各種オブジェクトを描画
                    draw_vehicle_objects(img, modified_data)
                    
                    # 描画した画像を保存
                    check_image_path = os.path.join(BASE_DIR, "image-check.jpg")
                    success = cv2.imwrite(check_image_path, img)
                    if success:
                        print(f"描画付き画像を保存しました: {check_image_path}")
                    else:
                        print("描画付き画像の保存に失敗しました")
                else:
                    print("元画像の読み込みに失敗しました")
            else:
                print("元画像ファイルが存在しません")
                
        except Exception as e:
            print(f"描画処理エラー: {e}")
            # 描画処理のエラーはアップロード成功レスポンスに影響しない
        
        # vehicle.jsonをデバッグ出力
        debug_vehicle_json()
        
        return {"message": "vehicle.jsonが正常にアップロードされ、描画処理が実行されました", "filename": file.filename}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"vehicle.jsonの保存中にエラーが発生しました: {str(e)}")
