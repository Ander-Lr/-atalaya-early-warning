import { useEffect, useMemo, useState } from 'react'
import QRCode from 'qrcode'
import { Link } from 'react-router-dom'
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
const EJEMPLO_CSV = 'telefono,zona,nombre,rol\n0991234567,,María Pérez,ciudadano\n0997654321,,COE cantonal,autoridad\n'

// Alta masiva: telefono obligatorio; zona, nombre y rol opcionales. La zona elegida
// aquí cubre las filas sin zona. Cada fila con error se informa con su línea.
function ImportarCsv({ zonas, alImportar }) {
  const [archivo, setArchivo] = useState(null)
  const [zona, setZona] = useState('')
  const [resultado, setResultado] = useState(null)
  const [error, setError] = useState('')
  const [subiendo, setSubiendo] = useState(false)
  const [clave, setClave] = useState(0)

  const plantilla = useMemo(() => URL.createObjectURL(new Blob([EJEMPLO_CSV], { type: 'text/csv' })), [])
  useEffect(() => () => URL.revokeObjectURL(plantilla), [plantilla])

  const importar = async e => {
    e.preventDefault(); setSubiendo(true); setError(''); setResultado(null)
    try {
      const r = await api.importarSuscriptores(archivo, zona || zonas[0])
      setResultado(r)
      sileo.success({ title: 'Importación terminada', description: `${r.nuevos} nuevos · ${r.actualizados} actualizados` })
      setArchivo(null); setClave(k => k + 1); alImportar()
    } catch (err) { setError(err.mensajeUsuario) } finally { setSubiendo(false) }
  }

  return (
    <Tarjeta titulo="Importar números desde CSV" className="mb-6">
      <p className="mb-3 text-[0.8rem] text-gray-500">
        Columnas: <code>telefono,zona,nombre,rol</code> (con o sin encabezado, separadas por coma o punto y coma).
        Solo el teléfono es obligatorio; un número que ya existe se actualiza.{' '}
        <a href={plantilla} download="plantilla-suscriptores.csv" className="font-semibold text-marca-enlace underline">Descargar plantilla</a>
      </p>
      <AlertBox>{error}</AlertBox>
      <form onSubmit={importar} className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_220px_auto] sm:items-end">
        <div>
          <Etiqueta>Archivo .csv (máx. 1 MB)</Etiqueta>
          <input key={clave} type="file" accept=".csv,text/csv" required className={claseEntrada} onChange={e => setArchivo(e.target.files?.[0] || null)} />
        </div>
        <div>
          <Etiqueta>Zona para filas sin zona</Etiqueta>
          <select className={claseEntrada} value={zona || zonas[0] || ''} onChange={e => setZona(e.target.value)}>
            {zonas.map(z => <option key={z}>{z}</option>)}
          </select>
        </div>
        <Boton type="submit" cargando={subiendo} disabled={!archivo || !zonas.length}>Importar</Boton>
      </form>
      {!zonas.length && <p className="mt-2 text-[0.78rem] text-gray-500">Primero asigna una zona a un nodo en «Nodos y zonas».</p>}
      {resultado && (
        <div className="mt-4 text-[0.82rem]">
          <div className="flex flex-wrap gap-2">
            <Insignia color="verde">{resultado.nuevos} nuevos</Insignia>
            <Insignia color="azul">{resultado.actualizados} actualizados</Insignia>
            {resultado.total_errores > 0 && <Insignia color="roja">{resultado.total_errores} con error</Insignia>}
          </div>
          {resultado.errores.length > 0 && (
            <ul className="mt-2 max-h-40 list-disc overflow-auto pl-5 text-gray-600">
              {resultado.errores.map(f => <li key={f.linea}>Línea {f.linea}: {f.motivo}</li>)}
              {resultado.total_errores > resultado.errores.length && <li>… y {resultado.total_errores - resultado.errores.length} más.</li>}
            </ul>
          )}
        </div>
      )}
    </Tarjeta>
  )
}

