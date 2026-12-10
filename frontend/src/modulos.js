// Menu lateral y accesos de Inicio. Cada modulo agrega aqui su entrada y en App.jsx su ruta.
// soloStaff: el modulo solo aparece para cuentas staff; el backend igual lo valida.
export const MODULOS = [
  { id: 'inicio', ruta: '/', label: 'Inicio' },
  {
    id: 'monitoreo', ruta: '/monitoreo', label: 'Monitoreo IoT',
    titulo: 'Monitoreo IoT', desc: 'Nodos, lecturas en vivo, eventos de riesgo y alertas enviadas.', color: '#2a8a28',
  },
  {
    id: 'emergencias', ruta: '/emergencias', label: 'Alertas de emergencia', soloStaff: true,
    titulo: 'Alertas de emergencia', desc: 'Suscriptores por zona, QR de inscripción y eventos de prueba.', color: '#dc2626',
  },
  {
    id: 'asistente', ruta: '/asistente', label: 'Asistente IA',
    titulo: 'Asistente IA', desc: 'Consulta el estado de las zonas y redacta comunicados preventivos.', color: '#7c3aed',
  },
  {
    id: 'whatsapp', ruta: '/whatsapp', label: 'Conectar WhatsApp', soloStaff: true,
    titulo: 'Conectar WhatsApp', desc: 'Vincula el número que envía las alertas y recibe ALTA y BAJA.', color: '#128c4a',
  },
  {
    id: 'notificaciones', ruta: '/notificaciones', label: 'Notificaciones', soloStaff: true,
    titulo: 'Notificaciones', desc: 'Envía correos a las autoridades con la plantilla de Atalaya.', color: '#0284c7',
  },
  {
    id: 'cola', ruta: '/cola-correos', label: 'Cola de correos', soloStaff: true,
    titulo: 'Cola de correos', desc: 'Revisa, pausa o reanuda los correos pendientes.', color: '#c2410c',
  },
  {
    id: 'seguridad', ruta: '/seguridad', label: 'Seguridad',
    titulo: 'Seguridad de la cuenta', desc: 'Doble factor y cambio de contraseña.', color: '#475569',
  },
]

export const modulosVisibles = usuario =>
  MODULOS.filter(m => !m.soloStaff || usuario?.es_staff)
