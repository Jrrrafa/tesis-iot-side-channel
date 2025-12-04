#!/bin/bash
# sim_real.sh
# Simula actividad realista de bajo a moderado consumo para registrar trazas de corriente.
# Muestra en pantalla qué está haciendo en cada paso.

SENSOR_LOG="/home/jrrrafa/sensores.log"

# Manejo limpio de interrupción (Ctrl+C)
trap "echo; echo '🛑 Interrumpido por usuario. Finalizando simulación...'; exit 0" SIGINT SIGTERM

echo "------------------------------------------------------------"
echo "💡 Simulación de comportamiento real iniciada"
echo "   (Ctrl+C para detener)"
echo "------------------------------------------------------------"
echo

while true; do
  echo "🌐 [1/6] Accediendo a Internet (curl a Google)..."
  curl -s https://www.google.com > /dev/null || echo "⚠️  Error al acceder a Internet"

  echo "📝 [2/6] Registrando sensor local..."
  echo "$(date): Sensor registrado temperatura 23.5°C" >> "$SENSOR_LOG"

  echo "📡 [3/6] Haciendo ping a 192.168.1.1 (3 paquetes)..."
  ping -c 3 192.168.100.1 > /dev/null 2>&1 || echo "⚠️  Ping falló o no hay red local"

  echo "🔄 [4/6] Ejecutando 'sudo apt-get update' (actualización ligera)..."
  sudo apt-get update -y > /dev/null 2>&1 || echo "⚠️  Falló la actualización de apt"

  echo "⚙️  [5/6] Ejecutando carga moderada de CPU (OpenSSL)..."
  openssl speed rsa2048 > /dev/null 2>&1 || echo "⚠️  Error ejecutando OpenSSL"

  echo "🧮 [6/6] Ejecutando cálculos ligeros en Python..."
  python3 - <<'PYCODE'
import numpy as np
# Pequeño cálculo matricial: consumo moderado-bajo de CPU
a = np.random.rand(400, 30)
_ = np.linalg.svd(a, full_matrices=False)
PYCODE

  echo "✅ Ciclo completo ejecutado correctamente."
  echo "----------------------------------------------"
  echo "⏳ Esperando 5 segundos antes del siguiente ciclo..."
  echo
  sleep 5
done