// Cada nodo aparece solo con su primera lectura. El staff le asigna la zona, el punto
// seguro y la ruta de evacuación: es lo que dicen las alertas de esa zona.
function NodosYZonas({ registrados, alGuardar }) {
  const [editando, setEditando] = useState(null)
  const [datos, setDatos] = useState({})
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const lista = registrados.datos?.nodos || []
  const campo = nombre => e => setDatos({ ...datos, [nombre]: e.target.value })

  const editar = n => {
    setEditando(n.nodo_id); setError('')
    setDatos({ zona: n.zona || '', nombre: n.nombre || '', punto_seguro: n.punto_seguro || '', ruta: n.ruta || '' })
  }
  const guardar = async e => {
    e.preventDefault(); setGuardando(true); setError('')
    try {
      await api.actualizarNodo(editando, datos)
      sileo.success({ title: 'Nodo actualizado', description: `${editando} · ${datos.zona}` })
      setEditando(null); alGuardar()
    } catch (err) { setError(err.mensajeUsuario) } finally { setGuardando(false) }
  }

  return (
    <ContenedorTabla titulo="Nodos y zonas" className="mb-6">
      <AlertBox>{error || registrados.error}</AlertBox>
      <Tabla>
        <thead><tr><th>Nodo</th><th>Zona</th><th>Punto seguro</th><th>Ruta de evacuación</th><th></th></tr></thead>
        <tbody>
          {lista.map(n => editando === n.nodo_id ? (
            <tr key={n.nodo_id}>
              <td className="font-semibold">{n.nodo_id}</td>
              <td colSpan={4}>
                <form onSubmit={guardar} className="grid grid-cols-1 gap-2 py-1 sm:grid-cols-2">
                  <input className={claseEntrada} required maxLength={80} placeholder="Zona (ej. Valle Hermoso)" value={datos.zona} onChange={campo('zona')} />
                  <input className={claseEntrada} maxLength={80} placeholder="Nombre del nodo (opcional)" value={datos.nombre} onChange={campo('nombre')} />
                  <input className={claseEntrada} maxLength={160} placeholder="Punto seguro (ej. la cancha de la escuela)" value={datos.punto_seguro} onChange={campo('punto_seguro')} />
                  <input className={claseEntrada} maxLength={160} placeholder="Ruta (ej. la vía principal)" value={datos.ruta} onChange={campo('ruta')} />
                  <div className="flex gap-2 sm:col-span-2">
                    <Boton type="submit" tamano="sm" cargando={guardando}>Guardar</Boton>
                    <Boton variante="secundario" tamano="sm" onClick={() => setEditando(null)}>Cancelar</Boton>
                  </div>
                </form>
              </td>
            </tr>
          ) : (
            <tr key={n.nodo_id}>
              <td className="font-semibold">{n.nodo_id}{n.nombre && <div className="text-[0.72rem] font-normal text-gray-400">{n.nombre}</div>}</td>
              <td>{n.zona || <Insignia color="amarilla">Sin zona</Insignia>}</td>
              <td>{n.punto_seguro || '—'}</td>
              <td>{n.ruta || '—'}</td>
              <td><BotonMini onClick={() => editar(n)}>Editar</BotonMini></td>
            </tr>
          ))}
        </tbody>
      </Tabla>
      {!registrados.datos && !registrados.error && <EsqueletoTabla columnas={5} filas={2} />}
      {registrados.datos && !lista.length && <Vacio>Todavía no llegan lecturas de ningún nodo. Cada nodo aparece aquí con su primera lectura.</Vacio>}
    </ContenedorTabla>
  )
}

export default function AlertasEmergenciaPage() {
  const config = useSondeo(api.configuracion, 60000)
  const lista = useSondeo(api.suscriptores, 10000)
  const alertas = useSondeo(() => api.alertas(10), 5000)
  const registrados = useSondeo(api.nodosRegistrados, 15000)
  const [form, setForm] = useState(VACIO)
  const [prueba, setPrueba] = useState({ nodo_id: '', nivel: 2, tipo: 'deslizamiento', motivo: '' })
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)

  const zonas = config.datos?.zonas || []
  const numero = config.datos?.numero_whatsapp
  const listaNodos = registrados.datos?.nodos || []
  const suscriptores = lista.datos?.suscriptores || []
  const activos = suscriptores.filter(s => s.activo).length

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
        <AlertBox type="advertencia">Supabase no está configurado: sin lecturas no corre el motor de riesgo. Crea <code>backend/.env.supabase</code>.</AlertBox>
      )}
      <AlertBox>{error || lista.error}</AlertBox>
      {lista.datos && !activos && (
        <AlertBox type="advertencia">
          No hay ningún número registrado: las alertas se verán en el panel, pero no saldrán por WhatsApp. Importa un CSV o registra un número.
        </AlertBox>
      )}
      {lista.datos && activos > 0 && (
        <AlertBox type="info">
          Cada alerta sale por WhatsApp a los números de la zona del nodo. Si esa zona no tiene números, se envía a todos ({activos} activos).
        </AlertBox>
      )}

      <NodosYZonas registrados={registrados} alGuardar={() => { registrados.recargar(); config.recargar() }} />

      <Tarjeta titulo="Inscripción por WhatsApp" className="mb-6">
        <p className="mb-4 text-[0.85rem] text-gray-500">
          El vecino escanea el QR de su zona y envía el mensaje. Atalaya lo registra y le confirma. Para salir, escribe BAJA.
        </p>
        {!config.datos && <Cargador mensaje="Preparando los QR de cada zona..." compacto />}
        {config.datos && !numero && (
          <AlertBox type="info">
            Los QR usan el número de WhatsApp de la plataforma. Vincúlalo en{' '}
            <Link to="/whatsapp" className="font-semibold underline">Conexión WhatsApp</Link>{' '}
            y aparecerán aquí solos.
          </AlertBox>
        )}
        {numero && (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
            {zonas.map(z => <QrZona key={z} numero={numero} zona={z} />)}
            {!zonas.length && <Vacio>No hay zonas todavía: asígnalas en «Nodos y zonas».</Vacio>}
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
          <p className="mb-3 text-[0.8rem] text-gray-500">Registra un cambio de nivel con fuente «prueba». Se avisa igual que uno detectado por el motor de riesgo.</p>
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

      <ImportarCsv zonas={zonas} alImportar={lista.recargar} />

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
