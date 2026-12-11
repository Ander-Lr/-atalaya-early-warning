# Contexto actual del proyecto: división del trabajo y alertas por WhatsApp
 
**EcoHack ESPE 2026 · Sistema de Alerta Temprana IoT para deslizamientos e inundaciones (Santo Domingo)**
 
Este documento complementa los archivos 01 a 04. Define quién hace qué, cómo se conectan las dos mitades del sistema y cómo se reutiliza **Atalaya**, el proyecto de envío masivo por WhatsApp de Anderson, para avisar emergencias.
 
---
 
## 1. División del trabajo
 
| | **Carlos Calapucha** | **Anderson Lara** |
|---|---|---|
| Rol | Datos y predicción | Aplicación y comunicación |
| Responsable de | Sensores y ESP32, envío por MQTT, ingesta a Supabase, motor de riesgo y modelo predictivo (Random Forest) | Dashboard con datos de Supabase, toda la programación de la aplicación y alertas masivas por WhatsApp con Atalaya |
| Entrega al otro | Lecturas en `lecturas_sensores` y **eventos de alerta** en `eventos_riesgo` | Estado de cada alerta enviada en `alertas_enviadas` |
| Estado | Fases 1–3 operativas; modelo en desarrollo | Dashboard base operativo; Atalaya completo y funcional como proyecto aparte |
 
**La frontera entre los dos es Supabase.** Carlos escribe y Anderson lee. Ninguno depende del código del otro: solo del formato de las tablas.
 
```mermaid
flowchart LR
    subgraph C["Carlos: datos y predicción"]
        S["Sensores + ESP32"] --> M["Mosquitto"]
        M --> I["Ingesta"]
        M --> R["Motor de riesgo<br/>reglas + Random Forest"]
    end
    subgraph SB["Supabase (contrato compartido)"]
        L[("lecturas_sensores")]
        E[("eventos_riesgo")]
        A[("alertas_enviadas")]
        K[("suscriptores")]
    end
    subgraph AN["Anderson: aplicación y comunicación"]
        D["Dashboard web"]
        W["Atalaya<br/>módulo de emergencias"]
    end
    I --> L
    R --> E
    L -->|"Realtime"| D
    E -->|"Realtime"| D
    E -->|"Realtime"| W
    K --> W
    W --> A
    A -->|"Realtime"| D
    W -->|"WhatsApp"| P["Población, COE,<br/>Bomberos"]
```
 
## 2. Contrato de datos entre Carlos y Anderson
 
Lo más importante esta noche es **acordar estas tablas y no cambiarlas antes del pitch**.
 
### `eventos_riesgo` (escribe Carlos, lee Anderson)
 
| Campo | Tipo | Ejemplo | Nota |
|---|---|---|---|
| `id` | bigint | 101 | |
| `created_at` | timestamptz | 2026-12-11 07:45 | |
| `nodo_id` | text | `nodo1` | |
| `zona` | text | `Valle Hermoso` | Para elegir a quién avisar |
| `nivel` | int | 0 / 1 / 2 | Normal / Precaución / Peligro |
| `nivel_anterior` | int | 1 | Para avisar solo cuando el nivel cambia |
| `tipo` | text | `deslizamiento` / `inundacion` / `nodo_offline` | |
| `motivo` | text | `inclinacion +6° en 10 min, suelo saturado` | Texto corto y legible |
| `fuente` | text | `reglas` / `modelo` | Para ser honestos en el pitch |
| `probabilidad` | real | 0.87 | Solo si la da el modelo |
 
**Regla:** Carlos inserta una fila **solo cuando el nivel cambia**, no en cada lectura. Así Atalaya no repite mensajes.
 
### `suscriptores` (administra Anderson)
 
`telefono` (formato E.164, +593…), `nombre`, `zona`, `rol` (`ciudadano` / `autoridad`), `activo`, `consentimiento_at`.
 
### `alertas_enviadas` (escribe Anderson)
 
