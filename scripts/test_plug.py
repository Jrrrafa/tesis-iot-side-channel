import time, json, random
from datetime import datetime, timezone
from paho.mqtt.client import Client, CallbackAPIVersion

BROKER = "127.0.0.1"           
TOPIC_DATA = "tele/poweliteA/SENSOR"
TOPIC_CTRL = "control/poweliteA/label"   

c = Client(client_id="fake-plug", callback_api_version=CallbackAPIVersion.VERSION2)
c.connect(BROKER, 1883, 60)

pf, V = 0.92, 230.0
mode = "benign"
t0 = time.time()
print("Publicando 1 Hz a", BROKER)

while True:
    base = 3.5 if mode == "benign" else 7.5
    P = max(0.5, random.gauss(base, 0.25))
    I = P / V
    S = P / pf
    Q = (S**2 - P**2) ** 0.5

    payload = {
        "Time": datetime.now(timezone.utc).isoformat(),
        "ENERGY": {
            "Power": round(P, 3),
            "Voltage": round(V, 1),
            "Current": round(I, 4),
            "Factor": round(pf, 3),
            "ApparentPower": round(S, 3),
            "ReactivePower": round(Q, 3),
            "Today": 0.0, "Total": 0.0
        }
    }
    c.publish(TOPIC_DATA, json.dumps(payload), qos=0, retain=False)

    if int(time.time() - t0) % 60 == 0:
        mode = "attack" if mode == "benign" else "benign"
        c.publish(TOPIC_CTRL, mode, qos=0)
    time.sleep(1)