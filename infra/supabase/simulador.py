#!/usr/bin/env python3
"""Simulador de la maqueta EcoHack para probar Atalaya sin el ESP32.

Hace de bridge.js (inserta en lecturas_sensores) y, salvo --sin-eventos, del motor
de Carlos (inserta en eventos_riesgo solo cuando cambia el nivel; vuelve a 0 tras
varias lecturas estables).

Solo biblioteca estándar. Lee SUPABASE_URL y SUPABASE_SERVICE_KEY del entorno o de
backend/.env.supabase. Úsalo con tu Supabase de prueba (infra/supabase/sandbox.sql).

    python3 infra/supabase/simulador.py                  # ciclo normal → alerta → peligro → normal
    python3 infra/supabase/simulador.py --escenario inundacion
    python3 infra/supabase/simulador.py --escenario normal --intervalo 3
    python3 infra/supabase/simulador.py --sin-eventos    # solo lecturas (para el dashboard)
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
LECTURAS_ESTABLES_PARA_NORMAL = 5

# Fases de cada escenario: (segundos, rotacion, suelo, gota)
ESCENARIOS: dict[str, list[tuple[int, float, float, float]]] = {
    "deslizamiento": [(45, 2, 40, 10), (30, 16, 55, 30), (30, 30, 70, 50), (60, 2, 45, 15)],
    "inundacion": [(45, 2, 40, 10), (30, 3, 70, 45), (30, 3, 90, 80), (60, 2, 45, 15)],
    "normal": [(60, 2, 40, 10)],
}


def cargar_entorno() -> tuple[str, str]:
    archivo = RAIZ / "backend" / ".env.supabase"
    valores: dict[str, str] = {}
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip().strip('"').strip("'")
    url = os.environ.get("SUPABASE_URL") or valores.get("SUPABASE_URL", "")
    clave = os.environ.get("SUPABASE_SERVICE_KEY") or valores.get("SUPABASE_SERVICE_KEY", "")
    if not url or not clave:
        sys.exit("Falta SUPABASE_URL o SUPABASE_SERVICE_KEY (entorno o backend/.env.supabase).")
    # Acepta la Project URL con o sin /rest/v1 al final (Supabase muestra las dos).
    return url.rstrip("/").removesuffix("/rest/v1").rstrip("/"), clave


def insertar(url: str, clave: str, tabla: str, fila: dict[str, object]) -> None:
    cabeceras = {"apikey": clave, "Content-Type": "application/json", "Prefer": "return=minimal"}
    if not clave.startswith("sb_"):
        cabeceras["Authorization"] = f"Bearer {clave}"  # claves JWT antiguas
    peticion = urllib.request.Request(
        f"{url}/rest/v1/{tabla}", data=json.dumps(fila).encode(), headers=cabeceras, method="POST"
    )
    try:
        with urllib.request.urlopen(peticion, timeout=10):
            pass
    except urllib.error.HTTPError as error:
        detalle = json.loads(error.read() or b"{}").get("message", "")
        print(f"[ERROR] {tabla}: HTTP {error.code} {detalle}", file=sys.stderr)
    except urllib.error.URLError as error:
        print(f"[ERROR] {tabla}: {error.reason}", file=sys.stderr)


def evaluar(rot: float, suelo: float, gota: float) -> tuple[int, str, str]:
    if rot > 25:
        return 2, "deslizamiento", f"inclinación {rot:.0f}° supera 25°"
    if suelo > 80 and gota > 60:
        return 2, "inundacion", f"suelo {suelo:.0f}% y lluvia {gota:.0f}%"
    if rot > 12:
        return 1, "deslizamiento", f"inclinación {rot:.0f}° supera 12°"
    if suelo > 65:
        return 1, "inundacion", f"suelo {suelo:.0f}% supera 65%"
    return 0, "deslizamiento", "lecturas estables"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--escenario", choices=ESCENARIOS, default="deslizamiento")
    parser.add_argument("--nodo", default="nodo1")
    parser.add_argument("--zona", default="Valle Hermoso")
    parser.add_argument("--intervalo", type=float, default=3.0, help="segundos entre lecturas")
    parser.add_argument("--sin-eventos", action="store_true", help="no imitar el motor de Carlos")
    parser.add_argument("--una-vez", action="store_true", help="recorrer el escenario y salir")
    args = parser.parse_args()

    url, clave = cargar_entorno()
    nivel, tipo_actual, estables = 0, "deslizamiento", 0
    print(f"Simulando {args.nodo} ({args.escenario}) cada {args.intervalo:g} s. Ctrl+C para salir.")
    try:
        while True:
            for duracion, rot, suelo, gota in ESCENARIOS[args.escenario]:
                fin = time.monotonic() + duracion
                while time.monotonic() < fin:
                    r = rot + random.uniform(-1.5, 1.5)
                    s = min(100.0, max(0.0, suelo + random.uniform(-3, 3)))
                    g = min(100.0, max(0.0, gota + random.uniform(-3, 3)))
                    insertar(url, clave, "lecturas_sensores", {
                        "nodo_id": args.nodo,
                        "rot_x": round(r, 2), "rot_y": round(r * 0.4, 2), "rot_z": 0.5,
                        "accel_x": 0.01, "accel_y": 0.02, "accel_z": 9.81,
                        "suelo_20cm": round(s), "gota_lluvia": round(g),
                        "temperatura": round(17 + random.uniform(-0.5, 0.5), 1),
                        "humedad_aire": round(80 + random.uniform(-2, 2), 1),
                        "alerta_deslizamiento": int(abs(r) > 25),
                        "alerta_inundacion": int(s > 80 and g > 60),
                    })
                    nuevo, tipo, motivo = evaluar(abs(r), s, g)
                    estables = estables + 1 if nuevo == 0 else 0
                    cambia = nuevo > nivel or (nuevo < nivel and nuevo > 0)
                    vuelve = nuevo == 0 and nivel > 0 and estables >= LECTURAS_ESTABLES_PARA_NORMAL
                    if not args.sin_eventos and (cambia or vuelve):
                        insertar(url, clave, "eventos_riesgo", {
                            "nodo_id": args.nodo, "zona": args.zona,
                            "nivel": nuevo, "nivel_anterior": nivel,
                            "tipo": tipo if nuevo else tipo_actual,
                            "motivo": motivo, "fuente": "reglas",
                        })
                        print(f"[EVENTO] nivel {nivel} → {nuevo} ({motivo})")
                        nivel = nuevo
                        if nuevo:
                            tipo_actual = tipo
                    print(f"[OK] rot {r:5.1f}° | suelo {s:3.0f}% | lluvia {g:3.0f}% | nivel {nivel}")
                    time.sleep(args.intervalo)
            if args.una_vez:
                break
    except KeyboardInterrupt:
        print("\nSimulador detenido.")


if __name__ == "__main__":
    main()
