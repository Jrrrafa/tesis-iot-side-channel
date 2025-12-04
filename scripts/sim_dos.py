#!/usr/bin/env python3
import threading
import time
import socket
import sys
import csv
import signal
from datetime import datetime

try:
    import requests
except Exception as e:
    print("Instala 'requests' (pip3 install requests)")
    raise e

try:
    import paho.mqtt.client as mqtt
    PAHO_AVAILABLE = True
except Exception:
    PAHO_AVAILABLE = False

# --- Target ---
TARGET_HOST = "192.168.100.44"       # IP del dispositivo
TARGET_PORT = 8080                   # Puerto

# --- Carga ---
DURATION = 1500                       # Duración total de la prueba (segundos)
THREADS = 100                        # Número de hilos
RPS_PER_THREAD = 1000.0               # Requests por segundo por hilo

# --- MQTT ---
MQTT_BROKER = "192.168.100.128"      # IP del broker MQTT
MQTT_PORT = 1883
MQTT_TOPIC = "control/poweliteA/label"
MQTT_CLIENT_ID = "pc_load_sim"
MQTT_QOS = 1
MQTT_RETAIN = False
MQTT_PUBLISH_WAIT = 3.0

# --- Otros ---
OUTPUT_CSV = "load_results.csv"
ALLOWED_PREFIXES = ("127.", "localhost", "10.", "192.168.", "172.")  # Seguridad
# ============================================================

stop_event = threading.Event()

# ---------- Validación de target ----------
def is_allowed_target(host):
    try:
        h = host.lower()
        if h == "localhost" or h.startswith("127."):
            return True
        for p in ALLOWED_PREFIXES:
            if h.startswith(p):
                return True
        ip = socket.gethostbyname(host)
        for p in ("10.", "172.", "192.168."):
            if ip.startswith(p):
                return True
    except Exception:
        pass
    return False

# ---------- MQTT publisher ----------
class MqttPublisher:
    def __init__(self, broker_host, broker_port=1883, client_id="pc_load_marker",
                 qos=MQTT_QOS, retain=MQTT_RETAIN):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.client_id = client_id
        self.qos = qos
        self.retain = retain
        self._client = None
        self._lock = threading.Lock()
        self._connected = False

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected = True
            print(f"[MQTT] conectado a {self.broker_host}:{self.broker_port}")
        else:
            print(f"[MQTT] conexión fallo rc={rc}")

    def init(self):
        if not PAHO_AVAILABLE:
            print("[MQTT] paho-mqtt no disponible.")
            return False
        with self._lock:
            if self._client:
                return True
            self._client = mqtt.Client(client_id=self.client_id, protocol=mqtt.MQTTv311)
            self._client.on_connect = self._on_connect
            try:
                self._client.connect(self.broker_host, self.broker_port, 60)
                self._client.loop_start()
                start = time.time()
                while not self._connected and time.time() - start < 5:
                    time.sleep(0.1)
                if not self._connected:
                    print("[MQTT] warning: no se confirmó conexión en 5s")
                return True
            except Exception as e:
                print("[MQTT] error al conectar:", e)
                self._client = None
                return False

    def publish(self, topic, payload, wait=True):
        if not PAHO_AVAILABLE:
            return False
        if not self._client and not self.init():
            return False
        with self._lock:
            try:
                info = self._client.publish(topic, payload=payload, qos=self.qos, retain=self.retain)
                if wait:
                    info.wait_for_publish(timeout=MQTT_PUBLISH_WAIT)
                print(f"[MQTT] publicado '{payload}' en {topic}")
                return True
            except Exception as e:
                print("[MQTT] publish error:", e)
                return False

    def close(self):
        if not PAHO_AVAILABLE:
            return
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except Exception:
            pass
        finally:
            self._client = None

# ---------- Worker ----------
def worker_load(target_url, duration, rps, results_queue, worker_id):
    sess = requests.Session()
    end_time = time.time() + duration
    time.sleep(0.01 * (worker_id % 10))  # jitter
    sleep_interval = 1.0 / rps if rps > 0 else 1.0
    sent = ok = err = 0
    while not stop_event.is_set() and time.time() < end_time:
        t0 = time.time()
        try:
            r = sess.get(target_url, timeout=4)
            sent += 1
            if 200 <= r.status_code < 300:
                ok += 1
            else:
                err += 1
        except Exception:
            sent += 1
            err += 1
        elapsed = time.time() - t0
        to_sleep = sleep_interval - elapsed
        if to_sleep > 0:
            time.sleep(to_sleep)
    results_queue.put({"worker_id": worker_id, "sent": sent, "ok": ok, "err": err})

# ---------- Señales ----------
def signal_handler(sig, frame):
    print("\n[MAIN] Señal recibida, deteniendo...")
    stop_event.set()

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# ---------- Main ----------
def main():
    if not is_allowed_target(TARGET_HOST):
        print("ERROR: target no permitido por seguridad. Usa un host local/privado.")
        sys.exit(1)

    target_url = f"http://{TARGET_HOST}:{TARGET_PORT}/"
    print(f"[MAIN] Objetivo: {target_url} | duración={DURATION}s | threads={THREADS} | rps/hilo={RPS_PER_THREAD}")

    mqtt_pub = None
    if MQTT_BROKER:
        mqtt_pub = MqttPublisher(broker_host=MQTT_BROKER,
                                 broker_port=MQTT_PORT,
                                 client_id=MQTT_CLIENT_ID)
        mqtt_pub.init()
        mqtt_pub.publish(MQTT_TOPIC, "attack", wait=True)

    from queue import Queue
    results_q = Queue()

    # lanzar hilos
    workers = []
    for i in range(THREADS):
        th = threading.Thread(target=worker_load, args=(target_url, DURATION, RPS_PER_THREAD, results_q, i), daemon=True)
        workers.append(th)
        th.start()

    # esperar terminación
    start = time.time()
    try:
        while time.time() - start < DURATION and not stop_event.is_set():
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop_event.set()

    stop_event.set()
    for th in workers:
        th.join(timeout=2)

    # recolectar métricas
    total_sent = total_ok = total_err = 0
    rows = []
    while not results_q.empty():
        m = results_q.get()
        rows.append(m)
        total_sent += m["sent"]
        total_ok += m["ok"]
        total_err += m["err"]

    if mqtt_pub:
        mqtt_pub.publish(MQTT_TOPIC, "benign", wait=True)
        mqtt_pub.close()

    ts = datetime.now().isoformat(timespec="seconds")
    try:
        with open(OUTPUT_CSV, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", ts])
            writer.writerow(["target", target_url])
            writer.writerow(["duration_s", DURATION])
            writer.writerow(["threads", THREADS])
            writer.writerow(["rps_per_thread", RPS_PER_THREAD])
            writer.writerow([])
            writer.writerow(["worker_id", "sent", "ok", "err"])
            for r in rows:
                writer.writerow([r["worker_id"], r["sent"], r["ok"], r["err"]])
            writer.writerow([])
            writer.writerow(["total_sent", total_sent])
            writer.writerow(["total_ok", total_ok])
            writer.writerow(["total_err", total_err])
        print(f"[MAIN] métricas guardadas en {OUTPUT_CSV}")
    except Exception as e:
        print("[MAIN] error guardando CSV:", e)

    print(f"[MAIN] Finalizado: total_sent={total_sent}, ok={total_ok}, err={total_err}")

if __name__ == "__main__":
    main()
