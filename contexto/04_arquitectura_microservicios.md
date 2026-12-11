# Arquitectura propuesta: microservicios orientados a eventos
 
## 1. Idea central
 
El sistema se divide en **microservicios pequeños e independientes** con dos medios de integración:
 
- **MQTT (Mosquitto)** une los nodos con los servicios de Carlos: ingesta y motor de riesgo.
- **Supabase** es la plataforma de datos y el **contrato entre los dos integrantes**. Los servicios de Carlos escriben, y los de Anderson (dashboard y Atalaya) leen por **Supabase Realtime** y escriben solo sus propias tablas.
 
Así, ninguno depende del código del otro: solo del formato de las tablas acordadas.
 
**Principios:**
 
- **Una responsabilidad por servicio.** Si falla Atalaya, la ingesta, la alerta local y el dashboard siguen funcionando.
- **Comunicación asíncrona.** Tópicos MQTT del lado de Carlos y eventos de Realtime del lado de Anderson. Los servicios no se llaman entre sí directamente.
- **El borde es autónomo.** El ESP32 decide la alerta local sin depender de la nube.
- **Despliegue con Docker Compose.** El mismo `docker compose up` sirve en la laptop del pitch y en un servidor.
- **Escala por nodo.** Agregar un nodo es publicar en `ecohack/<nodo>/...` y registrarlo en la tabla `nodos`.
 
## 2. Diagrama
 
```mermaid
flowchart TB
    subgraph CARLOS["Carlos: datos y predicción"]
        subgraph EDGE["Capa de borde"]
            N1["Nodo ESP32 #1<br/>talud"]
            N2["Nodo ESP32 #2<br/>río / alcantarilla"]
        end
        MQ["Mosquitto MQTT"]
        ING["ingest-service<br/>Node.js (bridge.js)"]
        RISK["risk-engine<br/>reglas"]
        ML["ml-service<br/>Python + FastAPI<br/>Random Forest"]
        WX["weather-service<br/>Open-Meteo (opcional)"]
    end
 
    subgraph DATA["Supabase: contrato compartido"]
        SB[("PostgreSQL + Realtime<br/>lecturas_sensores · eventos_riesgo · nodos<br/>suscriptores · alertas_enviadas")]
    end
 
    subgraph ANDERSON["Anderson: aplicación y comunicación"]
        DASH["Dashboard web<br/>Chart.js + Leaflet"]
        MS["Atalaya<br/>módulo de emergencias"]
        MON["node-monitor<br/>nodos sin señal"]
    end
 
    N1 & N2 -->|"sensores / estado"| MQ
    MQ -->|"actuadores"| N1 & N2
    MQ --> ING -->|"lecturas"| SB
    MQ --> RISK
    RISK -->|"HTTP /predict"| ML
    WX --> RISK
    RISK -->|"actuadores"| MQ
    RISK -->|"eventos de riesgo"| SB
    SB -->|"Realtime"| DASH
    SB -->|"Realtime: eventos_riesgo"| MS
    SB --> MON -->|"evento nodo_offline"| SB
    MS -->|"alertas_enviadas"| SB
    MS -->|"WhatsApp"| P["Población, COE,<br/>Bomberos"]
```
 
## 3. Catálogo de servicios
 
