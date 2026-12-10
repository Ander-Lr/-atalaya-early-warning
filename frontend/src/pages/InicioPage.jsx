import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { modulosVisibles } from '../modulos'
import * as api from '../api/emergencias'
import Insignia from '../components/ui/Insignia'
import Estadistica, { Estadisticas } from '../components/ui/Estadistica'
import { Aparecer, EsqueletoTarjeta } from '../components/ui/Carga'

// Resumen de la red: cada dato se pide aparte para que uno lento no frene a los demas.
function useResumen() {
  const [resumen, setResumen] = useState({ cargando: true })
  useEffect(() => {
    let vigente = true
    const guardar = datos => vigente && setResumen(r => ({ ...r, ...datos }))
    Promise.allSettled([api.nodos(), api.alertas(50)]).then(([nodos, alertas]) => {
      if (nodos.status === 'rejected') {
        guardar({ cargando: false, sinMonitoreo: true })
        return
      }
      const lista = nodos.value.nodos || []
      const enLinea = lista.filter(n => n.en_linea)
      const resumenAlertas = alertas.status === 'fulfilled' ? alertas.value.alertas || [] : []
      guardar({
        cargando: false,
        nodos: `${enLinea.length}/${lista.length}`,
        todosEnLinea: enLinea.length === lista.length,
        peligro: enLinea.filter(n => n.nivel === 2).length,
        precaucion: enLinea.filter(n => n.nivel === 1).length,
        entregadas: resumenAlertas.reduce((suma, a) => suma + a.entregados, 0),
      })
    })
    return () => { vigente = false }
  }, [])
  return resumen
}

const saludoDelMomento = () => {
  const hora = new Date().getHours()
  return hora < 12 ? 'Buenos días' : hora < 19 ? 'Buenas tardes' : 'Buenas noches'
}

export default function InicioPage() {
  const { usuario } = useAuth()
  const navigate = useNavigate()
  const accesos = modulosVisibles(usuario).filter(m => m.titulo)
  const resumen = useResumen()
  const metricas = [
    { clave: 'nodos', label: 'Nodos en línea', color: resumen.todosEnLinea ? 'verde' : 'rojo' },
    { clave: 'peligro', label: 'Zonas en peligro', color: 'rojo' },
    { clave: 'precaucion', label: 'Zonas en precaución', color: 'normal' },
    { clave: 'entregadas', label: 'Alertas entregadas', color: 'azul' },
  ]

  return (
    <div className="flex-1 overflow-y-auto bg-slate-50 px-4 py-6 sm:px-10 sm:py-9">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="flex size-14 shrink-0 items-center justify-center rounded-full bg-marca-oscuro text-[1.4rem] font-bold text-white">
            {usuario.nombre?.[0]?.toUpperCase() || 'U'}
          </div>
          <div>
            <p className="text-[0.85rem] text-gray-400">{saludoDelMomento()},</p>
            <h1 className="text-2xl font-bold">{usuario.nombre}</h1>
          </div>
        </div>
        <Insignia color={usuario.mfa_activo ? 'verde' : 'roja'} grande>
          {usuario.mfa_activo ? 'Cuenta protegida con doble factor' : 'Doble factor desactivado'}
        </Insignia>
      </div>

      <p className="mt-1 text-[0.9rem] text-gray-500">
        Atalaya vigila los taludes y quebradas con sensores IoT y avisa por WhatsApp a la zona en riesgo.
      </p>

      {resumen.cargando && (
        <div className="mt-6 grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-4">
          {metricas.map(m => <EsqueletoTarjeta key={m.clave} />)}
        </div>
      )}
      {!resumen.cargando && !resumen.sinMonitoreo && (
        <Aparecer>
          <Estadisticas className="mt-6 mb-0">
            {metricas.map(m => (
              <Estadistica key={m.clave} valor={resumen[m.clave]} etiqueta={m.label} color={m.color} onClick={() => navigate('/monitoreo')} />
            ))}
          </Estadisticas>
        </Aparecer>
      )}
      {resumen.sinMonitoreo && (
        <Aparecer className="mt-6 rounded-xl border border-amber-300 bg-amber-50 px-5 py-4 text-[0.88rem] text-amber-800">
          El monitoreo todavía no está conectado a Supabase. Cuando lo esté, aquí verás el estado de los nodos y de las alertas.
        </Aparecer>
      )}

      <p className="mt-7 mb-5 text-[0.95rem] text-gray-500">¿Qué quieres hacer hoy?</p>

      <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-5">
        {accesos.map((m, i) => (
          <button
            key={m.id}
            style={{ '--c': m.color, animationDelay: `${i * 50}ms` }}
            className="animate-aparecer rounded-2xl border border-(--c)/20 bg-(--c)/8 px-5 py-6 text-left transition duration-200 hover:-translate-y-1 hover:shadow-[0_8px_24px_color-mix(in_srgb,var(--c)_15%,transparent)]"
            onClick={() => navigate(m.ruta)}
          >
            <h3 className="mb-1.5 text-base font-bold text-(--c)">{m.titulo}</h3>
            <p className="text-[0.82rem] leading-normal text-gray-500">{m.desc}</p>
          </button>
        ))}
      </div>
    </div>
  )
}
