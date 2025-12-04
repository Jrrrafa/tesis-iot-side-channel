import pandas as pd
import glob
import os

path = "../data"

csv_files = glob.glob(os.path.join(path, "*.csv"))

print("Archivos encontrados:")
for f in csv_files:
    print(" -", f)

if not csv_files:
    print("⚠ No se encontraron CSV en", path)
    raise SystemExit(1)

dfs = []
for f in csv_files:
    # Separador
    df = pd.read_csv(f, sep=",")

    # Verificar que tiene columna Time y Device
    if "Time" not in df.columns or "Device" not in df.columns:
        print("⚠ Archivo sin columnas esperadas (Time/Device):", f)
        print("Columnas:", df.columns.tolist())
        continue

    dfs.append(df)

# Unir todos los archivos
df_all = pd.concat(dfs, ignore_index=True)

# Convertir Time a datetime
df_all["Time"] = pd.to_datetime(df_all["Time"], errors="coerce")

# Eliminar filas sin fecha válida
df_all = df_all.dropna(subset=["Time"])

# Ordenar por Device + Time
df_all = df_all.sort_values(["Device", "Time"]).reset_index(drop=True)

# (Opcional) filtrar solo Hz = 0.5
df_all = df_all[df_all["Hz"] == 0.5].reset_index(drop=True)

# Guardar archivo final combinado
output_path = os.path.join(path, "all.csv")
df_all.to_csv(output_path, index=False)

print("✅ Archivo final generado:", output_path)
print("Filas:", len(df_all))
print("Columnas:", df_all.columns.tolist())
