import { useEffect, useState } from 'react'
import QRCode from 'qrcode'
import { sileo } from 'sileo'
import AlertBox from '../components/auth/AlertBox'
import Boton, { BotonMini } from '../components/ui/Boton'
import { claseEntrada, Etiqueta } from '../components/ui/Campo'
import { confirmar } from '../components/ui/confirmar'
import Insignia from '../components/ui/Insignia'
import Pagina, { Vacio } from '../components/ui/Pagina'
import Tarjeta from '../components/ui/Tarjeta'
import { ContenedorTabla, Tabla } from '../components/ui/Tabla'
import useSondeo from '../hooks/useSondeo'
import * as api from '../api/emergencias'
import { NIVELES, PLANTILLAS, hace } from '../api/emergencias'
import { Cargador, EsqueletoTabla } from '../components/ui/Carga'

// QR que abre WhatsApp con "ALTA <zona>" ya escrito: el vecino solo pulsa enviar.
function QrZona({ numero, zona }) {
  const [imagen, setImagen] = useState('')
  const enlace = `https://wa.me/${numero}?text=${encodeURIComponent(`ALTA ${zona}`)}`
  useEffect(() => {
    let vigente = true
    QRCode.toDataURL(enlace, { width: 220, margin: 1 }).then(url => vigente && setImagen(url)).catch(() => {})
    return () => { vigente = false }
  }, [enlace])
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-gray-200 bg-white p-4 text-center">
      {imagen && <img src={imagen} alt={`QR para suscribirse a ${zona}`} className="size-[180px]" />}
      <strong className="text-[0.9rem]">{zona}</strong>
      <a href={enlace} target="_blank" rel="noreferrer" className="break-all text-[0.72rem] text-marca-enlace underline">{enlace}</a>
    </div>
  )
}

const VACIO = { telefono: '', zona: '', rol: 'autoridad', nombre: '' }

