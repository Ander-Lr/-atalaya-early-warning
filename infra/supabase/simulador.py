#!/usr/bin/env python3
"""Simulador del nodo EcoHack para probar Atalaya sin el ESP32 ni el modelo.

Hace lo mismo que el programa de IA del nodo: inserta en lecturas_sensores los
sensores, las alertas por umbral y un diagnóstico con nivel_riesgo_ia,
confianza_ia y diagnostico_ia. El motor de riesgo de Atalaya hace el resto.

Solo biblioteca estándar. Lee SUPABASE_URL y SUPABASE_SERVICE_KEY del entorno o de
backend/.env.supabase. Úsalo con un Supabase de prueba (infra/supabase/sandbox.sql):
en el proyecto real escribiría lecturas falsas junto a las del nodo.

    python3 infra/supabase/simulador.py                  # ciclo normal → precaución → peligro → normal
    python3 infra/supabase/simulador.py --escenario inundacion
    python3 infra/supabase/simulador.py --escenario normal --intervalo 3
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


# Lo que diría el modelo de IA del nodo (DIAGNOSTICOS del programa real).
DIAGNOSTICOS = {0: "TERRENO ESTABLE", 1: "PRECAUCIÓN PREVENTIVA", 2: "PELIGRO CRÍTICO DE DESLIZAMIENTO"}


def diagnosticar(rot: float, suelo: float, gota: float) -> int:
    if rot > 25 or (suelo > 80 and gota > 60):
        return 2
    if rot > 12 or suelo > 65:
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--escenario", choices=ESCENARIOS, default="deslizamiento")
    parser.add_argument("--nodo", default="Node1")
    parser.add_argument("--intervalo", type=float, default=3.0, help="segundos entre lecturas")
    parser.add_argument("--una-vez", action="store_true", help="recorrer el escenario y salir")
    args = parser.parse_args()

    url, clave = cargar_entorno()
    print(f"Simulando {args.nodo} ({args.escenario}) cada {args.intervalo:g} s. Ctrl+C para salir.")
    try:
        while True:
            for duracion, rot, suelo, gota in ESCENARIOS[args.escenario]:
                fin = time.monotonic() + duracion
                while time.monotonic() < fin:
                    r = rot + random.uniform(-1.5, 1.5)
                    s = min(100.0, max(0.0, suelo + random.uniform(-3, 3)))
                    g = min(100.0, max(0.0, gota + random.uniform(-3, 3)))
                    nivel = diagnosticar(abs(r), s, g)
                    insertar(url, clave, "lecturas_sensores", {
                        "nodo_id": args.nodo,
                        "rot_x": round(r, 2), "rot_y": round(r * 0.4, 2), "rot_z": 0.5,
                        "accel_x": 0.01, "accel_y": 0.02, "accel_z": 9.81,
                        "suelo_20cm": round(s), "gota_lluvia": round(g),
                        "temperatura": round(17 + random.uniform(-0.5, 0.5), 1),
                        "humedad_aire": round(80 + random.uniform(-2, 2), 1),
                        "alerta_deslizamiento": int(abs(r) > 25),
                        "alerta_inundacion": int(s > 80 and g > 60),
                        "nivel_riesgo_ia": nivel,
                        "confianza_ia": round(random.uniform(72, 95), 1),
                        "diagnostico_ia": DIAGNOSTICOS[nivel],
                    })
                    print(f"[OK] rot {r:5.1f}° | suelo {s:3.0f}% | lluvia {g:3.0f}% | IA {DIAGNOSTICOS[nivel]}")
                    time.sleep(args.intervalo)
            if args.una_vez:
                break
    except KeyboardInterrupt:
        print("\nSimulador detenido.")


if __name__ == "__main__":
    main()
