#!/usr/bin/env python
"""
benchmark_inference.py

Mide la latencia promedio y el uso de memoria del pipeline de inferencia
(extracción de características + normalización + predicción LightGBM).
"""

import os
import time
import numpy as np
import pandas as pd
import lightgbm as lgb
import joblib
import psutil

# --------------------------------------------------
# CONFIGURACIÓN
# --------------------------------------------------
DATA_CSV    = "../data/orangepi_all.csv"     # ruta a tu CSV crudo remuestreado
MODEL_PATH  = "../models/lgb_model.txt"    # ajusta a donde guardaste tu modelo
SCALER_PATH = "../models/scaler.pkl"       # ajusta a donde guardaste tu scaler

FS = 0.5          # Hz (0.5 → una muestra cada 2 s)
WINDOW_S = 120    # segundos por ventana
STRIDE_S = 60     # solapamiento de 50 %

WINDOW_SAMPLES = int(FS * WINDOW_S)   # 60
STRIDE_SAMPLES = int(FS * STRIDE_S)   # 30

N_ITERS = 1000    # número de inferencias para el benchmark


# --------------------------------------------------
# FUNCIÓN DE FEATURES (MISMA LÓGICA QUE EN EL NOTEBOOK)
# --------------------------------------------------
def extract_features(window):
    w = np.asarray(window, dtype=np.float32)

    mean = np.mean(w)
    std = np.std(w)
    min_v = np.min(w)
    max_v = np.max(w)
    median = np.median(w)
    range_v = max_v - min_v

    q25, q75 = np.percentile(w, [25, 75])
    iqr = q75 - q25

    energy = np.mean(w ** 2)
    cv = std / (mean + 1e-6)

    slope = (w[-1] - w[0]) / len(w)
    diff = np.diff(w)
    mean_abs_diff = np.mean(np.abs(diff))
    std_diff = np.std(diff)
    max_abs_diff = np.max(np.abs(diff))

    pct_high = np.mean(w > mean + std)
    pct_low  = np.mean(w < mean - std)

    centered = w - mean
    zero_crossings = np.sum((centered[:-1] * centered[1:]) < 0)

    if len(w) >= 3:
        peaks = np.sum((w[1:-1] > w[:-2]) & (w[1:-1] > w[2:]))
    else:
        peaks = 0

    normalized_range = range_v / (mean + 1e-6)
    ratio_max_min = max_v / (min_v + 1e-6)

    return np.array([
        mean, std, min_v, max_v, median, range_v,
        q25, q75, iqr,
        energy, cv,
        slope,
        mean_abs_diff, std_diff, max_abs_diff,
        pct_high, pct_low,
        zero_crossings, peaks,
        normalized_range, ratio_max_min
    ], dtype=np.float32)


# --------------------------------------------------
# SEGMENTACIÓN EN VENTANAS
# --------------------------------------------------
def segment_by_windows(df, value_col="Current"):
    values = df[value_col].values.astype(np.float32)
    windows = []

    for start in range(0, len(values) - WINDOW_SAMPLES, STRIDE_SAMPLES):
        end = start + WINDOW_SAMPLES
        w = values[start:end]
        windows.append(w)

    return np.array(windows, dtype=np.float32)


def main():
    print("=== Benchmark de inferencia LightGBM ===")

    # --------------------------------------
    # Cargar datos crudos
    # --------------------------------------
    print(f"Cargando CSV: {DATA_CSV}")
    df = pd.read_csv(DATA_CSV)

    # Asegurar orden temporal
    df["Time"] = pd.to_datetime(df["Time"])
    df = df.sort_values(["Device", "Time"]).reset_index(drop=True)

    # Filtramos, por ejemplo, un solo dispositivo para el benchmark
    device = df["Device"].iloc[0]
    df_dev = df[df["Device"] == device].reset_index(drop=True)
    print(f"Usando dispositivo: {device}, muestras: {len(df_dev)}")

    # --------------------------------------
    # Construir ventanas
    # --------------------------------------
    windows = segment_by_windows(df_dev, value_col="Current")
    if len(windows) == 0:
        print("⚠ No se generaron ventanas. Revisa WINDOW_S, STRIDE_S y el tamaño del CSV.")
        return

    print(f"Ventanas disponibles: {len(windows)} (tamaño cada ventana: {WINDOW_SAMPLES})")

    # --------------------------------------
    # Cargar modelo y scaler
    # --------------------------------------
    print(f"Cargando modelo LightGBM desde: {MODEL_PATH}")
    model = lgb.Booster(model_file=MODEL_PATH)

    print(f"Cargando scaler desde: {SCALER_PATH}")
    scaler = joblib.load(SCALER_PATH)

    # --------------------------------------
    # Medir memoria base
    # --------------------------------------
    process = psutil.Process(os.getpid())
    mem_mb_before = process.memory_info().rss / (1024 ** 2)
    print(f"Memoria resid. ANTES del benchmark: {mem_mb_before:.2f} MB")

    # --------------------------------------
    # Warm-up (para evitar frío de JIT, caching, etc.)
    # --------------------------------------
    w0 = windows[0]
    f0 = extract_features(w0).reshape(1, -1)
    f0_scaled = scaler.transform(f0)
    _ = model.predict(f0_scaled)

    # --------------------------------------
    # Benchmark de latencia
    # --------------------------------------
    latencies_ms = []

    print(f"Iniciando benchmark con {N_ITERS} inferencias...")
    for i in range(N_ITERS):
        # Tomamos ventanas de forma cíclica
        w = windows[i % len(windows)]

        t0 = time.perf_counter()
        feats = extract_features(w).reshape(1, -1)
        feats_scaled = scaler.transform(feats)
        _ = model.predict(feats_scaled)
        t1 = time.perf_counter()

        lat_ms = (t1 - t0) * 1000.0
        latencies_ms.append(lat_ms)

    latencies_ms = np.array(latencies_ms)

    # --------------------------------------
    # Medir memoria después
    # --------------------------------------
    mem_mb_after = process.memory_info().rss / (1024 ** 2)

    # --------------------------------------
    # CPU snapshot (muy aproximado)
    # --------------------------------------
    # Nota: esto es orientativo; para algo más fino, usar htop/Task Manager.
    cpu_proc = process.cpu_percent(interval=1.0)  # % proceso (en ~1s)
    cpu_total = psutil.cpu_percent(interval=1.0)  # % CPU total sistema

    # --------------------------------------
    # Resultados
    # --------------------------------------
    print("\n=== Resultados del benchmark ===")
    print(f"Latencia media   : {latencies_ms.mean():.3f} ms")
    print(f"Latencia mediana : {np.median(latencies_ms):.3f} ms")
    print(f"Latencia mín     : {latencies_ms.min():.3f} ms")
    print(f"Latencia máx     : {latencies_ms.max():.3f} ms")

    print(f"\nMemoria resid. DESPUÉS del benchmark: {mem_mb_after:.2f} MB")
    print(f"Diferencia aproximada: {mem_mb_after - mem_mb_before:.2f} MB")

    print(f"\nUso de CPU (proceso) aprox.: {cpu_proc:.1f} %")
    print(f"Uso de CPU (total sistema) : {cpu_total:.1f} %")

    print("\nSugerencia: mientras corre este script, también puedes abrir el Administrador de tareas / htop y")
    print("ver visualmente el impacto en CPU y RAM para reportarlo en la tesis.")


if __name__ == "__main__":
    main()