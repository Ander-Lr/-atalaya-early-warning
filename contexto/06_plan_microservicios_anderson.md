# Plan de Anderson: Atalaya como microservicios del sistema de alerta temprana

**EcoHack ESPE 2026 · complementa los archivos 01 a 05 (no los reemplaza)**

> **Actualización (diciembre de 2026): cambió la frontera con Supabase.** El proyecto real solo tiene `lecturas_sensores`, que escribe el programa de IA del nodo (MQTT → `modelo_riesgo_rf` → Supabase, con `nivel_riesgo_ia`, `confianza_ia` y `diagnostico_ia`). Ya no existen `nodos`, `eventos_riesgo` ni las vistas, y no hay SQL que ejecutar allí. Atalaya guarda nodos, eventos, suscriptores y alertas en su propio PostgreSQL (`infrastructure/persistence/emergencias`), y `emergencias-worker` corre el motor de riesgo (`domain/emergencias/motor.py`): reglas de umbral + diagnóstico de IA con confianza ≥ 60 %, 2 lecturas para subir y 5 para bajar. Las secciones de abajo que hablan de `eventos_riesgo`, `emergencias.sql` o `v_estado_nodos` quedan como historia del diseño.

Este documento adapta los requerimientos de los archivos 01 a 05 a la tecnología que ya tiene Atalaya. Cuando el contexto proponía otra herramienta (Chart.js, Leaflet, supabase-js, Realtime), se eligió la equivalente que Atalaya ya usa, siempre que no se pierda el requerimiento. Cada ajuste está justificado en la sección 2.

---

## 1. Resumen

- **Frontera:** Supabase sigue siendo el contrato. Carlos escribe `lecturas_sensores` y `eventos_riesgo`. Anderson lee esas tablas y escribe `suscriptores`, `alertas_enviadas` y los eventos `nodo_offline` o de `prueba`.
- **Atalaya se integra como un conjunto de microservicios** que se despliegan por separado con Docker Compose. Comparten imagen y código (núcleo Onion), pero cada uno es un proceso independiente con una sola responsabilidad. Si uno cae, los demás siguen.
- **Se agregó un módulo `emergencias`** en los cuatro anillos (`domain → application → infrastructure → interfaces`). Después se retiró todo lo que no sirve a la alerta temprana (campañas, créditos, pagos, PocketBase y el sistema anterior): quedan `identidad`, `ia` y `emergencias`.
- **El prototipo del hackatón (`ecohack-espe/`) se integró:** su `bridge.js` es ahora el microservicio `iot/puente-mqtt` (con su broker `mosquitto`, perfil `iot`) y su panel "Estado actual del terreno" vive en `MonitoreoPage`.

## 2. Tecnologías: requerimiento del contexto → lo que se usa

La tecnología de Atalaya tiene prioridad. Así quedan los requerimientos:

