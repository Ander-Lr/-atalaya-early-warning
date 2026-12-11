// Dashboard IoT y alertas de emergencia. Las lecturas vienen de Supabase y el resto
// de la base de Atalaya, siempre por la API v1: el navegador nunca ve claves.
import { del, get, post, put } from './cliente'

export const NIVELES = {
  0: { label: 'Estable', color: 'verde', hex: '#10b981' },
  1: { label: 'Precaución', color: 'amarilla', hex: '#f59e0b' },
  2: { label: 'Peligro', color: 'roja', hex: '#ef4444' },
}

export const TIPOS_EVENTO = {
  deslizamiento: 'Deslizamiento',
  inundacion: 'Inundación',
  nodo_offline: 'Nodo sin señal',
}

export const FUENTES = {
  reglas: { label: 'Reglas', color: 'azul' },
  modelo: { label: 'Modelo ML', color: 'celeste' },
  prueba: { label: 'Prueba', color: 'gris' },
  monitor: { label: 'Monitor', color: 'gris' },
}

export const PLANTILLAS = {
  precaucion: 'Precaución',
  peligro: 'Peligro',
  nodo_offline: 'Nodo sin señal',
  fin_alerta: 'Fin de alerta',
}

export const RANGOS = [
  { valor: '15m', label: '15 min' },
  { valor: '1h', label: '1 hora' },
  { valor: '6h', label: '6 horas' },
  { valor: '24h', label: '24 horas' },
  { valor: '7d', label: '7 días' },
]

export const configuracion = () => get('monitoreo/configuracion')
export const nodos = () => get('monitoreo/nodos')
export const lecturas = (nodoId, rango) => get(`monitoreo/nodos/${encodeURIComponent(nodoId)}/lecturas`, { rango })
export const eventos = (limite = 30) => get('monitoreo/eventos', { limite })
export const alertas = (limite = 20) => get('monitoreo/alertas', { limite })

// Solo staff.
export const nodosRegistrados = () => get('emergencias/nodos')
export const actualizarNodo = (nodoId, datos) => put(`emergencias/nodos/${encodeURIComponent(nodoId)}`, datos)
export const suscriptores = () => get('emergencias/suscriptores')
export const crearSuscriptor = datos => post('emergencias/suscriptores', datos)
export const eliminarSuscriptor = id => del(`emergencias/suscriptores/${id}`)
export const importarSuscriptores = (archivo, zona) => {
  const datos = new FormData()
  datos.append('archivo', archivo)
  if (zona) datos.append('zona', zona)
  return post('emergencias/suscriptores/importar', datos)
}
export const eventoPrueba = datos => post('emergencias/eventos-prueba', datos)
export const reintentar = eventoId => post(`emergencias/eventos/${eventoId}/reintentar`)

export const hace = valor => {
  if (!valor) return 'nunca'
  const segundos = Math.max(0, Math.round((Date.now() - new Date(valor)) / 1000))
  if (segundos < 60) return `hace ${segundos} s`
  if (segundos < 3600) return `hace ${Math.round(segundos / 60)} min`
  if (segundos < 86400) return `hace ${Math.round(segundos / 3600)} h`
  return new Date(valor).toLocaleString('es-EC', { dateStyle: 'short', timeStyle: 'short' })
}
