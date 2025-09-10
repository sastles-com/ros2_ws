# publisher_icon.py

## 概要
ROS2カメラ画像から車両の警告灯・インジケーターアイコンを検出し、点灯状態をMQTT経由で送信するプログラム

## 主な機能
- テンプレートマッチングによる警告灯検出
- オイル警告、エンジンチェック、燃料警告等のアイコン認識
- グレースケール/カラー両対応
- しきい値ベースの点灯判定
- MQTT経由でのリアルタイム状態送信
- 設定ファイルの動的リロード機能

## 設定ファイル
- `config.json`: MQTT接続情報、カメラ設定、ベンチ名
- `vehicle.json`: アイコン定義、しきい値、オフセット設定

## MQTTトピック
### パブリッシュ
- `data`: アイコン検出結果（JSON形式）
  ```json
  {
    "time": "20240826_120000",
    "name": "check_engine",
    "type": "bool",
    "data": true
  }
  ```

### サブスクライブ
- `response/start`: 計測開始/停止制御
- `response`: リセット信号受信（設定再読み込み）
- `vehicle`: 車両設定の動的更新

## ROS2トピック
- `camera/image_raw`: 入力画像（サブスクライブ）

## 主要クラス
### IconPublisher(Node)
ROS2ノードとして動作し、アイコン検出と通信を管理

#### 主なメソッド
- `initialize_icons()`: アイコン検出器の初期化
- `listener_callback()`: カメラ画像受信・処理
- `_process_frame()`: フレーム毎のアイコン検出
- `_publish_detection_result()`: 検出結果のMQTT送信
- `reload_configuration()`: 設定ファイル再読み込み
- `reload_vehicle_configuration()`: 車両設定の更新

#### 検出処理フロー
1. 指定領域(ROI)の切り出し
2. テンプレートマッチング実行
3. しきい値判定による点灯状態決定
4. デバッグ用画像保存（`_current_{icon_name}.jpg`）
5. MQTT送信

## 依存関係
- rclpy, sensor_msgs (ROS2)
- OpenCV (cv2, cv_bridge)
- paho-mqtt
- Iconクラス（別ファイル）

## 起動方法
```bash
python3 publisher_icon.py [config.json]
```
※config.jsonのパスは省略可（デフォルト: ./config.json）

## vehicle.json構造
```json
{
  "icon": [
    {
      "name": "check_engine",
      "shape": "box",
      "area": [[x1, y1], [x2, y2]],
      "template": "template_check_engine.jpg"
    }
  ],
  "threshold": 0.8,
  "offset": 0.05,
  "gray": true
}
```

## エラーハンドリング
- MQTT接続失敗時は5秒間隔でリトライ
- アイコン検出エラーはログ出力して継続
- 計測停止中は`no_connect_icon`を送信

## デバッグ機能
- 検出領域画像を`_current_{icon_name}.jpg`として保存
- コンソールログで検出状態を出力

## 注意事項
- テンプレート画像は事前に準備が必要
- 照明条件によりしきい値調整が必要
- box型のアイコンのみ対応（shape='box'）
- 高頻度更新のため、QoS=0で送信