`evento_id`, `suscriptor_id`, `plantilla`, `estado` (`en_cola` / `enviado` / `entregado` / `fallido`), `enviado_at`. El dashboard la muestra en vivo. Se guarda el id del suscriptor y no su teléfono, para que el dashboard público no exponga números.
 
## 3. Dashboard (Anderson)
 
Lee todo desde Supabase con la clave `anon` (solo lectura con RLS) y se actualiza por Realtime:
 
1. **Estado por nodo:** semáforo 0/1/2, última lectura y si el nodo está en línea.
2. **Series en vivo:** inclinación relativa a la posición de reposo, humedad del suelo y lluvia.
3. **Línea de tiempo de eventos** con el nivel, el motivo y la fuente (reglas o modelo).
4. **Panel de alertas enviadas:** cuántos mensajes salieron por evento, entregados y fallidos (de `alertas_enviadas`).
5. **Mapa** (Leaflet + OpenStreetMap) con los nodos, la zona afectada y los puntos seguros.
 
## 4. Integrar Atalaya para emergencias
 
### Idea
 
Atalaya ya resuelve lo difícil: enviar a muchos números por WhatsApp. Para emergencias se le agrega **un módulo nuevo** que escucha `eventos_riesgo` y dispara una campaña inmediata a los suscriptores de la zona afectada.
 
Como Atalaya usa **arquitectura Onion**, el cambio entra sin tocar el núcleo:
 
| Capa Onion | Qué se agrega |
|---|---|
| **Dominio** | Entidad `AlertaEmergencia` (zona, nivel, tipo, motivo) y regla "solo se avisa cuando el nivel sube o baja" |
| **Aplicación** | Caso de uso `EnviarAlertaEmergencia`: elige plantilla por nivel, obtiene los suscriptores de la zona y crea un envío con **prioridad máxima** usando el envío masivo que ya existe |
| **Infraestructura (entrada)** | Adaptador `SupabaseRealtimeListener`: se suscribe a los INSERT de `eventos_riesgo` |
| **Infraestructura (salida)** | Repositorio de suscriptores en Supabase y registro de estados en `alertas_enviadas`. El envío por WhatsApp usa el adaptador que Atalaya ya tiene |
 
### Por qué escuchar con Realtime y no con un webhook
 
Un webhook de Supabase necesita que Atalaya tenga una URL pública. En el pitch Atalaya corre en una laptop detrás de un hotspot. Con **Supabase Realtime**, Atalaya abre la conexión hacia afuera y recibe los eventos sin exponer nada. En producción se puede cambiar a webhook o a una cola.
 
### Flujo de una alerta
 
```mermaid
sequenceDiagram
    participant R as Motor de riesgo (Carlos)
    participant DB as Supabase
    participant MS as Atalaya (Anderson)
    participant WA as WhatsApp
    participant D as Dashboard
 
    R->>DB: INSERT eventos_riesgo (nivel 1 → 2, zona Valle Hermoso)
    DB-->>MS: evento por Realtime
    MS->>MS: ¿cambió el nivel? ¿pasó el tiempo de espera?
    MS->>DB: suscriptores activos de la zona + autoridades
    MS->>MS: arma el mensaje con la plantilla del nivel 2
    MS->>WA: envío masivo con prioridad máxima
    MS->>DB: INSERT alertas_enviadas (en_cola → enviado → entregado)
    DB-->>D: el dashboard muestra la alerta y los envíos en vivo
```
 
### Plantillas por nivel (borrador)
 
| Plantilla | Texto |
|---|---|
| `precaucion` | ⚠️ *PRECAUCIÓN – {zona}*. El sensor {nodo} detecta {motivo}. Mantente atento y ten lista tu mochila de emergencia. Ante cualquier novedad: ECU 911. |
| `peligro` | 🔴 *ALERTA DE {tipo} – {zona}*. {motivo}. **Evacúa ahora hacia {punto_seguro}** por {ruta}. No cruces quebradas ni ríos. Emergencias: 911. |
| `nodo_offline` | ℹ️ El sensor {nodo} de {zona} perdió la señal. El equipo técnico fue notificado. *(solo para autoridades)* |
| `fin_alerta` | ✅ *{zona}*: las lecturas volvieron a la normalidad. Sigue las indicaciones oficiales. |
 
