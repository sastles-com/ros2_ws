import glob
import os
import pickle

import cv2
import numpy as np

# Chessboard settings
# チェスボードの交点の数
# CHESSBOARDSIZE = (9, 6)
CHESSBOARDSIZE = (10, 7)
SIZE_OF_CHESSBOARD_SQUARES_MM = 24 ##実際のサイズに合わせて変更

def main():

    # カメラの解像度を読み込む
    with open('./calib_files/frameSize.pkl', 'rb') as f:
        frameSize = pickle.load(f)
        print(f"Loaded frame size: {frameSize}")

    # 交点の精度を設定
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)

    # Prepare object points (3D points in real world space)
    objp = np.zeros((CHESSBOARDSIZE[0] * CHESSBOARDSIZE[1], 3), np.float32)
    objp[:, :2] = np.mgrid[0:CHESSBOARDSIZE[0], 0:CHESSBOARDSIZE[1]].T.reshape(-1, 2)

    # チェスボードの交点のサイズ(mm)
    objp = objp * SIZE_OF_CHESSBOARD_SQUARES_MM

    objpoints = []  # 3D points in real world space
    imgpoints = []  # 2D points in image plane

    images = glob.glob('./images/*.png')

    for image in images:
        print(image)
        img = cv2.imread(image)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        # 画像を表示
        # cv2.imshow("img", gray)
        # key = cv2.waitKey(1)  # キー入力を待機
        # if key == 27:
        #     exit()

        ret, corners = cv2.findChessboardCorners(gray, CHESSBOARDSIZE, None)
        print (ret, corners)
        # 交点が検出されたら、それをサブpixel精度にする
        if ret:
            objpoints.append(objp)
            corners2 = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)
            imgpoints.append(corners)

            # 交点を描画
            cv2.drawChessboardCorners(img, CHESSBOARDSIZE, corners2, ret)
            # 表示用に画像をリサイズ（640x480）
            display_img = cv2.resize(img, (640, 480))
            cv2.imshow('img', display_img)
            cv2.waitKey(1000)

    print('objpoints')
    print(len(objpoints))
    print('imgpoints')
    print(len(imgpoints))
    # 追加: チェスボードが検出されなかった場合は終了
    if len(objpoints) == 0 or len(imgpoints) == 0:
        print("エラー: チェスボードパターンが検出された画像がありません。キャリブレーションを中止します。")
        return

    cv2.destroyAllWindows()

    # カメラのキャリブレーション
    ret, cameraMatrix, dist, rvecs, tvecs = cv2.calibrateCamera(objpoints, imgpoints, frameSize, None, None)

    os.makedirs('./calib_files', exist_ok=True)

    pickle.dump((cameraMatrix, dist), open("./calib_files/calibration.pkl", "wb"))
    pickle.dump(cameraMatrix, open("./calib_files/cameraMatrix.pkl", "wb"))
    pickle.dump(dist, open("./calib_files/dist.pkl", "wb"))

    pickle.dump(objpoints, open("./calib_files/objpoints.pkl", "wb"))
    pickle.dump(imgpoints, open("./calib_files/imgpoints.pkl", "wb"))

    pickle.dump(rvecs, open("./calib_files/rvecs.pkl", "wb"))
    pickle.dump(tvecs, open("./calib_files/tvecs.pkl", "wb"))

    print("Camera calibration completed and saved.")

if __name__ == "__main__":
    main()