| Requerimiento (archivos 02, 04 y 05) | Se implementa con | Por qué cambia |
|---|---|---|
| Dashboard web con HTML + Chart.js + supabase-js | **React 19 + Tailwind 4 de Atalaya**, página `Monitoreo IoT`, con gráficas SVG propias (mismo estilo que Reportes) | Mismo diseño y mismos componentes del proyecto. No se agrega Chart.js. |
| El dashboard lee con la clave `anon` y Realtime | El dashboard lee de **la API v1 de Django** (`/api/v1/monitoreo/...`), que consulta Supabase con la clave secreta. Sondeo cada 3 s | El navegador nunca ve claves, así que no depende de que RLS esté bien configurado. 3 s es la misma cadencia de los sensores. El dashboard queda detrás del login y el 2FA de Atalaya. |
| Atalaya escucha `eventos_riesgo` por Supabase Realtime | Microservicio **`emergencias-worker`** que lee `eventos_riesgo` con un **cursor por id cada 2 s** (API REST de Supabase, con `requests`) | Igual que Realtime, la conexión sale desde Atalaya y no necesita URL pública. Además no pierde eventos si se corta la red y al arrancar revisa los de los últimos 30 min (el requerimiento "revisar los no enviados al iniciar" del archivo 04 §8). No agrega dependencias nuevas a Python. |
| `@supabase/supabase-js` en Atalaya | Cliente PostgREST propio (`infrastructure/adapters/supabase/cliente.py`) sobre `requests` | `requests` ya es dependencia. Funciona con las claves nuevas (`sb_secret_...`) y con la antigua `service_role`. |
| Las emergencias deben "saltarse la cola" | El gateway de WhatsApp (Node + Baileys) acepta `prioridad: true` y **pone las alertas delante** del resto de su cola (confirmaciones de ALTA/BAJA) | Mismo número y mismo gateway. No hace falta un segundo número. |
| node-monitor ("tarea dentro de Atalaya o script con cron") | Microservicio **`monitor-nodos`** (mismo patrón que `emergencias-worker`) | Es un contenedor más de Compose y se reinicia solo. |
| Plantillas fijas por nivel; el LLM solo redacta | Plantillas fijas en el dominio (`domain/emergencias/plantillas.py`). **No se usa LLM** para alertas | Regla de seguridad del archivo 03: la IA nunca decide si se envía. Ollama sigue disponible para el asistente. |
| Mapa con OpenStreetMap / Leaflet | Enlace "Ver en mapa" a OpenStreetMap en cada nodo | Leaflet queda en la hoja de ruta (sección 8). Para el pitch basta con el enlace. |
| `fin_alerta` solo cuando el nivel se mantiene estable | `fin_alerta` sale cuando llega el evento de nivel 0 | El motor de Carlos solo pasa a Normal tras N minutos estables (diagrama del archivo 03 §4), así que la estabilidad ya está garantizada en el origen. |
| Graficar muchos datos | Función SQL `lecturas_serie` que **promedia en la base** por cubetas (unos 300 puntos por rango: 15 min, 1 h, 6 h, 24 h o 7 días) + índices | Una lectura cada 3 s son 28.800 filas al día por nodo: no se traen al navegador. |

## 3. Arquitectura de microservicios

```mermaid
flowchart TB
    subgraph CARLOS["Carlos: datos y predicción"]
        N["Nodos ESP32"] --> MQ["Mosquitto"]
        MQ --> ING["ingest-service<br/>(bridge.js)"]
        MQ --> RISK["risk-engine<br/>reglas + Random Forest"]
    end

    subgraph SB["Supabase: contrato"]
        T1[("lecturas_sensores")]
        T2[("eventos_riesgo")]
        T3[("nodos")]
        T4[("suscriptores")]
        T5[("alertas_enviadas")]
        V[["v_estado_nodos · v_resumen_alertas<br/>lecturas_serie()"]]
    end

    subgraph ANDERSON["Anderson: Atalaya (Docker Compose)"]
        FE["frontend<br/>React + Nginx :5173"]
        API["backend<br/>Django API v1 :8000"]
        EW["emergencias-worker<br/>eventos → WhatsApp"]
        MON["monitor-nodos<br/>nodos sin señal"]
        GW["whatsapp<br/>gateway Node + Baileys :3001"]
        MQ["puente-mqtt + mosquitto<br/>nodos → lecturas (perfil iot)"]
    end

    ING --> T1
    RISK --> T2
    FE -->|"/api/v1/monitoreo"| API
    API -->|"REST"| V
    API -->|"REST"| T4
    EW -->|"cursor cada 2 s"| T2
    EW -->|"zona, punto seguro"| V
    EW -->|"en_cola"| T5
    EW -->|"prioridad: true"| GW
    MQ -->|"REST"| T1
    MON -->|"sin lecturas > 60 s"| V
    MON -->|"nodo_offline"| T2
    GW -->|"resultado, acuses y ALTA/BAJA"| API
    API -->|"enviado / entregado"| T5
    API -->|"alta / baja"| T4
    GW -->|"WhatsApp"| P["Población, COE, Bomberos"]
```