export default function AlertasEmergenciaPage() {
  const config = useSondeo(api.configuracion, 60000)
  const lista = useSondeo(api.suscriptores, 10000)
  const alertas = useSondeo(() => api.alertas(10), 5000)
  const nodos = useSondeo(api.nodos, 15000)
  const [form, setForm] = useState(VACIO)
  const [prueba, setPrueba] = useState({ nodo_id: '', nivel: 2, tipo: 'deslizamiento', motivo: '' })
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)

  const zonas = config.datos?.zonas || []
  const numero = config.datos?.numero_whatsapp
  const listaNodos = nodos.datos?.nodos || []
  const suscriptores = lista.datos?.suscriptores || []

  const accion = async (fn, exito) => {
    setOcupado(true); setError('')
    try { await fn(); exito() } catch (err) { setError(err.mensajeUsuario) } finally { setOcupado(false) }
  }

  const guardar = e => {
    e.preventDefault()
    accion(() => api.crearSuscriptor({ ...form, zona: form.zona || zonas[0] }), () => {
      sileo.success({ title: 'Suscriptor guardado', description: form.nombre || form.zona })
      setForm(VACIO); lista.recargar()
    })
  }

  const eliminar = s => confirmar({
    titulo: `¿Eliminar a ${s.nombre || s.telefono}?`,
    descripcion: 'Dejará de recibir alertas de emergencia.',
    alConfirmar: () => accion(() => api.eliminarSuscriptor(s.id), () => lista.recargar()),
  })

  const simular = e => {
    e.preventDefault()
    const nodo = prueba.nodo_id || listaNodos[0]?.nodo_id
    accion(() => api.eventoPrueba({ ...prueba, nodo_id: nodo, nivel: Number(prueba.nivel) }), () =>
      sileo.success({ title: 'Evento de prueba registrado', description: 'El trabajador de alertas lo enviará en unos segundos.' }))
  }

  const reintentar = id => accion(() => api.reintentar(id), () => {
    sileo.success({ title: 'Reintento enviado' }); alertas.recargar()
  })

  return (
    <Pagina titulo="Alertas de emergencia" subtitulo="Suscriptores por zona, QR de inscripción y pruebas del envío por WhatsApp">
      {config.datos && !config.datos.supabase && (
        <AlertBox type="advertencia">Supabase no está configurado: crea <code>backend/.env.supabase</code>.</AlertBox>
      )}
      <AlertBox>{error || lista.error}</AlertBox>

      <Tarjeta titulo="Inscripción por WhatsApp" className="mb-6">
        <p className="mb-4 text-[0.85rem] text-gray-500">
          El vecino escanea el QR de su zona y envía el mensaje. Atalaya lo registra y le confirma. Para salir, escribe BAJA.
        </p>
        {!numero && (
          <AlertBox type="info">Define EMERGENCIAS_NUMERO_WHATSAPP en backend/.env.supabase con el número vinculado (ej. 593991234567) para generar los QR.</AlertBox>
        )}
        {numero && !config.datos && <Cargador mensaje="Preparando los QR de cada zona..." compacto />}
        {numero && (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
            {zonas.map(z => <QrZona key={z} numero={numero} zona={z} />)}
            {!zonas.length && <Vacio>No hay zonas: registra los nodos en Supabase.</Vacio>}
          </div>
        )}
      </Tarjeta>

      <div className="mb-6 grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Tarjeta titulo="Registrar autoridad o ciudadano">
          <form onSubmit={guardar} className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Etiqueta>Teléfono</Etiqueta>
              <input className={claseEntrada} required placeholder="0991234567" value={form.telefono} onChange={e => setForm({ ...form, telefono: e.target.value })} />
            </div>
            <div>
              <Etiqueta>Nombre</Etiqueta>
              <input className={claseEntrada} placeholder="COE cantonal" value={form.nombre} onChange={e => setForm({ ...form, nombre: e.target.value })} />
            </div>
            <div>
              <Etiqueta>Zona</Etiqueta>
              <select className={claseEntrada} value={form.zona || zonas[0] || ''} onChange={e => setForm({ ...form, zona: e.target.value })}>
                {zonas.map(z => <option key={z}>{z}</option>)}
              </select>
            </div>
            <div>
              <Etiqueta>Rol</Etiqueta>
              <select className={claseEntrada} value={form.rol} onChange={e => setForm({ ...form, rol: e.target.value })}>
                <option value="autoridad">Autoridad (recibe primero)</option>
                <option value="ciudadano">Ciudadano</option>
              </select>
            </div>
            <div className="sm:col-span-2"><Boton type="submit" cargando={ocupado} disabled={!zonas.length}>Guardar suscriptor</Boton></div>
          </form>
        </Tarjeta>

        <Tarjeta titulo="Simular un evento (plan B del pitch)">
          <p className="mb-3 text-[0.8rem] text-gray-500">Inserta una fila en eventos_riesgo con fuente «prueba». Se avisa igual que un evento real.</p>
          <form onSubmit={simular} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Etiqueta>Nodo</Etiqueta>
              <select className={claseEntrada} value={prueba.nodo_id || listaNodos[0]?.nodo_id || ''} onChange={e => setPrueba({ ...prueba, nodo_id: e.target.value })}>
                {listaNodos.map(n => <option key={n.nodo_id} value={n.nodo_id}>{n.nombre || n.nodo_id} · {n.zona} (hoy {NIVELES[n.nivel].label})</option>)}
              </select>
            </div>
            <div>
              <Etiqueta>Nuevo nivel</Etiqueta>
              <select className={claseEntrada} value={prueba.nivel} onChange={e => setPrueba({ ...prueba, nivel: e.target.value })}>
                {[0, 1, 2].map(n => <option key={n} value={n}>{n} · {NIVELES[n].label}</option>)}
              </select>
            </div>
            <div>
              <Etiqueta>Tipo</Etiqueta>
              <select className={claseEntrada} value={prueba.tipo} onChange={e => setPrueba({ ...prueba, tipo: e.target.value })}>
                <option value="deslizamiento">Deslizamiento</option>
                <option value="inundacion">Inundación</option>
              </select>
            </div>
            <div>
              <Etiqueta>Motivo</Etiqueta>
              <input className={claseEntrada} maxLength={200} placeholder="inclinación +12° en 5 min" value={prueba.motivo} onChange={e => setPrueba({ ...prueba, motivo: e.target.value })} />
            </div>
            <div className="sm:col-span-2"><Boton type="submit" variante="peligro" cargando={ocupado} disabled={!listaNodos.length}>Registrar evento de prueba</Boton></div>
          </form>
        </Tarjeta>
      </div>

      <ContenedorTabla titulo="Últimas alertas" className="mb-6">
        <Tabla>
          <thead><tr><th>Evento</th><th>Plantilla</th><th>Entregados</th><th>Fallidos</th><th></th></tr></thead>
          <tbody>
            {(alertas.datos?.alertas || []).map(a => (
              <tr key={a.evento_id}>
                <td>#{a.evento_id} · {a.zona}<div className="text-[0.72rem] text-gray-400">{hace(a.ultima)}</div></td>
                <td>{PLANTILLAS[a.plantilla] || a.plantilla}</td>
                <td>{a.entregados + a.enviados} de {a.total}</td>
                <td>{a.fallidos ? <Insignia color="roja">{a.fallidos}</Insignia> : '0'}</td>
                <td>{a.fallidos > 0 && <BotonMini color="amarillo" disabled={ocupado} onClick={() => reintentar(a.evento_id)}>Reintentar</BotonMini>}</td>
              </tr>
            ))}
          </tbody>
        </Tabla>
        {!alertas.datos && !alertas.error && <EsqueletoTabla columnas={4} filas={3} />}
        {alertas.datos && !alertas.datos.alertas?.length && <Vacio>Aún no hay alertas.</Vacio>}
      </ContenedorTabla>

      <ContenedorTabla titulo={`Suscriptores (${suscriptores.length})`}>
        <Tabla>
          <thead><tr><th>Teléfono</th><th>Nombre</th><th>Zona</th><th>Rol</th><th>Estado</th><th></th></tr></thead>
          <tbody>
            {suscriptores.map(s => (
              <tr key={s.id}>
                <td>+{s.telefono}</td>
                <td>{s.nombre || '—'}</td>
                <td>{s.zona}</td>
                <td><Insignia color={s.rol === 'autoridad' ? 'azul' : 'gris'}>{s.rol === 'autoridad' ? 'Autoridad' : 'Ciudadano'}</Insignia></td>
                <td>{s.activo ? <Insignia color="verde">Activo</Insignia> : <Insignia>De baja</Insignia>}</td>
                <td><BotonMini color="rojo" onClick={() => eliminar(s)}>Eliminar</BotonMini></td>
              </tr>
            ))}
          </tbody>
        </Tabla>
        {!lista.datos && !lista.error && <EsqueletoTabla columnas={6} />}
        {lista.datos && !suscriptores.length && <Vacio>Nadie se ha inscrito todavía.</Vacio>}
      </ContenedorTabla>
    </Pagina>
  )
}
