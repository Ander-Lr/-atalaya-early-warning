import { LOGO_COMPLETO } from '../ui/Carga'

// Envoltorio visual de todas las pantallas sin sesion: aqui va el logo completo,
// con su eslogan, porque es la primera impresion de Atalaya.
export default function AuthCard({ title, subtitle, children, ancho = 'w-[380px]' }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-lienzo p-4">
      <div className={`max-w-full animate-aparecer rounded-2xl bg-white px-9 py-10 shadow-[0_4px_24px_rgba(0,0,0,0.08)] ${ancho}`}>
        <div className="mb-7 text-center">
          <h1 className="sr-only">Atalaya</h1>
          <img src={LOGO_COMPLETO} alt="Atalaya: cuando la tierra avisa, tu WhatsApp también" className="mx-auto w-44 select-none" draggable="false" />
          {title && <p className="mt-3.5 text-base font-bold text-gray-700">{title}</p>}
          {subtitle && <p className="mt-1.5 text-[0.82rem] leading-normal text-gray-400">{subtitle}</p>}
        </div>
        {children}
      </div>
      {/* La licencia gratuita del logo pide mencionar a DesignEvo en el sitio. */}
      <p className="text-[0.7rem] text-gray-400">
        Logotipo hecho con <a href="https://www.designevo.com/es/" target="_blank" rel="noopener noreferrer" className="underline hover:text-gray-600">DesignEvo</a>
      </p>
    </div>
  )
}
