# publisher_ocr.py

## 概要
ROS2カメラ画像からOCR（光学文字認識）でデジタル表示の文字を読み取り、MQTT経由で送信するプログラム

## 主な機能
- オドメーター、時計等のデジタル表示からの文字認識
- 指定領域からの文字抽出
- OCRライブラリとの連携（Tesseract、EasyOCR等）
- MQTT経由でのテキストデータ送信
- 設定ファイルの動的リロード機能
- 計測開始/停止の遠隔制御

## 設定ファイル
- `config.json`: MQTT接続情報、カメラ設定
- `vehicle.json`: OCR領域定義（座標、サイズ等）

## MQTTトピック
### パブリッシュ
- `data`: OCR認識結果（JSON形式）
  ```json
  {
    "time": "20240826_120000",
    "name": "odometer",
    "type": "string",
    "data": "123456.7"
  }
  ```

### サブスクライブ
- `response/start`: 計測開始/停止制御
- `response`: リセット信号受信（設定再読み込み）
- `vehicle`: 車両設定の動的更新

## ROS2トピック
- `camera/image_raw`: 入力画像（サブスクライブ）

## 主要クラス
### OCRPublisher(Node)
ROS2ノードとして動作し、OCR処理と通信を管理

#### 主なメソッド
- `initialize_ocrs()`: OCR検出器の初期化
- `listener_callback()`: カメラ画像受信・処理
- `_process_frame()`: フレーム毎のOCR処理
- `perform_ocr()`: 実際のOCR処理（プレースホルダー）
- `_publish_detection_result()`: 認識結果のMQTT送信
- `reload_configuration()`: 設定ファイル再読み込み
- `reload_vehicle_configuration()`: 車両設定の更新

#### OCR処理フロー
1. 指定領域(ROI)の切り出し
2. OCR処理実行
3. テキスト結果の取得
4. MQTT送信

## 依存関係
- rclpy, sensor_msgs (ROS2)
- OpenCV (cv2, cv_bridge)
- paho-mqtt
- OCRライブラリ（Tesseract、EasyOCR等）※未実装

## 起動方法
```bash
python3 publisher_ocr.py [config.json]
```
※config.jsonのパスは省略可（デフォルト: ./config.json）

## vehicle.json構造
```json
{
  "ocr": [
    {
      "name": "odometer",
      "x": 100,
      "y": 50,
      "width": 200,
      "height": 80
    }
  ]
}
```

## 実装状況
- **基本フレームワーク**: 完成
- **OCR処理**: プレースホルダー実装
- **設定管理**: 完成
- **MQTT通信**: 完成

### 未実装部分
- `perform_ocr()`: 実際のOCR処理
- OCRクラスのインポート（コメント化済み）
- 前処理（二値化、ノイズ除去等）

## エラーハンドリング
- MQTT接続失敗時は5秒間隔でリトライ
- OCR処理エラーはログ出力して継続
- 計測停止中は`no_connect_ocr`を送信

## 拡張予定
- Tesseract/EasyOCRの統合
- 前処理フィルターの追加
- 認識精度向上のためのパラメータ調整
- 複数言語対応

## 注意事項
- OCR精度は画像品質と設定に大きく依存
- デジタル表示の文字認識に特化
- 座標指定は事前キャリブレーションが必要
- 高頻度更新のため、QoS=0で送信