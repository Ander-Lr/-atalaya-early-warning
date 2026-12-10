# Atalaya Frontend

Interfaz web de Atalaya en React, Vite y Tailwind CSS. Consume solo la API v1 del backend (`/api/v1/`).

## En Docker

`./levantar.sh` (o `./levantar.sh --prueba`) construye esta carpeta y la sirve con Nginx en `http://localhost:5173`. Nginx reenvía `/api` al backend dentro de la red de Docker, según la variable `API_DESTINO` (ver `docker/nginx.conf.template`).

## Desarrollo

Requiere Node.js 20 o superior y el backend levantado en `http://localhost:8000`.

```bash
cd frontend
npm install
npm run dev
```

La app queda en `http://localhost:3000`. Vite reenvía `/api` al backend, así que no hace falta configurar CORS.

| Variable | Valor por defecto | Uso |
|----------|-------------------|-----|
| `VITE_PUERTO` | `3000` | Puerto del servidor de desarrollo |
| `VITE_API_DESTINO` | `http://localhost:8000` | Dirección del backend |

Para el acceso con Google, la URI de redireccionamiento autorizada en Google Cloud y `GOOGLE_RETORNO_V1` deben apuntar a `http://localhost:3000/auth/google/callback`.

## Comandos

| Comando | Qué hace |
|---------|----------|
| `npm run dev` | Servidor de desarrollo con recarga automática |
| `npm run lint` | Revisa el código con ESLint |
| `npm run build` | Genera la versión de producción en `dist/` |

## Estructura

```
src/
├── api/          cliente HTTP de la v1 y un archivo por módulo
├── context/      sesión, tokens JWT y doble factor
├── components/   ui (kit de Tailwind y estados de carga), auth, layout y monitoreo (gráficas SVG)
├── pages/        auth (pantallas sin sesión) y una página por módulo
└── modulos.js    menú lateral y accesos de Inicio
```

## Estilos

Todos los estilos usan Tailwind CSS v4 con el plugin oficial de Vite. Los colores de la marca salen del logo (verde `#41bc3f` y grafito `#252525`) y se definen una sola vez en el bloque `@theme` de `src/index.css`, junto con las animaciones de carga. Se usan como `bg-marca`, `text-tinta`, `animate-radar`, etc.

Las piezas que se repiten viven en `src/components/ui/`: botones, tarjetas, insignias, campos, tablas, modales, estadísticas, pestañas y barras de progreso. Una pantalla nueva se arma con esas piezas y utilidades de Tailwind, sin hojas de estilo propias.

## Logo y estados de carga

El logo original está en `logo/` (raíz del repositorio). En `public/marca/` hay tres recortes con fondo transparente:

| Archivo | Dónde se usa |
|---------|--------------|
| `logo-completo.png` (con eslogan) | Pantallas sin sesión (login, registro) y la pantalla de arranque |
| `logo-sin-eslogan.png` | Reservado para espacios medianos (correos, documentos) |
| `isotipo.png` (solo el ícono) | Menú lateral, cargadores y el asistente |

`public/favicon.png` y `public/apple-touch-icon.png` salen del isotipo.

Los estados de carga viven en `src/components/ui/Carga.jsx`:

- `PantallaCarga`: logo completo, flotando, con una barra que avanza. Se ve mientras se valida la sesión.
- `Cargador`: el isotipo con ondas de radar. Se usa para las gráficas, los QR de WhatsApp y los QR de cada zona.
- `Esqueleto`, `EsqueletoTabla` y `EsqueletoTarjeta`: reservan el lugar de los datos con un brillo.
- `Giro`: el botón muestra un giro con `<Boton cargando>`.
- `Aparecer`: hace entrar el contenido con suavidad. Cada página entra así al cambiar de ruta.

Quien activa "reducir movimiento" en su sistema ve los mismos estados sin animación.
