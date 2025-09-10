import os
import cv2
import pickle

from picamera2 import Picamera2
from libcamera import controls



# カメラの解像度を設定
# もし必要であれば設定する。設定しない場合はopencvのデフォルトの解像度が使用される。
WIDTH = 2304
HEIGHT = 1296


def main():
    print("opencvのwindowがアクティブな状態でsキーを押して画像を保存します")


    # cap = cv2.VideoCapture(0)
    # if WIDTH != 0 and HEIGHT != 0:
    #     # カメラの解像度を設定
    #     cap.set(
    #         cv2.CAP_PROP_FRAME_WIDTH, WIDTH
    #     )  
    #     cap.set(
    #         cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT
    #     )
    # width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    # height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    # frameSize = (width, height)
    # print(f"カメラの解像度: {frameSize}")

    picam2 = Picamera2()
    
    # 高速撮影用最適化設定（mqtt_subscriber.pyとcamera_publisher.pyと統一）
    try:
        config = picam2.create_preview_configuration(
            main={
                "size": (2304, 1296), 
                "format": "XRGB8888"
            },
            # バッファサイズ最適化（高速化）
            buffer_count=6,  # バッファ数増加でフレームドロップ削減
            queue=True
        )
        picam2.configure(config)
        
        # カメラ制御設定（撮影速度最適化）
        camera_controls = {
            "AfMode": controls.AfModeEnum.Continuous,  # 連続オートフォーカス
            "AeEnable": True,  # 自動露出有効
            "AwbEnable": True,  # 自動ホワイトバランス有効
            "FrameRate": 30.0,  # フレームレート最大設定
            "ScalerCrop": (0, 0, 2304, 1296),  # クロップ設定
        }
        picam2.set_controls(camera_controls)
        
        print('✅ Picamera2高速設定完了')
        
    except Exception as e:
        print(f'⚠️ 高速設定失敗、基本設定で継続: {e}')
        # フォールバック: 基本設定
        try:
            config = picam2.create_preview_configuration(main={"size": (2304, 1296), "format": "XRGB8888"})
            picam2.configure(config)
            picam2.set_controls({"AfMode": controls.AfModeEnum.Continuous})
        except Exception:
            pass
    
    picam2.start()
    
    # カメラ準備待機（安定化）
    import time
    time.sleep(0.5)
    print('📸 カメラ準備完了')

    frame = picam2.capture_array()
    height  = frame.shape[0]
    width  = frame.shape[1]
    ch = frame.shape[2]    
    frameSize = (width, height)
    print(f"カメラの解像度: {frameSize}")




    # Save frame size to a file
    os.makedirs('./calib_files', exist_ok=True)
    with open('./calib_files/frameSize.pkl', 'wb') as f:
        pickle.dump(frameSize, f)

    os.makedirs('./images', exist_ok=True)

    num = 0
    while True:
    # while cap.isOpened():
        # success, img = cap.read()
        frame = picam2.capture_array()
        img = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        # img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        if img is None:
            continue
        k = cv2.waitKey(5)
        # opencvのwindow上でqキーを押したら終了
        if k == 27 or  k == ord('q'):
            break
        # キーボードのsキーを押したら画像を保存
        elif k == ord('s'): 
            cv2.imwrite('./images/img' + str(num) + '.png', img)
            num += 1
            
        # 表示用に画像をリサイズ（640x480）
        display_img = cv2.resize(img, (640, 400))
        
        cv2.imshow("Press S to Capture images", display_img)

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
