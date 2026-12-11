import { useMemo, useState } from 'react'
import AlertBox from '../components/auth/AlertBox'
import { Aparecer, Cargador, Esqueleto, EsqueletoTabla, EsqueletoTarjeta } from '../components/ui/Carga'
import Estadistica, { Estadisticas } from '../components/ui/Estadistica'
import Insignia, { Punto } from '../components/ui/Insignia'
import Pagina, { Vacio } from '../components/ui/Pagina'
import Pestanas from '../components/ui/Pestanas'
import Progreso from '../components/ui/Progreso'
import { ContenedorTabla, Tabla } from '../components/ui/Tabla'
import GraficaLinea from '../components/monitoreo/GraficaLinea'
import useSondeo from '../hooks/useSondeo'
import * as api from '../api/emergencias'
import { FUENTES, NIVELES, PLANTILLAS, RANGOS, TIPOS_EVENTO, hace } from '../api/emergencias'

// Colores de serie validados (contraste y daltonismo): indigo y ambar.
const SERIE_1 = '#4f46e5'
const SERIE_2 = '#d97706'

function TarjetaNodo({ nodo, activo, onElegir }) {
  const nivel = NIVELES[nodo.nivel] || NIVELES[0]
  return (
    <button
      onClick={onElegir}
      className={`rounded-xl border bg-white p-5 text-left transition-shadow hover:shadow-md ${activo ? 'border-indigo-400 ring-2 ring-indigo-100' : 'border-gray-200'}`}
    >
      <div className="mb-2 flex items-start justify-between gap-3">
        <div>
          <div className="text-[0.95rem] font-bold text-tinta">{nodo.nombre || nodo.nodo_id}</div>
          <div className="text-[0.78rem] text-gray-500">{nodo.zona} · {nodo.nodo_id}</div>
        </div>
        <Insignia color={nodo.en_linea ? nivel.color : 'gris'} grande>
          {nodo.en_linea ? nivel.label : 'Sin señal'}
        </Insignia>
      </div>
      <div className="flex items-center gap-2 text-[0.78rem] text-gray-500">
        <Punto encendido={nodo.en_linea} parpadea />
        {nodo.en_linea ? 'En línea' : 'Sin lecturas'} · última lectura {hace(nodo.ultima_lectura)}
      </div>
      {(nodo.punto_seguro || (nodo.lat !== null && nodo.lon !== null)) && (
        <div className="mt-2 text-[0.75rem] text-gray-500">
          {nodo.punto_seguro && <>Punto seguro: <strong className="text-gray-700">{nodo.punto_seguro}</strong></>}
          {nodo.lat !== null && nodo.lon !== null && (
            <a className="ml-2 font-semibold text-marca-enlace underline" target="_blank" rel="noreferrer"
              href={`https://www.openstreetmap.org/?mlat=${nodo.lat}&mlon=${nodo.lon}#map=17/${nodo.lat}/${nodo.lon}`}
              onClick={e => e.stopPropagation()}>Ver en mapa</a>
          )}
        </div>
      )}
    </button>
  )
}

// Banner del prototipo EcoHack: el estado mas grave de todos los nodos, con la ultima trama.
const ESTADO_TERRENO = {
  0: { titulo: 'ESTABLE — Sin riesgo detectado', texto: 'Inclinación del talud y saturación del suelo dentro de parámetros normales.', caja: 'border-emerald-500/40 bg-emerald-500/10', tinta: 'text-emerald-700', punto: 'bg-emerald-500 shadow-emerald-500/50' },
  1: { titulo: 'PRECAUCIÓN — Vigilancia activa', texto: 'Algún nodo supera los umbrales de precaución. Las autoridades ya fueron avisadas.', caja: 'border-amber-500/50 bg-amber-500/10', tinta: 'text-amber-700', punto: 'bg-amber-500 shadow-amber-500/60' },
  2: { titulo: '¡PELIGRO! — Evacuación preventiva', texto: 'Se superó un umbral crítico. Atalaya está avisando por WhatsApp a la zona afectada.', caja: 'border-red-500 bg-red-500/15 animate-pulse', tinta: 'text-red-700', punto: 'bg-red-500 shadow-red-500/80' },
}

