# Flujo del sistema
 
Los diagramas están en **Mermaid**: se ven en GitHub, GitLab, Obsidian, VS Code (con extensión) y en mermaid.live.
 
**Frontera del equipo:** todo lo que ocurre antes de Supabase es de **Carlos** (sensores, ESP32, MQTT, ingesta y modelo). Todo lo que parte de Supabase es de **Anderson** (dashboard y alertas por WhatsApp con Atalaya).
 
---
 
## 1. Flujo general de datos
 
```mermaid
flowchart LR
    subgraph CARLOS["Carlos: datos y predicción"]
        S["Sensores<br/>ADXL345, DHT22,<br/>suelo, gotas"] --> E["ESP32<br/>lee cada 3 s<br/>calcula ángulos<br/>alerta local"]
        E -->|"LED RGB + buzzer"| L["Alerta en sitio"]
        E -->|"MQTT ecohack/nodo1/sensores"| B["Mosquitto"]
        B --> I["Ingesta<br/>bridge.js"]
        B --> R["Motor de riesgo<br/>reglas + Random Forest"]
        R -->|"ecohack/nodo1/actuadores"| B
        B -->|"órdenes"| E
    end
 
    subgraph SB["Supabase (contrato compartido)"]
        T1[("lecturas_sensores")]
        T2[("eventos_riesgo")]
        T3[("nodos")]
        T4[("suscriptores")]
        T5[("alertas_enviadas")]
    end
 
    subgraph ANDERSON["Anderson: aplicación y comunicación"]
        D["Dashboard web"]
        W["Atalaya<br/>módulo de emergencias"]
    end
 
    I --> T1
    R --> T2
    T1 -->|"Realtime"| D
    T2 -->|"Realtime"| D
    T2 -->|"Realtime"| W
    T3 --> W
    T4 --> W
    W --> T5
    T5 -->|"Realtime"| D
    W -->|"WhatsApp"| P["Población y<br/>autoridades"]
```
 
## 2. Lectura normal (sin riesgo)
 
```mermaid
sequenceDiagram
    participant N as Nodo ESP32
    participant M as Mosquitto
    participant I as Ingesta (Carlos)
    participant DB as Supabase
    participant D as Dashboard (Anderson)
 
    loop cada 3 s
        N->>N: lee sensores y calcula la diferencia con la posición de reposo
        N->>N: semáforo local en verde
        N->>M: publica JSON en ecohack/nodo1/sensores
        M->>I: entrega la lectura
        I->>I: valida formato y rangos
        I->>DB: INSERT en lecturas_sensores
        DB-->>D: evento INSERT por Realtime
        D->>D: actualiza indicadores y curvas
    end
```
 
## 3. Detección de riesgo y alerta por WhatsApp
 
```mermaid
sequenceDiagram
    participant N as Nodo ESP32
    participant M as Mosquitto
    participant R as Motor de riesgo (Carlos)
    participant DB as Supabase
    participant MS as Atalaya (Anderson)
    participant WA as WhatsApp
    participant D as Dashboard (Anderson)
 
    N->>M: lectura con inclinación que cambia y suelo saturado
    M->>R: entrega la lectura
    R->>R: reglas: diferencia con reposo, velocidad, humedad, lluvia
    R->>R: Random Forest (Fase 4): nivel 0/1/2
    R->>M: actuadores: LED amarillo o rojo + buzzer
    M->>N: aplica la orden
    R->>DB: INSERT eventos_riesgo (solo si el nivel cambió)
    DB-->>D: el dashboard muestra el evento
    DB-->>MS: el mismo evento por Realtime
    MS->>MS: ¿subió o bajó el nivel? ¿pasó el tiempo de espera?
    MS->>DB: lee la zona del nodo y los suscriptores activos
    alt nivel 1 Precaución
        MS->>WA: plantilla "precaucion" a la zona
    else nivel 2 Peligro
        MS->>WA: primero autoridades, después ciudadanos, plantilla "peligro" con punto seguro y ruta
    end
    MS->>DB: INSERT alertas_enviadas (en_cola, enviado, entregado o fallido)
    DB-->>D: el dashboard muestra cuántos mensajes salieron
```
 
> **Regla de seguridad:** el nivel lo deciden las reglas y el modelo de Carlos; Atalaya solo comunica y, si se usa un LLM, este solo redacta. El nodo también decide por su cuenta con umbrales locales, así que la sirena suena aunque se caiga la nube.
 
## 4. Niveles de riesgo
 
```mermaid
stateDiagram-v2
    [*] --> Calibrando: encendido
    Calibrando --> Normal: posición de reposo fijada (promedio de 20 lecturas)
    Normal --> Precaucion: cambio sostenido de unos grados o suelo saturado con lluvia pronosticada
    Precaucion --> Peligro: cambio grande o velocidad de cambio alta
    Precaucion --> Normal: valores estables durante N minutos
    Peligro --> Precaucion: valores estables y confirmación manual
    Peligro --> Calibrando: reinstalación o mantenimiento
```
 
Cada flecha de este diagrama es una fila nueva en `eventos_riesgo`, y cada fila puede disparar un mensaje de WhatsApp. Por eso Carlos inserta solo cuando el nivel cambia. Los valores exactos de los umbrales se calibran con la maqueta: los grados de la Fase 1 (> 25° absolutos) detectan el derrumbe, no lo anticipan.
 
## 5. Fallas y modo degradado
 
```mermaid
flowchart TD
    A["Nodo publica lectura"] --> B{"¿Hay WiFi o broker?"}
    B -->|"Sí"| C["Flujo normal"]
    B -->|"No"| D["Alerta local con LED y buzzer<br/>guarda las lecturas en memoria"]
    D --> E["Reintenta la conexión"]
    E -->|"reconecta"| F["Reenvía lo pendiente"]
    G["El nodo deja de enviar lecturas"] --> H["Anderson detecta en Supabase:<br/>sin lecturas del nodo en más de 60 s"]
    H --> I["Dashboard: nodo sin señal<br/>Atalaya: aviso solo a autoridades"]
    J["Falla el envío por WhatsApp"] --> K["alertas_enviadas = fallido<br/>reintento y aviso en el dashboard"]
```
 
## 6. Flujo de la demo en el pitch
 
1. El jurado escanea un QR que abre WhatsApp con el mensaje `ALTA Valle Hermoso` y queda suscrito.
2. La maqueta del talud muestra el LED en verde y el dashboard en "Estable".
3. Se moja el suelo: la humedad sube, el sistema pasa a **Precaución** con LED amarillo y llega el aviso preventivo por WhatsApp.
4. Se inclina el talud: el sistema pasa a **Peligro** con LED rojo, buzzer, banner rojo y un WhatsApp con el punto seguro y la ruta. El dashboard muestra los mensajes entregados.
5. Se desconecta el nodo: el dashboard marca "nodo sin señal".
6. Plan B: un video grabado y un evento de prueba insertado a mano en `eventos_riesgo` para mostrar el envío aunque falle el hardware.
 