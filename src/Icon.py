import cv2

class Icon:
    def init(self, template, threshold, offset, grayscale_flg, _):
        """アイコン設定の初期化"""
        self.name = template["name"]
        self.type = template["type"]
        self.threshold = threshold
        self.grayscale_flg = grayscale_flg
        self.isDetect = False

        # 検出領域の設定（整数に変換）
        self.area_top_left = (
            int(template["top_left"]["x"] - offset),
            int(template["top_left"]["y"] - offset)
        )
        self.area_bottom_right = (
            int(template["bottom_right"]["x"] + offset),
            int(template["bottom_right"]["y"] + offset)
        )

        # テンプレート画像の読み込みと処理
        try:
            template_image = cv2.imread('image.jpg')
            if template_image is None:
                raise ValueError("Failed to load template image")

            # オリジナルのクリップ領域
            original_clip = template_image[
                int(template["top_left"]["y"]):int(template["bottom_right"]["y"]),
                int(template["top_left"]["x"]):int(template["bottom_right"]["x"])
            ]

            # オリジナルのクリップ画像を保存
            clip_filename = f"template_{self.name}.jpg"
            cv2.imwrite(clip_filename, original_clip)
            print(f'Saved template clip: {clip_filename}')

            # テンプレートの設定
            self.template = original_clip
            if self.grayscale_flg:
                self.template = cv2.cvtColor(self.template, cv2.COLOR_BGR2GRAY)
                # グレースケールのテンプレート画像も保存c
                gray_filename = f"template_{self.name}_gray.jpg"
                cv2.imwrite(gray_filename, self.template)
                print(f'Saved grayscale template: {gray_filename}')

            print(f'Initialized icon: {self.name}')
            print(f'Detection area: {self.area_top_left} to {self.area_bottom_right}')
            print(f'Template size: {self.template.shape}')

        except Exception as e:
            print(f"Error initializing template for {self.name}: {e}")
            raise

    def detect(self, img):
        """画像からアイコンを検出"""
        if not self.measuring:
            print(f"Measurement stopped, skipping detection for {self.name}")
            return False

        try:
            # グレースケール変換（必要な場合）
            if self.grayscale_flg:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # テンプレートマッチング実行
            result = cv2.matchTemplate(img, self.template, cv2.TM_CCOEFF_NORMED)
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

            # 検出判定
            self.isDetect = max_val >= self.threshold

            if self.isDetect:
                # 検出位置の更新
                self.top_left = (
                    max_loc[0] + self.area_top_left[0],
                    max_loc[1] + self.area_top_left[1]
                )
                self.bottom_right = (
                    self.top_left[0] + self.template.shape[1],
                    self.top_left[1] + self.template.shape[0]
                )

            print(f'\t{self.name} detection score: {max_val:.3f} (threshold: {self.threshold})')
            return self.isDetect

        except Exception as e:
            print(f"Error in detection for {self.name}: {e}")
            return False