Las plantillas son fijas. Si quieren usar un LLM, que solo ajuste la redacción y que nunca decida si se envía.
 
### Reglas para evitar el spam
 
- Enviar **solo cuando el nivel cambia**, nunca en cada lectura.
- Esperar un tiempo mínimo por zona y nivel (por ejemplo, 15 minutos) antes de repetir.
- Escalar siempre de inmediato: si pasa de 1 a 2, se envía aunque esté corriendo el tiempo de espera.
- Enviar `fin_alerta` solo después de que el nivel se mantenga estable un tiempo.
- Primero autoridades y luego ciudadanos de la zona: mismo evento, dos envíos.
 
### Suscripción con consentimiento
 
Solo se avisa a quien se inscribe. En la demo, un **QR con un enlace `wa.me`** abre un mensaje ya escrito (`ALTA Valle Hermoso`) y Atalaya registra el número en `suscriptores`. El jurado se inscribe y recibe la alerta en vivo en su celular.
 
### Puntos a confirmar de Atalaya
 
- **Cómo envía:** si usa la API oficial de WhatsApp (Cloud API), los mensajes que inicia la empresa necesitan **plantillas aprobadas por Meta**, y eso no se consigue antes de mañana: para la demo conviene usar números que escribieron primero al bot (ventana de 24 h). Si usa una librería no oficial (tipo WhatsApp Web), funciona para la demo, pero los envíos masivos pueden bloquear el número: usen un número de prueba.
- **Velocidad y cola:** ¿cuántos mensajes por minuto envía? Las emergencias deben **saltarse la cola** de las campañas normales.
- **Plan B:** si falla WhatsApp, enviar la misma alerta por SMS.
 
## 5. Qué necesito de Supabase y qué pedirle a Carlos
 
Mi parte empieza en la base que Carlos ya creó (proyecto `ecohack-espe`). Para no depender de él a cada rato:
 
### Pedirle a Carlos
 
| # | Qué pedir | Para qué |
|---|---|---|
| 1 | **Que me agregue como miembro del proyecto `ecohack-espe` en Supabase.** Si no se puede, que me pase la Project URL, la clave `anon` y la clave `service_role` **por mensaje privado**, nunca en el grupo ni en el repositorio | Leer datos, crear mis tablas y que Atalaya escuche Realtime |
| 2 | El **esquema exacto de `lecturas_sensores`**: nombres, tipos y unidades de cada columna, y los valores de `nodo_id` | Armar el dashboard sin adivinar campos |
| 3 | Que cree **`eventos_riesgo`** con el SQL de abajo (o que me deje crearla) y que su motor de riesgo **inserte una fila solo cuando cambia el nivel** | Es lo que dispara los WhatsApp |
| 4 | Qué significa exactamente cada nivel (1 y 2) y el texto de `motivo` que va a escribir | Redactar las plantillas sin contradecir al modelo |
| 5 | Confirmar la **seguridad**: que la clave `anon` solo pueda leer (si el `GRANT` del informe dio INSERT a `anon`, quitarlo) y que `bridge.js` escriba con `service_role` | Que nadie pueda insertar datos o alertas falsas desde el dashboard público |
| 6 | Activar **Realtime** también en `eventos_riesgo` (en `lecturas_sensores` ya está) | Que el dashboard y Atalaya reciban los eventos al instante |
| 7 | Los datos del nodo de la maqueta para la tabla **`nodos`**: zona (por ejemplo, Valle Hermoso), punto seguro y ruta de evacuación | Saber a quién avisar y qué ruta poner en el mensaje |
| 8 | Una **hora para la prueba conjunta** y avisarme cuando el nodo esté encendido | Prueba completa: maqueta → Supabase → WhatsApp |
 
