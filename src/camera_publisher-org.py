import os
import json
import time
import pickle
import argparse
from typing import Optional, Callable

import cv2
import numpy as np

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class CameraPublisher(Node):
    def __init__(self, source: str, video_path: Optional[str] = None):
        super().__init__('camera_publisher')
        self.bridge = CvBridge()
        self.publisher_ = self.create_publisher(Image, 'camera/image_raw', 10)

        # Load config (scale etc.)
        self.scale = 1.0
        config_path = 'config.json'
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
                self.scale = float(cfg.get('camera', {}).get('scale', 1.0))
            except Exception as e:
                self.get_logger().warn(f'Failed to load config.json: {e}')

        # Load calibration if available
        self.camera_matrix = None
        self.dist_coeffs = None
        calib_path = os.path.join('src', 'calib_files', 'calibration.pkl')
        if not os.path.exists(calib_path):
            calib_path = os.path.join('calib_files', 'calibration.pkl')
        if os.path.exists(calib_path):
            try:
                with open(calib_path, 'rb') as f:
                    data = pickle.load(f)
                self.camera_matrix = data.get('cameraMatrix') or data.get('camera_matrix')
                self.dist_coeffs = data.get('dist') or data.get('dist_coeffs')
                self.get_logger().info('Loaded camera calibration')
            except Exception as e:
                self.get_logger().warn(f'Failed to load calibration.pkl: {e}')

        # Initialize capture
        self.capture_fn: Callable[[], Optional[np.ndarray]]
        self.source = source
        if source == 'picamera2':
            try:
                from picamera2 import Picamera2  # type: ignore
                from libcamera import controls  # カメラ制御用
            except Exception as e:
                raise RuntimeError(f'Picamera2 import failed: {e}')
            
            self.picam2 = Picamera2()
            try:
                # 高速撮影用最適化設定
                config = self.picam2.create_preview_configuration(
                    main={
                        "size": (2304, 1296), 
                        "format": "XRGB8888"
                    },
                    # バッファサイズ最適化（高速化）
                    buffer_count=6,  # バッファ数増加でフレームドロップ削減
                    queue=True
                )
                self.picam2.configure(config)
                
                # カメラ制御設定（撮影速度最適化）
                camera_controls = {
                    "AfMode": controls.AfModeEnum.Continuous,  # 連続オートフォーカス
                    "AeEnable": True,  # 自動露出有効
                    "AwbEnable": True,  # 自動ホワイトバランス有効
                    "FrameRate": 30.0,  # フレームレート最大設定
                    "ScalerCrop": (0, 0, 2304, 1296),  # クロップ設定
                }
                self.picam2.set_controls(camera_controls)
                
                self.get_logger().info('✅ Picamera2高速設定完了')
                
            except Exception as e:
                self.get_logger().warn(f'⚠️ 高速設定失敗、基本設定で継続: {e}')
                # フォールバック: 基本設定
                try:
                    config = self.picam2.create_preview_configuration(main={"size": (2304, 1296), "format": "XRGB8888"})
                    self.picam2.configure(config)
                except Exception:
                    pass
            
            self.picam2.start()
            self.capture_fn = self._capture_from_picamera2
            self.get_logger().info('🚀 Source = Picamera2 (高速撮影最適化)')
            
            # カメラ準備待機（安定化）
            import time
            time.sleep(0.5)
            self.get_logger().info('📸 カメラ準備完了')
        elif source == 'video':
            if not video_path:
                raise ValueError('--video-path is required when --source video')
            self.cap = cv2.VideoCapture(video_path)
            if not self.cap.isOpened():
                raise RuntimeError(f'Failed to open video: {video_path}')
            self.capture_fn = self._capture_from_video
            self.get_logger().info(f'Source = Video ({video_path})')
        else:
            raise ValueError("source must be 'picamera2' or 'video'")

        # Timer for publishing (~10 FPS)
        self.timer = self.create_timer(0.1, self.timer_callback)

    def _capture_from_picamera2(self) -> Optional[np.ndarray]:
        try:
            frame = self.picam2.capture_array()  # BGRA
            if frame is None:
                return None
            bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
            return bgr
        except Exception as e:
            self.get_logger().error(f'Picamera2 capture error: {e}')
            return None

    def _capture_from_video(self) -> Optional[np.ndarray]:
        if not hasattr(self, 'cap'):
            return None
        ret, frame = self.cap.read()
        if not ret:
            # Loop video
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self.cap.read()
            if not ret:
                return None
        return frame

    def _undistort_if_needed(self, img: np.ndarray) -> np.ndarray:
        if self.camera_matrix is not None and self.dist_coeffs is not None:
            try:
                return cv2.undistort(img, self.camera_matrix, self.dist_coeffs, None)
            except Exception as e:
                self.get_logger().warn(f'Undistort failed: {e}')
        return img

    def _scale_if_needed(self, img: np.ndarray) -> np.ndarray:
        if self.scale and self.scale != 1.0:
            h, w = img.shape[:2]
            new_size = (int(w * self.scale), int(h * self.scale))
            try:
                return cv2.resize(img, new_size)
            except Exception as e:
                self.get_logger().warn(f'Resize failed: {e}')
        return img

    def timer_callback(self) -> None:
        img = self.capture_fn()
        if img is None:
            return
        img = self._undistort_if_needed(img)
        img = self._scale_if_needed(img)
        msg = self.bridge.cv2_to_imgmsg(img, encoding='bgr8')
        self.publisher_.publish(msg)


def main():
    parser = argparse.ArgumentParser(description='Camera publisher (Picamera2 or video file)')
#    parser.add_argument('--source', choices=['picamera2', 'video'], required=True, help='Input source')
    parser.add_argument('--source', choices=['picamera2', 'video'], default="picamera2", help='Input source')
    parser.add_argument('--video-path', type=str, help='Path to video file when --source video')
    args, unknown = parser.parse_known_args()

    rclpy.init(args=unknown)
    node = None
    try:
        node = CameraPublisher(source=args.source, video_path=args.video_path)
        rclpy.spin(node)
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()

