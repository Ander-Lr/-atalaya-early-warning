import { useMemo, useState } from 'react'

// Grafica de lineas en SVG, sin librerias: mismo estilo que las barras de Reportes.
// series: [{ clave, label, color }]. Un valor null corta la linea (sensor sin dato).
const ANCHO = 600
const ALTO = 190
const M = { izq: 40, der: 10, arr: 10, aba: 24 }

const hora = t => new Date(t).toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit' })
const fmt = v => (v === null || v === undefined ? '—' : Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(1))

export default function GraficaLinea({ titulo, unidad = '', puntos = [], series, umbral, nota }) {
  const [foco, setFoco] = useState(null)

  const escala = useMemo(() => {
    const valores = puntos.flatMap(p => series.map(s => p[s.clave])).filter(v => v !== null && v !== undefined)
    if (umbral !== undefined) valores.push(umbral)
    if (!valores.length || puntos.length < 2) return null
    let min = Math.min(...valores)
    let max = Math.max(...valores)
    if (min === max) { min -= 1; max += 1 }
    const margen = (max - min) * 0.1
    min -= margen; max += margen
    const t0 = new Date(puntos[0].t).getTime()
    const t1 = new Date(puntos[puntos.length - 1].t).getTime() || t0 + 1
    return {
      min, max,
      x: t => M.izq + ((new Date(t).getTime() - t0) / Math.max(t1 - t0, 1)) * (ANCHO - M.izq - M.der),
      y: v => M.arr + (1 - (v - min) / (max - min)) * (ALTO - M.arr - M.aba),
    }
  }, [puntos, series, umbral])

  const caminos = useMemo(() => {
    if (!escala) return []
    return series.map(s => {
      let d = ''
      let abierto = false
      for (const p of puntos) {
        const v = p[s.clave]
        if (v === null || v === undefined) { abierto = false; continue }
        d += `${abierto ? 'L' : 'M'}${escala.x(p.t).toFixed(1)},${escala.y(v).toFixed(1)}`
        abierto = true
      }
      return { ...s, d }
    })
  }, [escala, puntos, series])

  const mover = e => {
    if (!escala) return
    const caja = e.currentTarget.getBoundingClientRect()
    const x = ((e.clientX - caja.left) / caja.width) * ANCHO
    let cercano = null
    let distancia = Infinity
    for (const p of puntos) {
      const dx = Math.abs(escala.x(p.t) - x)
      if (dx < distancia) { distancia = dx; cercano = p }
    }
    setFoco(cercano)
  }

  const ultimo = puntos[puntos.length - 1]
  const marcas = escala ? [0, 1, 2, 3].map(i => escala.min + ((escala.max - escala.min) * i) / 3) : []

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-5">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-[0.92rem] font-bold text-tinta">{titulo}</h3>
        <div className="flex flex-wrap gap-3 text-[0.75rem] text-gray-500">
          {series.map(s => (
            <span key={s.clave} className="flex items-center gap-1.5">
              <i className="size-2.5 rounded-sm" style={{ background: s.color }} />
              {s.label}: <strong className="text-tinta">{fmt((foco || ultimo)?.[s.clave])}{unidad}</strong>
            </span>
          ))}
        </div>
      </div>
      {!escala ? (
        <div className="flex h-[150px] items-center justify-center text-[0.85rem] text-gray-300">Sin lecturas en este periodo</div>
      ) : (
        <svg viewBox={`0 0 ${ANCHO} ${ALTO}`} className="w-full" role="img" aria-label={titulo}
          onMouseMove={mover} onMouseLeave={() => setFoco(null)}>
          {marcas.map(v => (
            <g key={v}>
              <line x1={M.izq} x2={ANCHO - M.der} y1={escala.y(v)} y2={escala.y(v)} stroke="#f3f4f6" />
              <text x={M.izq - 6} y={escala.y(v) + 3} textAnchor="end" fontSize="10" fill="#9ca3af">{fmt(v)}</text>
            </g>
          ))}
          {umbral !== undefined && (
            <line x1={M.izq} x2={ANCHO - M.der} y1={escala.y(umbral)} y2={escala.y(umbral)} stroke="#ef4444" strokeDasharray="4 4" strokeWidth="1" />
          )}
          {caminos.map(c => <path key={c.clave} d={c.d} fill="none" stroke={c.color} strokeWidth="2" strokeLinejoin="round" />)}
          {[puntos[0], puntos[Math.floor(puntos.length / 2)], ultimo].map((p, i) => (
            <text key={i} x={escala.x(p.t)} y={ALTO - 6} textAnchor={['start', 'middle', 'end'][i]} fontSize="10" fill="#9ca3af">{hora(p.t)}</text>
          ))}
          {foco && <line x1={escala.x(foco.t)} x2={escala.x(foco.t)} y1={M.arr} y2={ALTO - M.aba} stroke="#d1d5db" />}
        </svg>
      )}
      {nota && <p className="mt-1.5 text-[0.72rem] text-gray-400">{nota}{foco ? ` · ${hora(foco.t)}` : ''}</p>}
    </div>
  )
}