| Microservicio | Contenedor | Responsabilidad | Si cae… |
|---|---|---|---|
| API | `backend` | Dashboard (`/api/v1/monitoreo/*`), panel staff (`/api/v1/emergencias/*`) y webhooks del gateway (ALTA/BAJA, estados) | Las alertas igual salen: el worker no depende de la API. Solo se pierden temporalmente los estados `entregado`. |
| Alertas | `emergencias-worker` | Evento de riesgo → política anti-spam → plantilla → autoridades y luego ciudadanos | Los eventos quedan en Supabase y se avisan al volver (si tienen menos de 30 min). |
| node-monitor | `monitor-nodos` | Registra `nodo_offline` una vez por silencio | Solo se deja de avisar el silencio; el dashboard sigue marcando "Sin señal". |
| Gateway | `whatsapp` | Único número de WhatsApp; cola con prioridad | Las alertas quedan `fallido`: se reintentan desde el panel. |
| Web | `frontend` | Monitoreo IoT y Alertas de emergencia | Nada se deja de enviar. |
| Puente IoT | `puente-mqtt` (+ `mosquitto`) | MQTT de los nodos → `lecturas` en Supabase | Las lecturas por MQTT se pierden mientras cae; los nodos que escriben directo a Supabase siguen. |
| Asistente | `ollama` | Comunicados preventivos; la situación de las zonas se responde con datos del monitoreo | Las preguntas de situación siguen respondiendo; solo la redacción se detiene. |

Las alertas son un servicio público: no tienen costo ni pasan por otra cola.

## 4. Contrato de Supabase: qué cambia respecto al archivo 05

Todo está en **`infra/supabase/emergencias.sql`**, que se puede ejecutar varias veces sin perder datos.

1. **`eventos_riesgo.fuente`** acepta además `'monitor'` (los eventos `nodo_offline` del monitor). **Avisarle a Carlos.**
2. **`alertas_enviadas`** agrega `envio_id` (uuid único), `zona`, `id_externo`, `error` y `actualizado_at`, y un índice único `(evento_id, suscriptor_id)`. Así un vecino recibe cada evento una sola vez aunque el worker se reinicie.
3. **Vistas y función de lectura:** `v_estado_nodos` (última lectura, nivel y último aviso por nodo), `v_resumen_alertas` (mensajes por evento) y `lecturas_serie(nodo, desde, cubeta)` (promedios para las gráficas).
4. **Índices** en `lecturas_sensores (nodo_id, created_at)` y `eventos_riesgo (nodo_id, id)`.
5. `delta_incl` (inclinación relativa al reposo): la gráfica la usa sola en cuanto exista. Cuando Carlos agregue la columna, cambia `null::double precision` por `avg(delta_incl)` en `lecturas_serie`.

## 5. Flujo de una alerta

1. Carlos inserta en `eventos_riesgo` (por ejemplo, nivel 1 → 2 en Valle Hermoso).
2. A los 2 s como máximo, `emergencias-worker` lo lee con su cursor.
3. La política del dominio decide: ¿cambió el nivel?, ¿el evento tiene menos de 30 min?, ¿pasó la espera de 15 min por zona y plantilla? (la escalada a PELIGRO no espera).
4. Elige la plantilla (`precaucion`, `peligro`, `nodo_offline` o `fin_alerta`) y la completa con la zona, el punto seguro y la ruta de la tabla `nodos`.
5. Registra cada destinatario como `en_cola` en `alertas_enviadas`: **primero autoridades y después ciudadanos** (`nodo_offline`, solo autoridades).
6. Envía al gateway con `prioridad: true`. El gateway avisa el resultado (`enviado` o `fallido`) y los acuses (`entregado`) al webhook, y la API actualiza `alertas_enviadas`.
7. El dashboard muestra el evento y cuántos mensajes salieron, se entregaron o fallaron.

