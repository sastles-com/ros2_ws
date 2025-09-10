import cv2
import pickle


from picamera2 import Picamera2
from libcamera import controls



# カメラの解像度を設定
# もし必要であれば設定する。設定しない場合はopencvのデフォルトの解像度が使用される。
# WIDTH = 0
# HEIGHT = 0
WIDTH = 2304
HEIGHT = 1296

def main():
    # Load the saved calibration data
    with open('./calib_files/calibration.pkl', 'rb') as f:
        cameraMatrix, dist = pickle.load(f)

    # # Open the webcam
    # cap = cv2.VideoCapture(0)
    # if WIDTH != 0 and HEIGHT != 0:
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

    # if not cap.isOpened():
    #     print("Error: Could not open the webcam.")
    #     exit()


    picam2 = Picamera2()
    picam2.configure(picam2.create_preview_configuration(main={"format": 'XRGB8888', "size": (2304, 1296)}))
    picam2.start()
    picam2.set_controls({"AfMode": controls.AfModeEnum.Continuous})

    frame = picam2.capture_array()
    height  = frame.shape[0]
    width  = frame.shape[1]
    ch = frame.shape[2]    
    frameSize = (width, height)
    print(f"カメラの解像度: {frameSize}")


    while True:
        # ret, frame = cap.read()

        # if not ret:
        #     print("Failed to capture frame. Exiting...")
        #     break

        img = picam2.capture_array()
        frame = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        # frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        if frame is None:
            continue


        undistorted_frame = cv2.undistort(frame, cameraMatrix, dist, None)

        frame_resize = cv2.resize(frame, (640, 480))
        undistorted_frame_resize = cv2.resize(undistorted_frame, (640, 480))

        cv2.imshow('Original Frame', frame_resize)
        cv2.imshow('Undistorted Frame', undistorted_frame_resize)

        # opencvのwindow上でqキーを押したら終了
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()