const valor = (numero, unidad, decimales = 1) =>
  numero === null || numero === undefined ? '—' : `${Number(numero).toFixed(decimales)}${unidad}`

function EstadoTerreno({ lista, ultima, cargando }) {
  if (cargando) {
    return (
      <div className="mb-6 flex items-center justify-between rounded-xl border border-gray-200 bg-white p-5" aria-busy="true">
        <div className="flex w-2/3 flex-col gap-2.5">
          <Esqueleto className="h-3 w-40" />
          <Esqueleto className="h-6 w-3/4" />
          <Esqueleto className="h-3 w-2/3" />
        </div>
        <Esqueleto className="size-10 rounded-full" />
      </div>
    )
  }
  const activos = lista.filter(n => n.en_linea)
  const nivel = activos.reduce((max, n) => Math.max(max, n.nivel), 0)
  const estado = ESTADO_TERRENO[nivel]
  const mudo = lista.length > 0 && !activos.length
  return (
    <Aparecer className={`mb-6 rounded-xl border p-5 transition-colors duration-300 ${mudo ? 'border-gray-300 bg-gray-50' : estado.caja}`}>
      <div className="flex items-center justify-between gap-4">
        <div>
          <p className="text-[0.7rem] uppercase tracking-wider text-gray-500">Estado actual del terreno</p>
          <h2 className={`mt-1 text-xl font-bold sm:text-2xl ${mudo ? 'text-gray-600' : estado.tinta}`}>
            {mudo ? 'SIN SEÑAL — Ningún nodo transmite' : estado.titulo}
          </h2>
          <p className="mt-1 text-[0.85rem] text-gray-600">
            {mudo ? 'Revisa la energía y la conexión de los nodos en campo.' : estado.texto}
          </p>
        </div>
        <span className={`size-10 shrink-0 rounded-full shadow-lg ${mudo ? 'bg-gray-400' : estado.punto}`} aria-hidden="true" />
      </div>
      {ultima && (
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
          {[
            ['Inclinación X', valor(ultima.rot_x, '°')],
            ['Inclinación Y', valor(ultima.rot_y, '°')],
            ['Humedad del suelo', valor(ultima.suelo, '', 0)],
            ['Sensor de lluvia', valor(ultima.gota, '', 0)],
            ['Temp. / humedad aire', `${valor(ultima.temperatura, '°C')} / ${valor(ultima.humedad_aire, '%', 0)}`],
          ].map(([etiqueta, dato]) => (
            <div key={etiqueta} className="rounded-lg bg-white/70 px-3 py-2">
              <p className="text-[0.7rem] text-gray-500">{etiqueta}</p>
              <p className="text-base font-bold tabular-nums text-tinta">{dato}</p>
            </div>
          ))}
        </div>
      )}
    </Aparecer>
  )
}

function CambioNivel({ evento }) {
  const nuevo = NIVELES[evento.nivel]
  if (evento.tipo === 'nodo_offline') return <Insignia color="gris">Sin señal</Insignia>
  return (
    <span className="flex items-center gap-1.5">
      {evento.nivel_anterior !== null && <><Insignia color={NIVELES[evento.nivel_anterior].color}>{NIVELES[evento.nivel_anterior].label}</Insignia>→</>}
      <Insignia color={nuevo.color}>{nuevo.label}</Insignia>
    </span>
  )
}

