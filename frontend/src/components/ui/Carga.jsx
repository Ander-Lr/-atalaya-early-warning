// Estados de carga de Atalaya. El logo completo (con eslogan) solo aparece en la
// pantalla de arranque; en el resto se usa el isotipo, que se lee bien en pequeno.
import { cx } from './clases'

export const LOGO_COMPLETO = '/marca/logo-completo.png'
export const LOGO_SIN_ESLOGAN = '/marca/logo-sin-eslogan.png'
export const ISOTIPO = '/marca/isotipo.png'

// Barra indeterminada: un tramo verde que recorre la pista.
export function BarraProgreso({ className = '' }) {
  return (
    <div className={cx('relative h-1 w-full overflow-hidden rounded-full bg-marca/15', className)} role="progressbar" aria-label="Cargando">
      <div className="absolute inset-y-0 left-0 w-2/5 rounded-full bg-marca animate-barrido" />
    </div>
  )
}

// Pantalla de arranque mientras se valida la sesion: logo completo y barra.
export function PantallaCarga({ mensaje = 'Preparando el monitoreo...' }) {
  return (
    <div className="flex h-screen flex-col items-center justify-center gap-6 bg-lienzo px-6" aria-busy="true">
      <img src={LOGO_COMPLETO} alt="Atalaya: cuando la tierra avisa, tu WhatsApp también" className="w-56 max-w-[70vw] animate-flotar select-none" draggable="false" />
      <BarraProgreso className="w-56 max-w-[70vw]" />
      <p className="text-[0.82rem] text-gray-500">{mensaje}</p>
    </div>
  )
}

// Cargador de seccion: el isotipo con ondas de radar, como una atalaya vigilando.
export function Cargador({ mensaje = 'Cargando...', className = '', compacto = false }) {
  const tam = compacto ? 'size-14' : 'size-20'
  return (
    <div className={cx('flex flex-col items-center justify-center gap-3 py-10 text-gray-500', className)} role="status" aria-live="polite">
      <div className={cx('relative flex items-center justify-center', tam)}>
        <span className="absolute inset-0 rounded-full border-2 border-marca/50 animate-radar" />
        <span className="absolute inset-0 rounded-full border-2 border-marca/40 animate-radar [animation-delay:0.7s]" />
        <img src={ISOTIPO} alt="" className="relative w-3/4 select-none" draggable="false" />
      </div>
      {mensaje && <p className="text-[0.82rem]">{mensaje}</p>}
    </div>
  )
}

// Circulo girando para botones y acciones cortas.
export function Giro({ className = '' }) {
  return (
    <span
      className={cx('inline-block size-[1em] shrink-0 rounded-full border-2 border-current border-r-transparent animate-girar', className)}
      aria-hidden="true"
    />
  )
}

// Bloque gris con brillo para reservar el lugar de un dato.
export function Esqueleto({ className = '' }) {
  return <div className={cx('esqueleto h-4', className)} aria-hidden="true" />
}

// Filas de esqueleto para una tabla que aun no llega.
export function EsqueletoTabla({ filas = 4, columnas = 4 }) {
  return (
    <div className="flex flex-col gap-3 p-5" aria-busy="true" aria-label="Cargando tabla">
      {Array.from({ length: filas }, (_, f) => (
        <div key={f} className="grid gap-4" style={{ gridTemplateColumns: `repeat(${columnas}, minmax(0, 1fr))` }}>
          {Array.from({ length: columnas }, (_, c) => <Esqueleto key={c} className={c === 0 ? 'w-4/5' : 'w-3/5'} />)}
        </div>
      ))}
    </div>
  )
}

// Tarjeta de esqueleto con la forma de una tarjeta de nodo o de estadistica.
export function EsqueletoTarjeta({ className = '' }) {
  return (
    <div className={cx('flex flex-col gap-3 rounded-xl border border-gray-200 bg-white p-5', className)} aria-hidden="true">
      <Esqueleto className="h-3 w-1/3" />
      <Esqueleto className="h-7 w-1/2" />
      <Esqueleto className="h-3 w-2/3" />
    </div>
  )
}

// Envoltorio que hace aparecer suave el contenido cuando ya llego.
export function Aparecer({ children, className = '' }) {
  return <div className={cx('animate-aparecer', className)}>{children}</div>
}