### SQL para `eventos_riesgo` y `nodos` (pasárselo a Carlos)
 
```sql
create table if not exists public.eventos_riesgo (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  nodo_id text not null,
  zona text,
  nivel smallint not null check (nivel between 0 and 2),
  nivel_anterior smallint check (nivel_anterior between 0 and 2),
  tipo text not null check (tipo in ('deslizamiento', 'inundacion', 'nodo_offline')),
  motivo text,
  fuente text not null default 'reglas' check (fuente in ('reglas', 'modelo', 'prueba')),
  probabilidad real
);
alter table public.eventos_riesgo enable row level security;
create policy "eventos_lectura" on public.eventos_riesgo for select to anon using (true);
alter publication supabase_realtime add table public.eventos_riesgo;
 
create table if not exists public.nodos (
  nodo_id text primary key,
  nombre text,
  zona text not null,
  lat double precision,
  lon double precision,
  tipo text,
  punto_seguro text,
  ruta text
);
alter table public.nodos enable row level security;
create policy "nodos_lectura" on public.nodos for select to anon using (true);
```
 
### Lo que hago yo en Supabase
 
```sql
create table if not exists public.suscriptores (
  id bigint generated always as identity primary key,
  telefono text not null unique,
  nombre text,
  zona text not null,
  rol text not null default 'ciudadano' check (rol in ('ciudadano', 'autoridad')),
  activo boolean not null default true,
  consentimiento_at timestamptz not null default now()
);
-- Con RLS activado y sin política para anon, solo Atalaya (service_role) la lee: los teléfonos no se exponen.
alter table public.suscriptores enable row level security;
 
create table if not exists public.alertas_enviadas (
  id bigint generated always as identity primary key,
  evento_id bigint references public.eventos_riesgo(id),
  suscriptor_id bigint references public.suscriptores(id),
  plantilla text not null,
  estado text not null default 'en_cola' check (estado in ('en_cola', 'enviado', 'entregado', 'fallido')),
  enviado_at timestamptz not null default now()
);
alter table public.alertas_enviadas enable row level security;
create policy "alertas_lectura" on public.alertas_enviadas for select to anon using (true);
alter publication supabase_realtime add table public.alertas_enviadas;
```
 
Para probar sin la maqueta, inserto eventos de prueba yo mismo:
 
```sql
insert into public.eventos_riesgo (nodo_id, zona, nivel, nivel_anterior, tipo, motivo, fuente)
values ('nodo1', 'Valle Hermoso', 2, 1, 'deslizamiento', 'inclinación +12° en 5 min', 'prueba');
```
 
## 6. Qué hace cada uno esta noche
 
| Carlos | Anderson |
|---|---|
| Crear `eventos_riesgo` con el contrato de arriba e insertar solo cuando cambia el nivel | Crear `suscriptores` y `alertas_enviadas` con RLS |
| Inclinación relativa a la posición de reposo en el firmware | Módulo de emergencias en Atalaya: listener de Realtime, caso de uso y plantillas |
| Reglas 0/1/2 funcionando (el modelo, si alcanza el tiempo) | Paneles de eventos y de alertas enviadas en el dashboard |
| Hotspot e IP fija o `broker.local` para el broker | QR de suscripción y prueba completa con 2 o 3 celulares |
| **Juntos:** prueba completa (inclinar la maqueta → alerta en WhatsApp) y grabar el video de respaldo | |
 
## 7. Cómo contarlo en el pitch
 
> "Carlos convierte el talud en datos y los datos en una decisión. Anderson convierte esa decisión en un mensaje que llega al celular de cada vecino de la zona en segundos, usando una plataforma de envío masivo que ya funciona."
 
El valor diferencial: **la alerta no se queda en un dashboard que nadie mira de madrugada; llega al WhatsApp de la gente**, el canal que más usa la población.
 