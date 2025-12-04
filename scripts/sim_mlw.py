#!/usr/bin/env python3

import subprocess, time, sys, shutil, socket, math, multiprocessing, os
from datetime import datetime

DURATION = 1500                 # duración total (25 min)
CPU_WORKERS = 8                 # "workers" de carga CPU (se ajustan a núcleos reales)
CPU_DURATION = 1200             # duración de la carga CPU (s)
IPERF_TARGET = "192.168.100.128"    # servidor iperf3
IPERF_DURATION = 900            # duración iperf3 (s)
BANDWIDTH = "5M"                # ancho de banda iperf3

MQTT_BROKER = "192.168.100.128"             # broker MQTT
MQTT_TOPIC_LABEL = "control/poweliteA/label"

ALLOWED_PREFIXES = ("127.", "localhost", "10.", "192.168.", "172.")

try:
    import paho.mqtt.client as mqtt
    PAHO = True
except Exception:
    PAHO = False


def is_allowed_host(host):
    if host in ("localhost", "127.0.0.1"):
        return True
    try:
        ip = socket.gethostbyname(host)
    except Exception:
        return False
    return any(ip.startswith(p) for p in ALLOWED_PREFIXES)


def publish_label(broker, topic, label):
    if not broker:
        return
    if not PAHO:
        print("[WARN] paho-mqtt no instalado: omitiendo publish MQTT")
        return
    try:
        client = mqtt.Client()
        client.connect(broker, 1883, 60)
        client.loop_start()
        client.publish(topic, label, qos=0, retain=False)
        time.sleep(0.2)
        client.loop_stop()
        client.disconnect()
        print(f"[MQTT] Published '{label}' to {topic}")
    except Exception as e:
        print("[MQTT] Error publishing:", e)

def cpu_pulse_process(stop_time, period=0.1, busy_frac=0.9):

    x = 0.0
    while time.time() < stop_time:
        start = time.time()
        busy_end = start + period * busy_frac

        while time.time() < busy_end:
            x = math.sin(x) * math.cos(x) * math.tan(x)
            if x > 1e6 or x < -1e6:
                x = 0.0

        remaining = period - (time.time() - start)
        if remaining > 0:
            time.sleep(remaining)


def cpu_pulse_loop(workers, duration):
    stop_time = time.time() + duration
    max_procs = os.cpu_count() or 1
    n_procs = min(workers, max_procs)

    print(f"[CPU] usando {n_procs} procesos de carga (núcleos={max_procs})")

    procs = []
    for _ in range(n_procs):
        p = multiprocessing.Process(target=cpu_pulse_process, args=(stop_time,))
        p.start()
        procs.append(p)

    for p in procs:
        p.join(timeout=duration + 1)

    for p in procs:
        if p.is_alive():
            p.terminate()

def run_subprocess(cmd):
    try:
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[ERR] Failed to start {' '.join(cmd)}: {e}")
        return None


def wait_and_terminate(proc, timeout):
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            proc.terminate()
            time.sleep(1)
            if proc.poll() is None:
                proc.kill()
        except Exception:
            pass

def main():

    # Safety checks
    if MQTT_BROKER and not is_allowed_host(MQTT_BROKER):
        print("ERROR: Broker MQTT no permitido (usa IP privada).")
        sys.exit(1)

    if IPERF_TARGET and not is_allowed_host(IPERF_TARGET):
        print("ERROR: Servidor iperf3 no permitido (usa IP privada).")
        sys.exit(1)

    if not shutil.which("iperf3"):
        print("ERROR: iperf3 no instalado.")
        sys.exit(1)

    total_start = time.time()
    print(f"[START] Simulación - {datetime.utcnow().isoformat()}")

    if MQTT_BROKER:
        publish_label(MQTT_BROKER, MQTT_TOPIC_LABEL, "attack")

    iperf_cmd = ["iperf3", "-c", IPERF_TARGET, "-t", str(IPERF_DURATION), "-b", str(BANDWIDTH)]
    print(f"[NET] launching: {' '.join(iperf_cmd)}")
    p_iperf = run_subprocess(iperf_cmd)

    try:
        cpu_pulse_loop(CPU_WORKERS, CPU_DURATION)

        if p_iperf:
            wait_and_terminate(p_iperf, IPERF_DURATION + 5)

        remaining = DURATION - (time.time() - total_start)
        if remaining > 0:
            time.sleep(remaining)

    except KeyboardInterrupt:
        print("[INTERRUPT] Ctrl+C detectado, limpiando...")
        if p_iperf:
            p_iperf.terminate()

    finally:
        if MQTT_BROKER:
            publish_label(MQTT_BROKER, MQTT_TOPIC_LABEL, "benign")

        print(f"[END] Finalizado - {datetime.utcnow().isoformat()}")
        print(f"Total elapsed: {time.time() - total_start:.1f}s")


if __name__ == "__main__":
    main()