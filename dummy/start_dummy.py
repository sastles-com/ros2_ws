import sys, json, time, paho.mqtt.client as mqtt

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
    
    try:
        value = int(sys.argv[1])
    except:
        value = 1
    
    payload = json.dumps({"value": value})
    client.publish("response/start", payload)
    print(f"Published response/start with value: {value}")
    
    time.sleep(1)
    client.loop_stop()
    client.disconnect()

if __name__ == "__main__":
    main()
