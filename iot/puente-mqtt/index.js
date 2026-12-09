// Puente MQTT -> Supabase de Atalaya.
//
// Nace de ecohack-espe/bridge.js (el prototipo de la EcoHack): escucha las tramas
// que publica cada nodo ESP32 en <prefijo>/<nodo>/sensores y las guarda en la tabla
// lecturas_sensores de Supabase. De ahi las leen el dashboard de Atalaya y el motor
// de riesgo. Ya no tiene claves escritas en el codigo: todo llega por el entorno.
//
//   MQTT_URL              broker (por defecto el de Compose: mqtt://mosquitto:1883)
//   MQTT_TOPIC            suscripcion (por defecto ecohack/+/sensores)
//   SUPABASE_URL          https://<proyecto>.supabase.co
//   SUPABASE_SERVICE_KEY  clave secreta (sb_secret_... o service_role)
//
// Los registros no llevan claves ni contenido sensible.
'use strict';

const mqtt = require('mqtt');

const MQTT_URL = process.env.MQTT_URL || 'mqtt://mosquitto:1883';
const MQTT_TOPIC = process.env.MQTT_TOPIC || 'ecohack/+/sensores';
// Acepta la Project URL con o sin /rest/v1 al final (Supabase muestra las dos).
const SUPABASE_URL = (process.env.SUPABASE_URL || '').trim().replace(/\/+$/, '').replace(/\/rest\/v1$/, '');
const SUPABASE_KEY = process.env.SUPABASE_SERVICE_KEY || '';

// Los mismos umbrales que usa el firmware del ESP32.
const UMBRAL_INCLINACION = 25.0;
const UMBRAL_SUELO = 80;
const UMBRAL_LLUVIA = 60;

const numero = valor => (typeof valor === 'number' && Number.isFinite(valor) ? valor : null);
const entero = valor => (numero(valor) === null ? null : Math.round(valor));

// ecohack/nodo1/sensores -> nodo1, por si la trama no trae nodo_id.
function nodoDelTema(tema) {
  const partes = tema.split('/');
  return partes.length >= 3 ? partes[partes.length - 2] : null;
}

// Convierte una trama del nodo en una fila de lecturas_sensores. null si no sirve.
function aFila(tema, trama) {
  const nodo = String(trama.nodo_id || nodoDelTema(tema) || '').trim().slice(0, 64);
  if (!nodo) return null;
  const rotX = numero(trama.rot_x);
  const rotY = numero(trama.rot_y);
  const suelo = numero(trama.suelo_20cm);
  const lluvia = numero(trama.gota_lluvia);
  const deslizamiento =
    Math.abs(rotX ?? 0) > UMBRAL_INCLINACION || Math.abs(rotY ?? 0) > UMBRAL_INCLINACION;
  const inundacion = (suelo ?? 0) > UMBRAL_SUELO && (lluvia ?? 0) > UMBRAL_LLUVIA;
  return {
    nodo_id: nodo,
    rot_x: rotX,
    rot_y: rotY,
    rot_z: numero(trama.rot_z),
    accel_x: numero(trama.accel_x),
    accel_y: numero(trama.accel_y),
    accel_z: numero(trama.accel_z),
    suelo_20cm: entero(suelo),
    gota_lluvia: entero(lluvia),
    temperatura: numero(trama.temperatura),
    humedad_aire: numero(trama.humedad_aire),
    alerta_deslizamiento: deslizamiento ? 1 : 0,
    alerta_inundacion: inundacion ? 1 : 0,
  };
}

// Las claves nuevas (sb_...) van solo en apikey; las JWT antiguas tambien en Authorization.
function cabeceras() {
  const base = { apikey: SUPABASE_KEY, 'Content-Type': 'application/json', Prefer: 'return=minimal' };
  if (!SUPABASE_KEY.startsWith('sb_')) base.Authorization = `Bearer ${SUPABASE_KEY}`;
  return base;
}

async function guardar(fila) {
  const respuesta = await fetch(`${SUPABASE_URL}/rest/v1/lecturas_sensores`, {
    method: 'POST',
    headers: cabeceras(),
    body: JSON.stringify(fila),
    signal: AbortSignal.timeout(10000),
  });
  if (!respuesta.ok) {
    let detalle = '';
    try { detalle = (await respuesta.json()).message || ''; } catch { /* sin cuerpo */ }
    throw new Error(`Supabase respondio ${respuesta.status} ${detalle}`.trim());
  }
}

function iniciar() {
  if (!SUPABASE_URL || !SUPABASE_KEY) {
    console.error('[puente] Falta SUPABASE_URL o SUPABASE_SERVICE_KEY (backend/.env.supabase).');
    process.exit(1);
  }
  const cliente = mqtt.connect(MQTT_URL, { reconnectPeriod: 3000, connectTimeout: 10000 });
  let guardadas = 0;

  cliente.on('connect', () => {
    console.log(`[puente] Conectado al broker. Escuchando ${MQTT_TOPIC}`);
    cliente.subscribe(MQTT_TOPIC, { qos: 0 }, error => {
      if (error) console.error('[puente] No se pudo suscribir:', error.message);
    });
  });
  cliente.on('reconnect', () => console.warn('[puente] Reconectando al broker...'));
  cliente.on('error', error => console.error('[puente] Error MQTT:', error.message));

  cliente.on('message', async (tema, mensaje) => {
    let trama;
    try {
      trama = JSON.parse(mensaje.toString());
    } catch {
      console.warn(`[puente] Trama que no es JSON en ${tema}; se descarta.`);
      return;
    }
    const fila = aFila(tema, trama);
    if (!fila) {
      console.warn(`[puente] Trama sin nodo en ${tema}; se descarta.`);
      return;
    }
    try {
      await guardar(fila);
      guardadas += 1;
      if (guardadas % 20 === 1 || fila.alerta_deslizamiento || fila.alerta_inundacion) {
        const alerta = fila.alerta_deslizamiento ? ' DESLIZAMIENTO' : fila.alerta_inundacion ? ' INUNDACION' : '';
        console.log(`[puente] ${fila.nodo_id}: ${guardadas} lecturas guardadas${alerta}`);
      }
    } catch (error) {
      console.error(`[puente] ${fila.nodo_id}: ${error.message}`);
    }
  });

  const cerrar = () => cliente.end(false, () => process.exit(0));
  process.on('SIGTERM', cerrar);
  process.on('SIGINT', cerrar);
}

if (require.main === module) iniciar();

module.exports = { aFila, nodoDelTema };