| Servicio | Responsable | Función | Tecnología | Entrada | Salida | Estado |
|---|---|---|---|---|---|---|
| **edge-node** (firmware) | Carlos | Leer sensores, calibrar la posición de reposo, calcular ángulos, alerta local, obedecer órdenes | ESP32, C++ | `ecohack/<nodo>/actuadores` | `ecohack/<nodo>/sensores`, `estado` (LWT) | ✅ (falta posición de reposo y LWT) |
| **mqtt-broker** | Carlos | Bus de eventos entre nodos y servicios | Mosquitto | — | — | ✅ |
| **ingest-service** | Carlos | Validar el JSON y guardar las lecturas | Node.js (`bridge.js` reducido) | `ecohack/+/sensores` | `lecturas_sensores` | ✅ (separarle la lógica de riesgo) |
| **risk-engine** | Carlos | Nivel 0/1/2 con reglas y modelo; histéresis; **inserta en `eventos_riesgo` solo cuando el nivel cambia** | Node.js o Python | `ecohack/+/sensores` | `ecohack/<nodo>/actuadores`, `eventos_riesgo` | 🟡 (hoy dentro de bridge.js) |
| **ml-service** | Carlos | Inferencia del Random Forest. Si no responde, el risk-engine sigue con reglas | Python, scikit-learn, FastAPI | `POST /predict` | `{nivel, probabilidad}` | 🟡 |
| **weather-service** | Carlos (opcional) | Pronóstico de lluvia por coordenada del nodo | Open-Meteo | temporizador | entrada al risk-engine | 🔵 |
| **dashboard** | Anderson | Estado por nodo, series en vivo, eventos, alertas enviadas y mapa | HTML, Chart.js, Leaflet, supabase-js | Realtime: `lecturas_sensores`, `eventos_riesgo`, `alertas_enviadas` | — | ✅ base / 🟡 ampliación |
| **Atalaya: módulo de emergencias** | Anderson | Convertir cada evento en una campaña de WhatsApp para la zona, con prioridad máxima y control de spam | Atalaya (Onion) + supabase-js | Realtime: `eventos_riesgo`; lectura de `nodos` y `suscriptores` | WhatsApp, `alertas_enviadas` | ✅ plataforma / 🟡 módulo |
| **node-monitor** | Anderson | Detectar nodos sin lecturas en más de 60 s y registrar un evento `nodo_offline` (solo se avisa a autoridades) | Tarea dentro de Atalaya o script con cron | `lecturas_sensores` | `eventos_riesgo` con `tipo = nodo_offline` | 🔵 |
 
## 4. Contrato de Supabase (lo más importante)
 
| Tabla | Escribe | Lee | Contenido clave |
|---|---|---|---|
| `lecturas_sensores` | Carlos (ingesta) | Anderson (dashboard) | Ya existe. `created_at`, `nodo_id`, rot_x, rot_y, accel_x/y/z, suelo_20cm, gota_lluvia, temperatura, humedad_aire, banderas de alerta |
| `eventos_riesgo` | Carlos (risk-engine) y Anderson (solo `nodo_offline`) | Anderson (dashboard y Atalaya) | `created_at`, `nodo_id`, `nivel`, `nivel_anterior`, `tipo`, `motivo`, `fuente`, `probabilidad` |
| `nodos` | Acordado (lo llena quien instala el nodo) | Ambos | `nodo_id`, `nombre`, `zona`, `lat`, `lon`, `tipo`, `punto_seguro`, `ruta` |
| `suscriptores` | Anderson | Anderson | `telefono` (+593…), `nombre`, `zona`, `rol`, `activo`, `consentimiento_at` |
| `alertas_enviadas` | Anderson | Anderson (dashboard) | `evento_id`, `telefono`, `plantilla`, `estado`, `enviado_at` |
 
**Reglas del contrato:**
 
1. Los nombres y tipos de columnas no cambian antes del pitch sin avisar al otro.
2. `eventos_riesgo` recibe una fila **solo cuando el nivel cambia**: cada fila puede disparar mensajes.
3. Realtime activado (publicación `supabase_realtime`) en `lecturas_sensores`, `eventos_riesgo` y `alertas_enviadas`.
4. **Seguridad:** RLS activado en todo. El dashboard usa la clave `anon`, solo con SELECT. La ingesta, el risk-engine y Atalaya usan `service_role`, guardada en `.env` y fuera del repositorio. `suscriptores` no se lee con `anon` porque contiene teléfonos.
5. Para probar sin hardware, Anderson puede insertar eventos con `fuente = 'prueba'`.
 
## 5. Contrato MQTT (lado de Carlos)
 
