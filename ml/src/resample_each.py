import pandas as pd
import glob
import os

INPUT_FOLDER = "../data/raspberrypi/"

# Columnas numéricas
num_cols = ["Power", "Voltage", "Current", "PF", "Apparent", "Reactive", "Today", "Total"]

# Columnas categóricas
cat_cols = ["Device", "Label"]


def fill_gaps_device(g, target_step=2.0, gap_threshold=3.0):

    g = g.sort_index()
    rows = []
    times = g.index.to_list()

    for i in range(len(g) - 1):
        curr = g.iloc[i]
        next_ = g.iloc[i + 1]
        t_curr = times[i]
        t_next = times[i + 1]

        # 1) Añadir SIEMPRE la fila REAL actual con su Time
        row_real = curr.to_dict()
        row_real["Time"] = t_curr
        rows.append(row_real)

        # 2) Ver si hay hueco grande
        dt = (t_next - t_curr).total_seconds()

        if dt > gap_threshold:
            # cuántos puntos nuevos caben con paso ≈ 2s, sin tocar t_next
            n_new = int(dt // target_step) - 1
            if n_new > 0:
                for k in range(1, n_new + 1):
                    t_new = t_curr + pd.Timedelta(seconds=target_step * k)
                    frac = (t_new - t_curr).total_seconds() / dt  # 0..1

                    new_row = {}

                    # numéricos: interpolación lineal entre curr y next_
                    for col in num_cols:
                        v_curr = float(curr[col])
                        v_next = float(next_[col])
                        v_new = v_curr + frac * (v_next - v_curr)
                        new_row[col] = round(v_new, 3)

                    # categóricas: copiamos la de la fila actual
                    new_row["Device"] = curr["Device"]
                    new_row["Label"] = curr["Label"]

                    # Hz para los puntos nuevos → 0.5
                    new_row["Hz"] = 0.5

                    # Time del punto nuevo
                    new_row["Time"] = t_new

                    rows.append(new_row)

    # 3) Agregar la última fila REAL
    last = g.iloc[-1]
    row_last = last.to_dict()
    row_last["Time"] = times[-1]
    rows.append(row_last)

    # Construir DataFrame
    df_new = pd.DataFrame(rows)

    # Aseguramos que Time es datetime y ordenamos
    df_new["Time"] = pd.to_datetime(df_new["Time"])
    df_new = df_new.sort_values("Time").reset_index(drop=True)

    return df_new

pattern = os.path.join(INPUT_FOLDER, "*.csv")
files = glob.glob(pattern)

print("Archivos encontrados:")
for f in files:
    print(" -", f)

if not files:
    print("⚠ No se encontraron CSV en", INPUT_FOLDER)
    raise SystemExit(1)

for f in files:
    base = os.path.basename(f)

    if base.endswith("_resampled.csv"):
        print(f"Saltando (ya resampleado): {base}")
        continue

    print(f"\nProcesando archivo: {base}")

    # Separador
    df = pd.read_csv(f, sep=",")

    required = ["Time", "Device", "Label"]
    if not all(col in df.columns for col in required):
        print(f"⚠ {base} no tiene columnas requeridas: {required}")
        print("Columnas:", df.columns.tolist())
        continue

    # Time a datetime
    df["Time"] = pd.to_datetime(df["Time"], errors="coerce")
    df = df.dropna(subset=["Time"])

    # Asegurar columnas numéricas
    for col in num_cols:
        if col not in df.columns:
            print(f"⚠ Columna {col} faltante en {base}. Se rellena con 0.")
            df[col] = 0.0

    # Procesar por Device
    result_list = []
    for dev, g_dev in df.groupby("Device"):
        g_dev = g_dev.set_index("Time")
        df_filled = fill_gaps_device(g_dev)
        result_list.append(df_filled)

    df_res = pd.concat(result_list, ignore_index=True)

    # Redondear numéricos a 3 decimales
    df_res[num_cols] = df_res[num_cols].round(3)

    # Si alguna fila real no tenía Hz, le ponemos 0.5 por consistencia
    df_res["Hz"] = 0.5

    # Reordenar columnas
    column_order = [
        "Time", "Device", "Hz", "Power", "Voltage", "Current", "PF",
        "Apparent", "Reactive", "Today", "Total", "Label"
    ]
    df_res = df_res[column_order]

    # Formato Time = yyyy-MM-ddTHH:mm:ss
    df_res["Time"] = df_res["Time"].dt.strftime("%Y-%m-%dT%H:%M:%S")

    # Guardar
    name, ext = os.path.splitext(base)
    out_name = name + "_resampled.csv"
    out_path = os.path.join(INPUT_FOLDER, out_name)

    df_res.to_csv(out_path, index=False)
    print(f"✅ Archivo resampleado guardado: {out_path}")