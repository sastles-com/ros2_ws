import numpy as np
import math
import cv2
import pandas as pd
import json



class Meter:
    def init(self, template):
        print(template)
        self.div_angle = 50
        """メーター設定の初期化"""
        self.name = template["name"]
        self.type = template["type"]
        self.shape = template["shape"]
        self.measuring = False
        self.isDetect = False
        if self.shape == "circle":
            self.center = (
                int(template["center"]["x"]),
                int(template["center"]["y"])
            )
            self.radius = int(template["radius"])
            self.ratio = float(template.get("ratio", 1.0))
        elif self.shape == "bar":
            self.top_left = (
                int(template["top_left"]["x"]),
                int(template["top_left"]["y"])
            )
            self.bottom_right = (
                int(template["bottom_right"]["x"]),
                int(template["bottom_right"]["y"])
            )
        
        # メーターの最小値と最大値
        circ_data = template.get("circumference", {})
        # 文字列の場合は辞書に変換
        if isinstance(circ_data, str):
            try:
                circ_data = json.loads(circ_data)
                print("JSON文字列から変換された辞書:", circ_data)
            except json.JSONDecodeError as e:
                print(f"JSONデコードエラー: {e}")
                circ_data = {}  # デコードに失敗した場合は空の辞書をデフォルト値とする
        else:
            # 既に辞書またはリストの場合はそのまま使用
            print("既に辞書/リスト形式:", type(circ_data))
    
        # データ型に応じた適切な変換
        if isinstance(circ_data, list):
            # リストの場合は各要素が辞書かどうかチェック
            if all(isinstance(item, dict) for item in circ_data):
                # 辞書のリストならそのままDataFrame化
                self.circumference_df = pd.DataFrame(circ_data)
            else:
                # 単純なリスト（値のみ）の場合は列名を付与
                self.circumference_df = pd.DataFrame({"value": circ_data})
        elif isinstance(circ_data, dict):
            # 辞書の場合は1行のDataFrameに変換
            self.circumference_df = pd.DataFrame([circ_data])
        else:
            # その他の型（数値など）は単一値として扱う
            self.circumference_df = pd.DataFrame({"value": [circ_data]})
        # valueカラムが存在する場合、それでソート
        if 'value' in self.circumference_df.columns:
            self.circumference_df = self.circumference_df.sort_values('value')
            print("circumference_dfをvalueでソート:")
            # ソート済みデータをfor文で表示
            for index, row in self.circumference_df.iterrows():
                print(f"\tindex: {index}, data: {dict(row)}")
        else:
            print("circumference_df (valueカラムなし):")
            # valueカラムがない場合はそのまま表示
            for index, row in self.circumference_df.iterrows():
                print(f"\tindex: {index}, data: {dict(row)}")

        #  self.div_angle分割して，各角度に対応する値を計算
        # valueの最小値と最大値とその時の座標を角度で取得
        self.min_value = self.circumference_df["value"].min()
        self.max_value = self.circumference_df["value"].max()

        if self.shape == "circle":
            # 円形メーターの場合の角度計算処理
            # min_valueに対応する行を取得
            min_value_row = self.circumference_df.loc[self.circumference_df["value"] == self.min_value].iloc[0]
            
            # min_valueの位置から角度を計算
            min_value_x = min_value_row['position']['x']
            min_value_y = min_value_row['position']['y']
            dx = min_value_x - self.center[0]
            dy = min_value_y - self.center[1]
            min_angle_rad = math.atan2(dy, dx)
            min_angle_deg = math.degrees(min_angle_rad)

            # 角度を0-360の範囲に正規化
            if min_angle_deg < 0:
                min_angle_deg += 360
                
            print(f"最小値の座標: ({min_value_x}, {min_value_y}), 角度: {min_angle_deg:.2f}度")
            
            # max_valueに対応する行を取得して角度を計算
            max_value_row = self.circumference_df.loc[self.circumference_df["value"] == self.max_value].iloc[0]
            max_value_x = max_value_row['position']['x']
            max_value_y = max_value_row['position']['y']
            dx = max_value_x - self.center[0]
            dy = max_value_y - self.center[1]
            max_angle_rad = math.atan2(dy, dx)
            max_angle_deg = math.degrees(max_angle_rad)
            
            # 角度を0-360の範囲に正規化
            if max_angle_deg < 0:
                max_angle_deg += 360
                
            print(f"最大値の座標: ({max_value_x}, {max_value_y}), 角度: {max_angle_deg:.2f}度")
            
            # 角度のリストを作成
            value_list = np.linspace(self.min_value, self.max_value,  self.div_angle)
            # min_angleからmax_angleまで self.div_angle分割した角度のリストを作成
            angle_degrees = np.linspace(min_angle_deg, max_angle_deg,  self.div_angle)

            
            # 各角度に対応する座標を計算
            x_coords = []
            y_coords = []

            for angle_deg in angle_degrees:
                # ラジアンに変換
                angle_rad = math.radians(angle_deg)
                # メーター円周上の座標を計算
                x = self.center[0] + self.radius * math.cos(angle_rad)
                y = self.center[1] + self.radius * math.sin(angle_rad)
                x_coords.append(int(x))
                y_coords.append(int(y))

            # 角度、座標、値を含むDataFrameを作成
            angle_data = {
                'angle_deg': angle_degrees,
                'x': x_coords,
                'y': y_coords,
                'value': value_list
            }
            self.angle_list = pd.DataFrame(angle_data)

        elif self.shape == "bar":
            # 棒状メーターの場合の直線計算処理
            # min_valueとmax_valueに対応する位置を取得
            min_value_row = self.circumference_df.loc[self.circumference_df["value"] == self.min_value].iloc[0]
            max_value_row = self.circumference_df.loc[self.circumference_df["value"] == self.max_value].iloc[0]
            
            min_value_x = min_value_row['position']['x']
            min_value_y = min_value_row['position']['y']
            max_value_x = max_value_row['position']['x']
            max_value_y = max_value_row['position']['y']
            
            print(f"棒状メーター - 最小値の座標: ({min_value_x}, {min_value_y})")
            print(f"棒状メーター - 最大値の座標: ({max_value_x}, {max_value_y})")
            
            # 直線上の点を等間隔に配置
            value_list = np.linspace(self.min_value, self.max_value, self.div_angle)
            x_coords = np.linspace(min_value_x, max_value_x, self.div_angle)
            y_coords = np.linspace(min_value_y, max_value_y, self.div_angle)
            
            # 位置、値を含むDataFrameを作成
            position_data = {
                'x': [int(x) for x in x_coords],
                'y': [int(y) for y in y_coords],
                'value': value_list
            }
            self.angle_list = pd.DataFrame(position_data)

        print(self.angle_list.head())  # 最初の5行を表示



    def read(self, image, offset=[0,0], debug_display=True):
        """画像からメーター値を算出し、デバッグ表示を行う
        
        Args:
            image: 解析対象の画像
            offset: 元画像からのオフセット [x, y]
            debug_display: デバッグ表示を行うかどうか
        """
        if not self.measuring:
            print(f"計測停止中: メーター {self.name} はスキップします")
            return False, -1
        
        detected_value = -1
        detected_index = -1
        debug_img = image.copy()  # 描画用にコピーを作成

        try:
            if self.shape == "circle":
                # オフセットの確認と設定
                if offset is None:
                    print(f"警告: 円形メーター {self.name} にはオフセットが必要です")
                    return False, -1
                
                # 計測点の座標と値を画像に重畳表示
                all_points = []  # 全ての点の情報を保存
                
                # 角度リストの各点を処理
                for index, row in self.angle_list.iterrows():
                    # オフセット反映後の座標
                    x = int(row['x']) - offset[0]
                    y = int(row['y']) - offset[1]
                    
                    # 画像の範囲内かチェック
                    if 0 <= y < image.shape[0] and 0 <= x < image.shape[1]:
                        # ピクセル値を取得
                        if len(image.shape) == 2:  # グレースケール画像
                            pixel_value = image[y, x]
                            luminance = pixel_value / 255.0
                        else:  # カラー画像
                            pixel_value = image[y, x]
                            b, g, r = int(pixel_value[0]), int(pixel_value[1]), int(pixel_value[2])
                            luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
                        
                        # 点の情報を保存
                        all_points.append({
                            'index': index,
                            'x': x,
                            'y': y,
                            'value': row['value'],
                            'luminance': luminance,
                            'angle': row['angle_deg']
                        })
                        
                        # デバッグ表示用に全ての点を緑の丸で表示
                        if debug_display:
                            cv2.circle(debug_img, (x, y), 2, (0, 80, 0), -1)
                            
                            # 10度ごとに値を表示（全ての値を表示すると煩雑になるため）
                            if index % 5 == 0:
                                cv2.putText(debug_img, f"{row['value']:.1f}", (x-15, y-5), 
                                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
                        
                        # 閾値判定（暗い点＝針の位置を検出）
                        # if luminance > 0.7 and detected_index == -1:  # 最初の検出点のみ記録
                        if luminance > 0.7:  # 最初の検出点のみ記録
                            detected_index = index
                            detected_value = row['value']
                            
                            # 検出点を赤い丸で強調表示
                            if debug_display:
                                cv2.circle(debug_img, (x, y), 5, (0, 0, 255), -1)
                                cv2.putText(debug_img, f"{row['value']:.1f}", (x+10, y), 
                                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
                        else:
                            pass
                # メーターの中心と円周を描画
                if debug_display:
                    # オフセット調整後の中心座標
                    center_x = self.center[0] - offset[0]
                    center_y = self.center[1] - offset[1]
                    
                    # 中心点を青い丸で表示
                    cv2.circle(debug_img, (center_x, center_y), 5, (255, 0, 0), -1)
                    
                    # 円周を白い円で表示
                    cv2.circle(debug_img, (center_x, center_y), self.radius, (255, 255, 255), 1)
                    
                    # メーターの名前と検出値を表示
                    cv2.putText(debug_img, f"{self.name}: {detected_value:.2f}", (10, 30), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
                    
                    # メーターの値域を表示
                    cv2.putText(debug_img, f"{self.min_value:.1f} - {self.max_value:.1f}", (10, 60), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
                    
                    # デバッグ画像を表示
                    # cv2.imshow(self.name, debug_img)
                    # cv2.waitKey(1)
                
                # 検出結果を返す
                if detected_index != -1:
                    print(f"メーター {self.name} の検出値: {detected_value:.2f}")
                    return True, detected_value
                else:
                    print(f"メーター {self.name} で針の検出ができませんでした")
                    return False, -1
                    
            elif self.shape == "bar":
                # バー型メーターの処理
                if offset is None:
                    print(f"警告: 棒状メーター {self.name} にはオフセットが必要です")
                    return False, -1
                
                # 計測点の座標と値を画像に重畳表示
                all_points = []  # 全ての点の情報を保存
                
                # 直線上の各点を処理
                for index, row in self.angle_list.iterrows():
                    # オフセット反映後の座標
                    x = int(row['x']) - offset[0]
                    y = int(row['y']) - offset[1]
                    
                    # 画像の範囲内かチェック
                    if 0 <= y < image.shape[0] and 0 <= x < image.shape[1]:
                        # ピクセル値を取得
                        if len(image.shape) == 2:  # グレースケール画像
                            pixel_value = image[y, x]
                            luminance = pixel_value / 255.0
                        else:  # カラー画像
                            pixel_value = image[y, x]
                            b, g, r = int(pixel_value[0]), int(pixel_value[1]), int(pixel_value[2])
                            luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
                        
                        # 点の情報を保存
                        all_points.append({
                            'index': index,
                            'x': x,
                            'y': y,
                            'value': row['value'],
                            'luminance': luminance
                        })
                        
                        # デバッグ表示用に全ての点を緑の丸で表示
                        if debug_display:
                            cv2.circle(debug_img, (x, y), 2, (0, 80, 0), -1)
                            
                            # 一定間隔で値を表示
                            if index % 5 == 0:
                                cv2.putText(debug_img, f"{row['value']:.1f}", (x-15, y-10), 
                                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
                        
                        # 閾値判定（暗い点＝針の位置を検出）
                        if luminance > 0.7:  # 明るい点を検出
                            detected_index = index
                            detected_value = row['value']
                            
                            # 検出点を赤い丸で強調表示
                            if debug_display:
                                cv2.circle(debug_img, (x, y), 5, (0, 0, 255), -1)
                                cv2.putText(debug_img, f"{row['value']:.1f}", (x+10, y), 
                                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
                
                # 棒状メーターの領域を描画
                if debug_display:
                    # オフセット調整後の領域座標
                    top_left_x = self.top_left[0] - offset[0]
                    top_left_y = self.top_left[1] - offset[1]
                    bottom_right_x = self.bottom_right[0] - offset[0]
                    bottom_right_y = self.bottom_right[1] - offset[1]
                    
                    # 矩形領域を白い線で表示
                    cv2.rectangle(debug_img, (top_left_x, top_left_y), 
                                 (bottom_right_x, bottom_right_y), (255, 255, 255), 1)
                    
                    # 測定ラインを緑の線で表示
                    if len(all_points) >= 2:
                        start_point = (all_points[0]['x'], all_points[0]['y'])
                        end_point = (all_points[-1]['x'], all_points[-1]['y'])
                        cv2.line(debug_img, start_point, end_point, (0, 255, 0), 2)
                    
                    # メーターの名前と検出値を表示
                    cv2.putText(debug_img, f"{self.name}: {detected_value:.2f}", (10, 30), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
                    
                    # メーターの値域を表示
                    cv2.putText(debug_img, f"{self.min_value:.1f} - {self.max_value:.1f}", (10, 60), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
                    
                    # デバッグ画像を表示
                    # cv2.imshow(self.name, debug_img)
                    # cv2.waitKey(1)
                
                # 検出結果を返す
                if detected_index != -1:
                    print(f"棒状メーター {self.name} の検出値: {detected_value:.2f}")
                    return True, detected_value
                else:
                    print(f"棒状メーター {self.name} で針の検出ができませんでした")
                    return False, -1
                    
            else:
                print(f"未対応のメーター形状: {self.shape}")
                return False, -1
                
        except Exception as e:
            print(f"メーター {self.name} の処理エラー: {e}")
            import traceback
            traceback.print_exc()
            return False, -1

    def getValue(self):
        result = float(self.value * (self.max_value-self.min_value)/len(self.deg_list))
        return result

        # # エラーの原因: detected_valueが初期化されていない可能性
        # detected_value = -1  # デフォルト値を設定
        
        # # 以下は既存のコード
        # for vi, p in enumerate(self.pixels):
        #     if p == True:
        #         detected_value = vi
        #         break
        
        # # 値の範囲チェックと変換処理
        # if detected_value >= 0:
        #     # 既存の処理
        #     return detected_value  # または計算結果
        # else:
        #     return -1  # 検出失敗時の値


