import os
import numpy as np
import cv2
import pyocr
from PIL import Image
import sys

# TESSDATA_PREFIXが未設定の場合、設定を追加
if "TESSDATA_PREFIX" not in os.environ:
    os.environ["TESSDATA_PREFIX"] = "/usr/share/tesseract-ocr/5/tessdata"

class OCR:
    def init(self, template):
        """OCR設定の初期化"""
        self.result = 0
        self.name = template["name"]
        self.type = template["type"]  # 追加: OCRの型を設定
        self.measuring = False
        self.isDetect = False

        # 検出領域の設定
        self.top_left = (
            int(template["top_left"]["x"]),
            int(template["top_left"]["y"])
        )
        self.bottom_right = (
            int(template["bottom_right"]["x"]),
            int(template["bottom_right"]["y"])
        )

        # OCRツールの初期化チェック
        tools = pyocr.get_available_tools()
        if len(tools) == 0:
            raise RuntimeError("No OCR tool found")
        self.tool = tools[0]

        # テンプレート画像の読み込みと処理（必要なら利用）
        try:
            template_image = cv2.imread('image.jpg')
            if template_image is None:
                raise ValueError("Failed to load template image")

            original_clip = template_image[
                int(template["top_left"]["y"]):int(template["bottom_right"]["y"]),
                int(template["top_left"]["x"]):int(template["bottom_right"]["x"])
            ]
            clip_filename = f"template_{self.name}.jpg"
            cv2.imwrite(clip_filename, original_clip)
            print(f'Saved template clip: {clip_filename}')
            self.template = original_clip

        except Exception as e:
            print(f"Error initializing template for {self.name}: {e}")
            raise

    def read(self, image, offset=[0, 0], debug_display=False):
        """画像からテキストを読み取る"""
        if not self.measuring:
            print(f"Measurement stopped, skipping OCR for {self.name}")
            return False, -1

        try:
            # 画像の前処理
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            _, binary = cv2.threshold(gray, 140, 255, cv2.THRESH_BINARY)
            # _, binary = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY)
            binary = cv2.bitwise_not(binary)

            # OCR実行
            result = self.tool.image_to_string(
                Image.fromarray(binary),
                lang='eng',
                builder=pyocr.builders.DigitBuilder(tesseract_layout=6)
            )

            if debug_display:
                cv2.imshow(self.name, image)
                cv2.waitKey(1)

            if not result:
                self.isDetect = False
                self.result = 0
                print(f"\tOCR {self.name}: No digits detected")
                return False, 0
            else:
                self.isDetect = True
                self.result = int(result)
                print(f"\tOCR {self.name}: Detected value = {self.result}")
                return True, self.result

        except Exception as e:
            print(f"Error in OCR processing for {self.name}: {e}")
            return False, -1