// Numero de WhatsApp de toda la plataforma: solo staff. Envia las alertas y recibe ALTA y BAJA.
import { get, post } from './cliente'

export const estadoWhatsapp = () => get('whatsapp/estado')
export const vincularWhatsapp = telefono => post('whatsapp/vinculacion', { telefono })
export const cerrarSesionWhatsapp = () => post('whatsapp/cerrar-sesion')

export const fechaHora = valor => new Date(valor).toLocaleString('es-EC', { dateStyle: 'short', timeStyle: 'short' })
