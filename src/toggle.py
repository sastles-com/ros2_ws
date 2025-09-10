# import paho.mqtt.client as mqtt
# import json
# import sys

# def on_connect(client, userdata, flags, rc):
#     if rc == 0:
#         print("Connected to MQTT broker")
#         # 接続成功後にトグルメッセージを送信
#         client.publish("request/toggle", json.dumps({"value": True}))
#         print("Sent toggle request")
#     else:
#         print(f"Failed to connect with result code {rc}")

# def main():
#     try:
#         # MQTTクライアントの設定
#         client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
#         client.on_connect = on_connect

#         # 設定ファイルの読み込み
#         try:
#             with open('config.json', 'r') as f:
#                 config = json.load(f)
#                 mqtt_config = config.get('mqtt', {})
#                 host = mqtt_config.get('host', 'localhost')
#                 port = int(mqtt_config.get('port', 1883))
#         except Exception as e:
#             print(f"Failed to load config.json, using defaults: {e}")
#             host = 'localhost'
#             port = 1883

#         print(f"Connecting to MQTT broker at {host}:{port}")
#         client.connect(host, port, 60)
#         client.loop_start()

#         # 少し待ってから終了
#         import time
#         time.sleep(1)
        
#         client.disconnect()
#         client.loop_stop()

#     except Exception as e:
#         print(f"Error: {e}")
#         sys.exit(1)

# if __name__ == "__main__":
#     main()
import requests
import json
import sys

def main():
    try:
        # configファイルからRESTAPI設定を読み込み
        with open('config.json', 'r') as f:
            config = json.load(f)
            rest_config = config.get('RestAPI', {})
            host = rest_config.get('host', 'localhost')
            port = rest_config.get('port', '8000')

        # URLの構築
        url = f"http://{host}:{port}/request/toggle"
        print(f"Sending toggle request to: {url}")

        # GETリクエストを送信
        response = requests.get(url)
        
        # レスポンスの確認
        if response.status_code == 200:
            result = response.json()
            status = "Started" if result.get('value', False) else "Stopped"
            print(f"Toggle successful. Status: {status}")
            print(f"Response: {result}")
        else:
            print(f"Request failed with status code: {response.status_code}")
            print(f"Error: {response.text}")

    except FileNotFoundError:
        print("Error: config.json not found")
        sys.exit(1)
    except json.JSONDecodeError:
        print("Error: Invalid JSON in config file")
        sys.exit(1)
    except requests.RequestException as e:
        print(f"Network error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()