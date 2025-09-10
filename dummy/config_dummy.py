import json
import time
import paho.mqtt.client as mqtt

def main():
    # config.jsonを読み込み
    with open("config.json", "r", encoding="utf-8") as f:
        config_data = json.load(f)
    
    # MQTT接続情報をconfigから取得
    broker = config_data["mqtt"]["host"]
    port = int(config_data["mqtt"]["port"])
    
    # MQTTクライアントを作成して接続
    client = mqtt.Client()
    client.connect(broker, port, 60)
    client.loop_start()
    
    # 改行・空白を除去してコンパクトなJSON文字列に変換
    message = json.dumps(config_data, ensure_ascii=False, separators=(',', ':'))
    client.publish("config", message)
    print("Published config to 'config' topic.")
    
    time.sleep(1)
    client.loop_stop()
    client.disconnect()

if __name__ == "__main__":
    main()
