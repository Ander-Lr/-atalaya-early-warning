# Tecnologías del proyecto y para qué sirve cada una
 
Estado: ✅ implementado · 🟡 en desarrollo · 🔵 propuesto
 
## 1. Hardware y borde (edge)
 
| Tecnología | Para qué | Estado |
|---|---|---|
| **ESP32** | Microcontrolador del nodo: lee los sensores, calcula ángulos, decide la alerta local y publica por WiFi/MQTT | ✅ |
| **ADXL345** (I2C, ±4 g) | Acelerómetro de 3 ejes que funciona como inclinómetro: rot_x y rot_y con `atan2` | ✅ |
| **DHT22** | Temperatura y humedad del aire (contexto climático) | ✅ |
| **Sensor capacitivo de humedad de suelo** (GPIO 34) | Saturación del suelo a 20 cm, que es la principal causa de deslizamientos por lluvia | ✅ (falta calibrar en dos puntos: al aire y en agua) |
| **Sensor de gotas** (GPIO 35) | Detecta si llueve y qué tan mojada está la placa. No mide milímetros | ✅ |
| **LED RGB y buzzer** (GPIO 25/26/27) | Alerta física inmediata en el sitio, aunque no haya internet | ✅ |
| **JSN-SR04T** (ultrasónico resistente al agua) | Nivel de agua en río, quebrada o alcantarilla para la alerta real de inundación. No mide bien a menos de unos 20–25 cm | 🔵 |
| **Pluviómetro de balancín** | Lluvia en mm/h, la variable que usan los umbrales oficiales (40/60/80 mm) | 🔵 opcional |
| **Panel solar y batería 18650** | Autonomía en campo | 🔵 (producción) |
 
**Librerías del firmware:** PubSubClient (MQTT, buffer de 512 B), ArduinoJson (`StaticJsonDocument<384>`), driver del ADXL345 y DHT. Muestreo no bloqueante con `millis()`.
 
## 2. Comunicación
 
| Tecnología | Para qué | Estado |
|---|---|---|
| **MQTT** | Protocolo liviano de publicación y suscripción entre nodos y servicios. Mantiene la conexión abierta, así que el servidor también puede enviarle órdenes al nodo | ✅ |
| **Mosquitto** | Broker MQTT: recibe y reparte los mensajes. No guarda historial | ✅ |
| **Last Will (LWT)** | Si un nodo se cae, el broker publica `offline` sin que haya que programar nada extra. En un sistema de alerta, un nodo mudo también es una alerta | 🔵 |
| **mDNS (`broker.local`) o hotspot con IP fija** | Que la demo no dependa de la IP de la red local | 🔵 (urgente para el pitch) |
| **LoRa / LoRaWAN** | Alcance de kilómetros sin WiFi en zonas rurales (Alluriquín, Valle Hermoso) | 🔵 (producción) |
 
## 3. Backend y datos
 
| Tecnología | Para qué | Estado |
|---|---|---|
| **Node.js + `mqtt` + `@supabase/supabase-js`** (`bridge.js`) | Servicio puente: se suscribe a `ecohack/+/sensores`, valida el JSON y lo guarda en la base de datos | ✅ |
| **Supabase (PostgreSQL)** | Base de datos: lecturas, nodos, eventos de riesgo y alertas enviadas. SQL para consultas y para exportar datos de entrenamiento | ✅ |
| **Supabase Realtime** | Envía cada lectura nueva al dashboard por WebSockets, sin recargar la página | ✅ |
| **Row Level Security (RLS)** | El dashboard solo lee con la clave `anon`; los servicios escriben con `service_role` | 🔵 (revisar) |
| **Open-Meteo API** | Pronóstico de lluvia por hora para el punto vigilado. Gratis y sin clave. Permite anticipar la alerta antes de que el suelo se sature | 🔵 |
| **Docker Compose** | Levantar todos los servicios con un comando, igual en la laptop y en un servidor | 🔵 |
 
## 4. Inteligencia
 
| Tecnología | Para qué | Estado |
|---|---|---|
| **Motor de reglas** (umbrales y velocidad de cambio) | Decide el nivel de riesgo 0/1/2 de forma explicable y segura. Es la base del sistema | 🟡 (hoy está dentro de bridge.js y del firmware) |
| **Python + scikit-learn (Random Forest)** | Clasificar el riesgo con varias variables a la vez: diferencia con la posición de reposo, velocidad de cambio, humedad, lluvia y pronóstico | 🟡 |
| **FastAPI** | Exponer el modelo como servicio (`POST /predict`) | 🔵 |
| **Detector de fallas de sensores** | Detectar sondas pegadas, saltos imposibles y silencios. Se prueba con el dataset de Mendeley | 🔵 |
| **LLM (API de Claude, OpenAI o Gemini)** | Opcional: ajustar la redacción de la alerta según el nivel y el barrio. **Solo redacta: no decide si hay alerta.** Las plantillas fijas bastan para el pitch | 🔵 opcional |
| **Dataset de Mendeley (CC BY 4.0)** | Datos reales para la demo, clase "normal" del modelo y pruebas de detección de fallas | ✅ analizado |
 
## 5. Presentación y avisos
 
| Tecnología | Para qué | Estado |
|---|---|---|
| **Dashboard web (HTML + Chart.js + Supabase Realtime)** | Monitoreo en tiempo real: estado por nodo, curvas, eventos de riesgo y alertas enviadas. Lee todo desde Supabase (Anderson) | ✅ base / 🟡 ampliación |
| **Atalaya** (proyecto de Anderson, arquitectura Onion) | Envío masivo por **WhatsApp** a suscriptores de la zona afectada y a autoridades. Se le agrega un módulo de emergencias que escucha `eventos_riesgo` por Supabase Realtime | ✅ plataforma / 🟡 módulo de emergencias |
| **Enlace `wa.me` + QR** | Suscripción con consentimiento: el ciudadano (o el jurado) escanea, envía `ALTA <zona>` y queda registrado | 🔵 |
| **OpenStreetMap / Leaflet** | Mapa con los nodos, su nivel de riesgo y las rutas de evacuación hacia puntos seguros | 🔵 |
| **WhatsApp Cloud API (oficial)** | Canal masivo en producción. Los mensajes que inicia el sistema necesitan plantillas aprobadas por Meta | 🔵 (futuro, si Atalaya no la usa ya) |
 
## 6. Prioridad para el pitch
 
1. Red de la demo con hotspot o mDNS, más un video de respaldo.
2. Inclinación relativa a la posición de reposo en el firmware.
3. Alertas por WhatsApp con el módulo de emergencias de Atalaya, que escucha Supabase (el LLM es opcional).
4. Random Forest, solo en la versión honesta: sesiones etiquetadas de la maqueta.
 