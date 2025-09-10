# publisher_meter.py

## 概要
ROS2カメラ画像からアナログメーターを検出し、針の角度から数値を読み取ってMQTT経由で送信するプログラム

## 主な機能
- カメラ画像からメーター（速度計、燃料計等）の検出
- 針の角度解析による数値読み取り
- 円形メーター、バー型メーターに対応
- MQTT経由でのリアルタイムデータ送信
- 設定ファイルの動的リロード機能
- 計測開始/停止の遠隔制御

## 設定ファイル
- `config.json`: MQTT接続情報、カメラ設定
- `vehicle.json`: メーター定義（位置、範囲、種類等）

## MQTTトピック
### パブリッシュ
- `data`: メーター読み取り値（JSON形式）
  ```json
  {
    "time": "20240826_120000",
    "name": "speedometer",
    "type": "float",
    "data": 60.5
  }
  ```

### サブスクライブ
- `response/start`: 計測開始/停止制御
- `response`: リセット信号受信（設定再読み込み）
- `vehicle`: 車両設定の動的更新

## ROS2トピック
- `camera/image_raw`: 入力画像（サブスクライブ）

## 主要クラス
### MeterPublisher(Node)
ROS2ノードとして動作し、メーター検出と通信を管理

#### 主なメソッド
- `initialize_meter()`: メーターオブジェクトの初期化
- `listener_callback()`: カメラ画像受信・処理
- `_process_frame()`: フレーム毎のメーター読み取り
- `reload_configuration()`: 設定ファイル再読み込み
- `reload_vehicle_configuration()`: 車両設定の更新

#### メーター種別対応
- **円形メーター** (`circle`): 速度計、回転計等
- **バーメーター** (`bar`): 燃料計、温度計等
- **デフォルト**: その他のメーター形状

## 依存関係
- rclpy, sensor_msgs (ROS2)
- OpenCV (cv2, cv_bridge)
- paho-mqtt
- Meterクラス（別ファイル）

## 起動方法
```bash
python3 publisher_meter.py [config.json]
```
※config.jsonのパスは省略可（デフォルト: ./config.json）

## 動作フロー
1. ROS2ノード初期化
2. 設定ファイル読み込み
3. MQTT接続確立
4. メーターオブジェクト初期化
5. カメラ画像受信開始
6. 各フレームでメーター検出・読み取り
7. MQTT経由でデータ送信

## エラーハンドリング
- MQTT接続失敗時は5秒間隔でリトライ
- フレーム処理エラーはログ出力して継続
- 計測停止中は`no_connect_meter`を送信

## 注意事項
- 計測開始前にvehicle.jsonの設定が必要
- メーター毎に検出パラメータの調整が必要
- 高頻度更新のため、QoS=0で送信