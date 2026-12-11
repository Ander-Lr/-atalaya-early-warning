# Contexto del proyecto: Sistema de Alerta Temprana IoT
 
**EcoHack ESPE 2026 · Territorio y Sostenibilidad**
Línea: Prevención y Gestión de Riesgos Naturales
 
| Dato | Valor |
|---|---|
| Evento | EcoHack ESPE, 8–11 de diciembre de 2026 (72 h), Carrera de Tecnologías de la Información, ESPE Sede Santo Domingo |
| Equipo | **Carlos Calapucha:** sensores, ESP32, envío a la nube, Supabase y modelo predictivo. **Anderson Lara:** dashboard, programación de la aplicación y alertas por WhatsApp con Atalaya (ver archivo 05) |
| Estado | Fases 1, 2 y 3 operativas de extremo a extremo. Fase 4 (Machine Learning) en desarrollo |
| Pitch | Viernes 11 de diciembre, 08h00–12h00, presencial |
 
---
 
## 1. El problema en Santo Domingo
 
El hackathon coincide con el pico del Fenómeno de El Niño 2026–2027. La OMM ubica su fase más intensa entre diciembre y enero, y el ERFEN prevé lluvias fuertes en el Litoral hasta abril de 2027.
 
Santo Domingo de los Tsáchilas acumula 95 eventos peligrosos desde la alerta roja nacional del 29 de agosto de 2026 (SitRep SNGR n.º 124): 42 inundaciones, 22 deslizamientos, 15 de erosión hídrica y 4 hundimientos. Casos recientes:
 
- **Socavón de la Av. de los Colonos y Esmeraldas (2 de diciembre):** un bus interprovincial cayó de madrugada en un hundimiento que existía desde octubre. Murieron 2 personas y hubo 13 heridos. El sitio tenía cinta de peligro, pero con poca visibilidad no se vio.
- **Desborde del río Blanco en Valle Hermoso (3 de diciembre):** el agua llegó a las viviendas de noche. Al día siguiente se desbordó el río Baba en San Gabriel.
- **Vía Alóag–Santo Domingo, km 83:** cerrada desde el 5 de noviembre por caída de rocas. El mismo evento dañó la conducción de agua potable de la ciudad, con sectores sin servicio y racionamiento.
- **Inundaciones urbanas:** el protocolo de Bomberos trabaja con umbrales de lluvia (40 / 60 / 80 mm), y el alcantarillado está diseñado para unos 60 mm.
 
**Patrón común:** los puntos de riesgo se conocen, pero la vigilancia es manual o pasiva (patrullajes, cinta de peligro, llamadas al ECU 911). El aviso llega tarde, sobre todo de noche.
 
## 2. La solución
 
Un **sistema de alerta temprana IoT** de bajo costo para taludes y zonas inundables. Tiene cuatro capacidades:
 
1. **Mide de forma continua** con nodos ESP32 en el punto de riesgo: inclinación del terreno, humedad del suelo, lluvia, temperatura y humedad del aire.
2. **Avisa en el sitio aunque no haya internet,** con semáforo LED y buzzer.
3. **Centraliza y analiza** los datos en la nube (Supabase) con reglas de riesgo y, en la Fase 4, un modelo de Machine Learning.
4. **Comunica la alerta** en un dashboard en tiempo real y **por WhatsApp** a la población y a las autoridades de la zona afectada, con instrucciones y rutas de evacuación. El envío se hace con Atalaya, la plataforma de envío masivo de Anderson, que ya funciona.
 
**Supabase es el punto de unión del equipo.** Carlos lleva los datos de los sensores y las alertas del modelo hasta Supabase. Anderson parte de esa base para el dashboard y los envíos por WhatsApp.
 
## 3. Estado actual (según el informe de avance)
 