**Suscripción:** el vecino escanea el QR de su zona (`wa.me/<número>?text=ALTA <zona>`), envía el mensaje y recibe la confirmación. La zona se reconoce sin importar tildes ni mayúsculas. `BAJA` lo da de baja. Las autoridades se registran desde el panel staff.

## 6. Lo que ya hizo Claude (parte automática)

| Área | Archivos |
|---|---|
| Dominio | `backend/atalaya/domain/emergencias/` — `riesgo.py`, `politica.py` (reglas anti-spam), `plantillas.py`, `suscripcion.py` (ALTA/BAJA, zonas, teléfonos), `nodos.py` (en línea, sin señal, rangos), `repositorios.py` |
| Aplicación | `backend/atalaya/application/emergencias/` — `alertas.py` (AtenderEvento, ProcesarEventosRiesgo, ReintentarAlertas, RegistrarEstadoAlerta), `suscripciones.py`, `monitoreo.py`, `puertos.py` |
| Infraestructura | `infrastructure/adapters/supabase/` (cliente PostgREST, repositorios y "no configurado"), `adapters/mensajeria/alertas.py` (canal con prioridad), `composition/emergencias.py` |
| Interfaces | `interfaces/http/emergencias/` (9 rutas), `interfaces/workers/tareas_emergencias.py`, `interfaces/workers/monitor_nodos.py`. Los webhooks del gateway avisan al módulo (`webhooks/gateway_whatsapp.py`) |
| Gateway | `backend/whatsapp_api/index.js`: cola con prioridad para las alertas |
| Configuración | `config/settings/base.py`, `compose.yaml` (servicios `emergencias-worker`, `monitor-nodos` y sus versiones `-ci`), `backend/.env.supabase.example`, `.gitignore`, `pyproject.toml` (contratos de import-linter) |
| Base de datos | `infra/supabase/emergencias.sql` |
| Frontend | `pages/MonitoreoPage.jsx`, `pages/AlertasEmergenciaPage.jsx`, `components/monitoreo/GraficaLinea.jsx`, `hooks/useSondeo.js`, `api/emergencias.js`, menú y rutas |
| Pruebas | `tests/unit/emergencias/` (dominio y aplicación con fakes) y `tests/fakes/emergencias.py`. `make check` pasa: ruff, mypy, import-linter y 505 pruebas |

### API nueva (`/api/v1/`)

| Método y ruta | Quién | Para qué |
|---|---|---|
| `GET monitoreo/configuracion` | Cualquier sesión | Si Supabase está configurado, zonas y número del QR |
| `GET monitoreo/nodos` | Cualquier sesión | Estado, nivel y en línea por nodo |
| `GET monitoreo/nodos/<nodo_id>/lecturas?rango=15m\|1h\|6h\|24h\|7d` | Cualquier sesión | Series agregadas |
| `GET monitoreo/eventos?limite=30` | Cualquier sesión | Línea de tiempo de eventos |
| `GET monitoreo/alertas?limite=20` | Cualquier sesión | Mensajes por evento |
| `GET / POST emergencias/suscriptores` | Staff | Listar o registrar autoridades y ciudadanos |
| `DELETE emergencias/suscriptores/<id>` | Staff | Eliminar |
| `POST emergencias/eventos-prueba` | Staff | Plan B: evento con `fuente = 'prueba'` |
| `POST emergencias/eventos/<id>/reintentar` | Staff | Reenviar los fallidos de un evento |

## 7. Lo que tienes que hacer tú (parte manual), en orden

### Esta noche, con Carlos

