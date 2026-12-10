import { useCallback, useEffect, useRef, useState } from 'react'

// Pide datos cada `intervalo` ms mientras la pestaña esté visible. Un error no
// borra lo último que llegó: el dashboard sigue mostrando la lectura anterior.
export default function useSondeo(pedir, intervalo, dependencias = []) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const pedirRef = useRef(pedir)
  // Siempre la ultima funcion, sin reiniciar el sondeo en cada render.
  useEffect(() => { pedirRef.current = pedir })

  const cargar = useCallback(async () => {
    try {
      setDatos(await pedirRef.current())
      setError('')
    } catch (err) {
      setError(err.mensajeUsuario || err.message)
    }
  }, [])

  useEffect(() => {
    let vigente = true
    let reloj
    const ciclo = async () => {
      if (!document.hidden) await cargar()
      if (vigente) reloj = setTimeout(ciclo, intervalo)
    }
    ciclo()
    return () => { vigente = false; clearTimeout(reloj) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [intervalo, cargar, ...dependencias])

  return { datos, error, recargar: cargar }
}