| Tópico | Emisor | Ejemplo | QoS / retenido |
|---|---|---|---|
| `ecohack/<nodo>/sensores` | edge-node | `{"rot_x":-1.2, "rot_y":0.8, "delta_incl":0.4, "suelo_20cm":62, "gota_lluvia":0, "temperatura":27, "humedad_aire":81}` | 0 |
| `ecohack/<nodo>/estado` | edge-node / broker (LWT) | `online` / `offline` | 1, retenido |
| `ecohack/<nodo>/actuadores` | risk-engine | `{"led":"rojo", "buzzer":true}` | 1 |
 
Atalaya y el dashboard **no se conectan a MQTT**: todo lo reciben desde Supabase.
 
## 6. Atalaya dentro de la arquitectura (Onion)
 
| Capa | Qué se agrega |
|---|---|
| Dominio | `AlertaEmergencia` y la regla "avisar solo cuando el nivel sube o baja" |
| Aplicación | Caso de uso `EnviarAlertaEmergencia`: plantilla por nivel, suscriptores de la zona, envío con prioridad máxima usando el envío masivo existente |
| Infraestructura de entrada | `SupabaseRealtimeListener` sobre los INSERT de `eventos_riesgo` |
| Infraestructura de salida | Repositorio de suscriptores y de `alertas_enviadas` en Supabase; el adaptador de WhatsApp que Atalaya ya tiene |
 
**Realtime en lugar de webhook:** en el pitch Atalaya corre en una laptop sin URL pública. Con Realtime la conexión sale desde Atalaya hacia Supabase, así que no hay que exponer nada.
 
## 7. Despliegue
 
```yaml
# docker-compose.yml (esqueleto)
services:
  # Carlos
  mosquitto:
    image: eclipse-mosquitto:2
    ports: ["1883:1883"]
    volumes: ["./mosquitto/mosquitto.conf:/mosquitto/config/mosquitto.conf"]
  ingest:
    build: ./ingest-service
    env_file: .env
    depends_on: [mosquitto]
  risk-engine:
    build: ./risk-engine
    env_file: .env
    depends_on: [mosquitto, ml]
  ml:
    build: ./ml-service
    ports: ["8000:8000"]
  # Anderson
  atalaya:
    build: ./atalaya
    env_file: .env
  dashboard:
    image: nginx:alpine
    ports: ["8080:80"]
    volumes: ["./dashboard:/usr/share/nginx/html:ro"]
```
 
- **Demo:** los servicios de Carlos en su laptop, con hotspot e IP fija o `broker.local`. Atalaya y el dashboard en la laptop de Anderson. Supabase en la nube los une, así que **las dos laptops no necesitan estar en la misma red**.
- **Producción:** servicios en un VPS; LoRaWAN o 4G para nodos rurales; WhatsApp Cloud API con plantillas aprobadas.
 
## 8. Resiliencia
 
| Falla | Qué pasa |
|---|---|
| Cae la nube o el WiFi del nodo | El nodo sigue alertando localmente y guarda lecturas para reenviar |
| Cae el ml-service | El risk-engine sigue solo con reglas |
| Cae Atalaya | La alerta local y el dashboard siguen; los eventos quedan en `eventos_riesgo` y se envían al reconectar (revisar los no enviados al iniciar) |
| Falla WhatsApp | `alertas_enviadas` queda en `fallido`; reintento y aviso en el dashboard. Plan B: SMS |
| Se apaga un nodo | node-monitor detecta el silencio y avisa a las autoridades |
 
## 9. Migración desde lo que ya existe
 
| Paso | Responsable | Para el pitch |
|---|---|---|
| Sacar de `bridge.js` la evaluación de riesgo y escribir `eventos_riesgo` cuando cambia el nivel | Carlos | ✅ Sí |
| Posición de reposo en el firmware | Carlos | ✅ Sí |
| Crear `nodos` con zona, punto seguro y ruta | Ambos | ✅ Sí |
| Crear `suscriptores` y `alertas_enviadas`, módulo de emergencias en Atalaya | Anderson | ✅ Sí |
| Dashboard con eventos y alertas enviadas | Anderson | ✅ Sí |
| `ml-service` con el Random Forest | Carlos | Si alcanza el tiempo |
| `weather-service` y node-monitor | Carlos / Anderson | Hoja de ruta |
 