export default function MonitoreoPage() {
  const [rango, setRango] = useState('15m')
  const [eleccion, setElegido] = useState(null)
  const config = useSondeo(api.configuracion, 60000)
  const nodos = useSondeo(api.nodos, 3000)
  const eventos = useSondeo(() => api.eventos(30), 5000)
  const alertas = useSondeo(() => api.alertas(20), 5000)

  const lista = useMemo(() => nodos.datos?.nodos || [], [nodos.datos])
  // Sin eleccion del usuario se muestra el primer nodo.
  const elegido = eleccion || lista[0]?.nodo_id || null

  const serie = useSondeo(
    () => (elegido ? api.lecturas(elegido, rango) : Promise.resolve(null)),
    rango === '15m' ? 3000 : 15000,
    [elegido, rango],
  )
  const puntos = serie.datos?.puntos || []
  const resumen = alertas.datos?.alertas || []
  const enLinea = lista.filter(n => n.en_linea).length
  const total = clave => resumen.reduce((suma, a) => suma + a[clave], 0)
  const tieneDelta = puntos.some(p => p.delta_incl !== null)
  const nodoActual = lista.find(n => n.nodo_id === elegido)

  const noConfigurado = config.datos && !config.datos.supabase
  const error = noConfigurado ? '' : (nodos.error || eventos.error || alertas.error || serie.error)

  return (
    <Pagina titulo="Monitoreo IoT" subtitulo="Sistema de alerta temprana · deslizamientos e inundaciones · datos en vivo desde Supabase">
      {noConfigurado && (
        <AlertBox type="advertencia">
          Supabase no está configurado. Copia <code>backend/.env.supabase.example</code> como <code>backend/.env.supabase</code>, completa la URL y la clave secreta y vuelve a levantar el sistema.
        </AlertBox>
      )}
      <AlertBox>{error && `No se pudieron actualizar los datos: ${error}`}</AlertBox>

      {!noConfigurado && (
        <EstadoTerreno lista={lista} ultima={puntos[puntos.length - 1]} cargando={!nodos.datos && !nodos.error} />
      )}

      <Estadisticas>
        <Estadistica valor={`${enLinea}/${lista.length}`} etiqueta="Nodos en línea" color={enLinea === lista.length ? 'verde' : 'rojo'} />
        <Estadistica valor={lista.filter(n => n.en_linea && n.nivel === 2).length} etiqueta="Nodos en peligro" color="rojo" />
        <Estadistica valor={lista.filter(n => n.en_linea && n.nivel === 1).length} etiqueta="Nodos en precaución" color="normal" />
        <Estadistica valor={total('entregados')} etiqueta="Alertas entregadas" color="azul" />
        <Estadistica valor={total('fallidos')} etiqueta="Alertas fallidas" color="rojo" />
      </Estadisticas>

      <div className="mb-7 grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-4">
        {lista.map(n => (
          <TarjetaNodo key={n.nodo_id} nodo={n} activo={n.nodo_id === elegido} onElegir={() => setElegido(n.nodo_id)} />
        ))}
        {!nodos.datos && !nodos.error && !noConfigurado && [0, 1, 2].map(i => <EsqueletoTarjeta key={i} />)}
        {!lista.length && nodos.datos && <Vacio>Todavía no llegan lecturas de ningún nodo. Cada nodo aparece solo con su primera lectura; luego asigna su zona en Alertas de emergencia &gt; Nodos y zonas.</Vacio>}
      </div>

      {nodoActual && (
        <>
          <div className="mb-1 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-bold text-tinta">Lecturas de {nodoActual.nombre || nodoActual.nodo_id}</h2>
            <span className="text-[0.75rem] text-gray-400">
              {serie.datos && serie.datos.cubeta_segundos > 3 ? `Promedio cada ${serie.datos.cubeta_segundos} s` : 'Lecturas cada 3 s'}
            </span>
          </div>
          <Pestanas opciones={RANGOS} valor={rango} onCambiar={setRango} />
          {!serie.datos && !serie.error && <Cargador mensaje="Cargando lecturas del nodo..." className="mb-7 rounded-xl bg-white" />}
          {serie.datos && (
          <Aparecer className="mb-7 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <GraficaLinea
              titulo={tieneDelta ? 'Inclinación respecto al reposo' : 'Inclinación del terreno'}
              unidad="°" puntos={puntos}
              series={tieneDelta
                ? [{ clave: 'delta_incl', label: 'Cambio', color: SERIE_1 }]
                : [{ clave: 'rot_x', label: 'Eje X', color: SERIE_1 }, { clave: 'rot_y', label: 'Eje Y', color: SERIE_2 }]}
              nota={tieneDelta ? 'Grados de cambio desde la posición de reposo calibrada.' : 'Ángulo absoluto del ADXL345. En reposo el nodo marca unos −23°.'}
            />
            <GraficaLinea titulo="Humedad del suelo a 20 cm" unidad="" puntos={puntos}
              series={[{ clave: 'suelo', label: 'Índice', color: SERIE_1 }]} umbral={80}
              nota="Índice 0–100 sin calibrar. La línea roja marca la saturación (80)." />
            <GraficaLinea titulo="Sensor de gotas" unidad="" puntos={puntos}
              series={[{ clave: 'gota', label: 'Índice', color: SERIE_1 }]} umbral={60}
              nota="Qué tan mojada está la placa; no mide milímetros de lluvia." />
            <GraficaLinea titulo="Temperatura del aire" unidad="°C" puntos={puntos}
              series={[{ clave: 'temperatura', label: 'Temperatura', color: SERIE_1 }]} nota="DHT22." />
            <GraficaLinea titulo="Humedad del aire" unidad="%" puntos={puntos}
              series={[{ clave: 'humedad_aire', label: 'Humedad', color: SERIE_1 }]} nota="DHT22." />
          </Aparecer>
          )}
        </>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ContenedorTabla titulo="Eventos de riesgo">
          <Tabla>
            <thead><tr><th>Hora</th><th>Nodo</th><th>Nivel</th><th>Motivo</th><th>Fuente</th></tr></thead>
            <tbody>
              {(eventos.datos?.eventos || []).map(e => (
                <tr key={e.id}>
                  <td className="whitespace-nowrap">{hace(e.creado)}</td>
                  <td>{e.nodo_id}<div className="text-[0.72rem] text-gray-400">{e.zona || ''} · {TIPOS_EVENTO[e.tipo]}</div></td>
                  <td><CambioNivel evento={e} /></td>
                  <td>{e.motivo || '—'}{e.probabilidad !== null && <div className="text-[0.72rem] text-gray-400">probabilidad {Math.round(e.probabilidad * 100)}%</div>}</td>
                  <td><Insignia color={(FUENTES[e.fuente] || FUENTES.reglas).color}>{(FUENTES[e.fuente] || { label: e.fuente }).label}</Insignia></td>
                </tr>
              ))}
            </tbody>
          </Tabla>
          {!eventos.datos && !eventos.error && !noConfigurado && <EsqueletoTabla columnas={5} />}
          {eventos.datos && !eventos.datos.eventos?.length && <Vacio>Sin eventos todavía.</Vacio>}
        </ContenedorTabla>

        <ContenedorTabla titulo="Alertas enviadas por WhatsApp">
          <Tabla>
            <thead><tr><th>Evento</th><th>Plantilla</th><th>Entrega</th><th>Fallidos</th></tr></thead>
            <tbody>
              {resumen.map(a => {
                const llegaron = a.entregados + a.enviados
                return (
                  <tr key={a.evento_id}>
                    <td>#{a.evento_id}<div className="text-[0.72rem] text-gray-400">{a.zona} · {hace(a.ultima)}</div></td>
                    <td>{PLANTILLAS[a.plantilla] || a.plantilla}</td>
                    <td className="min-w-[160px]">
                      <Progreso porcentaje={a.total ? (llegaron / a.total) * 100 : 0} />
                      <div className="mt-1 text-[0.72rem] text-gray-500">
                        {a.entregados} entregados · {a.enviados} enviados · {a.en_cola} en cola · de {a.total}
                      </div>
                    </td>
                    <td>{a.fallidos ? <Insignia color="roja">{a.fallidos}</Insignia> : '0'}</td>
                  </tr>
                )
              })}
            </tbody>
          </Tabla>
          {!alertas.datos && !alertas.error && !noConfigurado && <EsqueletoTabla columnas={4} />}
          {alertas.datos && !resumen.length && <Vacio>Aún no se ha enviado ninguna alerta.</Vacio>}
        </ContenedorTabla>
      </div>
    </Pagina>
  )
}