1. **Pedirle acceso a Supabase** (archivo 05 §5): que te agregue al proyecto `ecohack-espe` o que te pase la Project URL y la **clave secreta** (`sb_secret_...` o `service_role`) **por mensaje privado**. La clave `sb_publishable_...` de `bridge.js` **no sirve** para Atalaya: solo puede leer.
2. **Confirmar que existen** `lecturas_sensores`, `eventos_riesgo` y `nodos` (SQL del archivo 05) y que su motor **inserta solo cuando cambia el nivel**.
3. **Avisarle** de los cambios de la sección 4: `fuente = 'monitor'` y que, si agrega `delta_incl`, te lo diga.
4. **Llenar `nodos`** con los datos reales de la maqueta: zona, punto seguro, ruta y coordenadas (el ejemplo está al final del SQL).

### En Supabase

5. Abrir **SQL Editor** y ejecutar `infra/supabase/emergencias.sql` completo.
6. Comprobar que `select * from v_estado_nodos;` devuelve la maqueta.

### En Atalaya

7. Crear `backend/.env.supabase` a partir de `backend/.env.supabase.example`, con `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` y `EMERGENCIAS_NUMERO_WHATSAPP` (el número que vas a vincular, por ejemplo `593991234567`).
8. Levantar el sistema real: `./levantar.sh` (construye `emergencias-worker` y `monitor-nodos`).
9. Entrar como staff, ir a **Conectar WhatsApp** y vincular el **número de prueba** (no tu número personal: Baileys no es la API oficial y un envío masivo puede bloquearlo).
10. Revisar los registros: `docker compose -p <proyecto> logs -f emergencias-worker monitor-nodos`.

### Pruebas antes del pitch

11. **Alertas de emergencia → Simular un evento:** nivel 1 en tu zona. Debe llegarte "PRECAUCIÓN" al WhatsApp, y el evento y el mensaje deben verse en **Monitoreo IoT**.
12. Escanear el QR con 2 o 3 celulares y enviar `ALTA <zona>`. Debe llegar la confirmación.
13. Simular nivel 2: llegan primero las autoridades y después los ciudadanos.
14. Apagar el nodo más de 60 s: el dashboard marca "Sin señal" y solo las autoridades reciben el aviso.
15. Prueba completa con Carlos: inclinar la maqueta → evento real → WhatsApp. **Grabar el video de respaldo.**
16. Ensayar el plan B: con el hardware apagado, simular el evento desde el panel.

### Revisión visual

17. Abrir **Monitoreo IoT** con datos reales y revisar que las gráficas y las tablas se lean bien en la laptop y en el proyector. El frontend compila y pasa eslint, pero Claude no pudo verlo con datos reales.

## 8. Hoja de ruta (después del pitch)

| Tema | Propuesta |
|---|---|
| Mapa | Leaflet + OpenStreetMap en Monitoreo IoT, con zonas y puntos seguros |
| Realtime | Si hace falta menos de 2 s, cambiar el cursor por Realtime o un webhook de Supabase hacia una URL pública |
| Plan B de canal | Adaptador SMS que implemente `ICanalAlertas` (no cambia el núcleo) |
| WhatsApp oficial | Cloud API con plantillas aprobadas por Meta para producción |
| Pruebas de integración | Supabase local (`supabase start`) en `make test-int` |
| Dashboard público | Una vista sin login, de solo lectura y sin teléfonos, para la comunidad |

## 9. Riesgos para el pitch

| Riesgo | Mitigación |
|---|---|
| WhatsApp bloquea el número | Número de prueba, pocos destinatarios y espera de 15 min por zona |
| No hay internet en el auditorio | Hotspot; Supabase une las dos laptops aunque estén en redes distintas; video de respaldo |
| El motor de Carlos inserta en cada lectura | La política ignora los eventos sin cambio de nivel y aplica la espera: no hay spam |
| La clave secreta se filtra | Solo en `backend/.env.supabase` (ignorado por git) y en el contenedor; el navegador nunca la ve |
| `ecohack-espe/bridge.js` tiene la URL y la clave publishable escritas en el código | No subirlo así al repositorio: pasarlas a variables de entorno |