| Fase | Contenido | Estado |
|---|---|---|
| 1. Hardware y firmware | ESP32 + ADXL345 (I2C, ±4 g) + DHT22 + sensor de suelo a 20 cm y sensor de gotas (ADC1, GPIO 34/35) + LED RGB y buzzer (GPIO 25/26/27). Muestreo no bloqueante cada 3 s, buffer MQTT de 512 B, reconexión del bus I2C | ✅ Operativa |
| 2. Nube | Mosquitto (`ecohack/nodo1/sensores`, `ecohack/nodo1/actuadores`) → `bridge.js` (Node.js) → Supabase, tabla `lecturas_sensores` con Realtime | ✅ Operativa |
| 3. Visualización | `index.html` con Supabase Realtime y Chart.js: historial, curva de inclinación y banner verde/rojo | ✅ Operativa |
| 4. Machine Learning | Random Forest en Python, clases 0 Normal / 1 Precaución / 2 Peligro, que publica órdenes a `actuadores` y registra la alerta en Supabase (`eventos_riesgo`) | ⏳ En desarrollo (Carlos) |
| 5. Alertas por WhatsApp | Atalaya escucha `eventos_riesgo` en Supabase y envía mensajes a los suscriptores de la zona | ⏳ En integración (Anderson) |
 
## 4. Dataset de referencia
 
**Mendeley Data, DOI 10.17632/9w43sg73bt.1 (CC BY 4.0).** Proviene de un sistema LoRaWAN de monitoreo de taludes desarrollado en Tailandia, con hardware casi igual al nuestro.
 
- 40.637 lecturas de 2 nodos, entre el 13 de marzo y el 15 de abril de 2025.
- **No registra ningún deslizamiento:** solo la instalación y una prueba manual de inclinación.
- **Calidad de datos:** columnas "Acceleration" mal etiquetadas (son giroscopio en rad/s), humedad de suelo sin calibrar, sondas pegadas cerca de 100, vibración casi siempre en cero, entre 16 y 19 % de paquetes perdidos y huecos de hasta 6,5 días.
- **Sirve para:** alimentar la demo con datos reales, entrenar la detección de fallas de sensores y fijar la posición de reposo de la inclinación.
- **No sirve para:** entrenar un clasificador de deslizamientos ni medir lluvia en milímetros.
 
 
1. **Inclinación relativa a la posición de reposo:** hoy el umbral (> 25°) se aplica al ángulo absoluto, y en reposo el nodo marca unos −23°. Hay que calibrar la posición de reposo al encender y alertar por la diferencia.
2. **Alerta temprana y no solo de derrumbe:** hace falta un nivel de precaución con pocos grados de cambio sostenido o con la velocidad de cambio.
3. **Inundación sin sensor de nivel:** la alerta de inundación hoy depende de la lluvia y el suelo. La propuesta es añadir un JSN-SR04T para el nivel de agua.
4. **Nombres honestos:** el sensor de gotas mide qué tan mojada está la placa, no la intensidad de la lluvia; la humedad de suelo es un índice hasta calibrarla.
5. **Seguridad en Supabase:** el dashboard solo lee, con RLS, y el bridge escribe con la clave `service_role`.
6. **Red en la demo:** el broker está en una IP local (192.168.0.105). Hay que usar un hotspot o mDNS y llevar un video de respaldo.
7. **Contrato en Supabase:** Carlos y Anderson tienen que acordar esta noche las tablas compartidas (`lecturas_sensores`, `eventos_riesgo`, `nodos`) y no cambiarlas antes del pitch. Detalle en el archivo 05.
8. **Modelo honesto:** sin deslizamientos reales, el Random Forest se entrena con sesiones etiquetadas de la maqueta más datos normales, y se presenta como prueba de concepto.
 
## 6. Fuentes
 
- Mendeley Data, dataset 9w43sg73bt: https://data.mendeley.com/datasets/9w43sg73bt/1
- SitRep SNGR n.º 124 (29/08 al 04/12/2026), publicado por Teleamazonas
- Primicias: cierre del km 83 de la vía Alóag–Santo Domingo y daño a la tubería de agua potable
- Vistazo y Extra: caída de un bus en un socavón en Santo Domingo (2 de diciembre de 2026)
- El Comercio y Primicias: desbordes de los ríos Blanco y Baba (3 y 4 de diciembre de 2026)
- El Universo: estaciones meteorológicas y protocolo de lluvias de Bomberos de Santo Domingo
- Informe Técnico de Avance del equipo, EcoHack ESPE
 