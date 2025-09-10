# camera_publisher.py

## 概要
Raspberry Pi Camera2 または動画ファイルから画像を取得し、ROS 2 のトピックに配信するノードです。起動引数で入力ソースを選択できます。

## 機能
- Picamera2: カメラからフレーム取得（例: 2304x1296, XRGB8888）
- 動画ファイル: OpenCV `VideoCapture` で読み込み、末尾到達時はループ
- ROS 2 配信: `camera/image_raw`（BGR8）
- キャリブレーション: `calib_files/calibration.pkl` があれば歪み補正

## 設定
- `config.json`（任意）: `camera.scale` を使用して配信画像サイズをスケール
- `calib_files/calibration.pkl`（任意）: `cameraMatrix`/`dist` を使用して歪み補正

## 依存
- rclpy, sensor_msgs, cv_bridge, OpenCV
- Picamera2, libcamera（Picamera2 利用時）

## 使い方
```bash
uv run python src/camera_publisher.py --source picamera2
uv run python src/camera_publisher.py --source video --video-path path/to/video.mp4
```

### 引数
- `--source`: `picamera2` | `video`（必須）
- `--video-path`: `--source video` のとき必須。入力動画ファイルのパス。

起動シェル（例: `camera.sh`）から利用する場合も、上記引数を付与してください。

## 注意
- MQTT での画像配信（`image`/`full_image`）機能は削除しました（ROS 2 配信のみ）。
