<p align="center"><img src="frontend/public/marca/logo-completo.png" alt="Atalaya: cuando la tierra avisa, tu WhatsApp también" width="220"></p>

# Atalaya

Sistema comunitario de alerta temprana ante deslizamientos e inundaciones. Los nodos IoT miden la inclinación del talud, la humedad del suelo y la lluvia; un modelo de IA diagnostica cada lectura y la guarda en Supabase; Atalaya confirma los cambios de nivel, muestra el estado en vivo y avisa por WhatsApp a los vecinos suscritos a la zona en riesgo. Un asistente con IA local (Ollama) informa la situación de cada zona y redacta comunicados preventivos.

Nació del prototipo presentado en EcoHack ESPE 2026 (nodo ESP32 + puente MQTT + panel web), que se integró aquí como servicios: `iot/puente-mqtt` y el módulo `emergencias` del backend.

Este repositorio contiene el backend, construido con arquitectura Onion y diseño guiado por el dominio (DDD), el frontend web en React con Tailwind CSS, que consume solo la API v1, y el puente IoT.

Desarrollado como proyecto de la asignatura **Arquitectura del Software**

**Universidad de las Fuerzas Armadas ESPE**
Sede Santo Domingo de los Tsáchilas
**Docente:** Ing. Kevin Jair Chuquitanco Velasco
**NRC:** 29888
**Estudiantes:** Anderson Lara, Carlos Calapucha

---

## Contenido

1. [Prerrequisitos](#1-prerrequisitos)
2. [Inicio rápido](#2-inicio-rápido)
3. [Usar la aplicación web y probar la API con Postman](#3-usar-la-aplicación-web-y-probar-la-api-con-postman)
4. [Integraciones reales opcionales](#4-integraciones-reales-opcionales)
5. [Sistema completo con WhatsApp](#5-sistema-completo-con-whatsapp)
   - [Despliegue en un VPS con Ubuntu](#despliegue-en-un-vps-con-ubuntu)
6. [Pruebas automatizadas](#6-pruebas-automatizadas)
7. [Solución de problemas](#7-solución-de-problemas)
8. [Estructura del proyecto](#8-estructura-del-proyecto)

---

## 1. Prerrequisitos

Todo el proyecto corre en contenedores, así que no hace falta instalar Python, Node.js ni PostgreSQL en el equipo.

| Herramienta | Versión mínima | Uso | Obligatoria |
|-------------|----------------|-----|-------------|
| Git | 2.30 | Clonar el repositorio | Sí |
| Docker Engine o Docker Desktop | 24 | Ejecutar los contenedores | Sí |
| Docker Compose | v2.24 (comando `docker compose`) | Orquestar los servicios | Sí |
| Bash 4 (Linux/macOS) o PowerShell 5.1 (Windows) | — | Ejecutar `levantar.sh` o `levantar.cmd` | Sí |
| Postman Desktop | 10 | Probar la API manualmente | Recomendada |
| GNU make | 4 | Ejecutar las pruebas automatizadas | Opcional |
| Postman CLI | 1.x | Ejecutar `make e2e` | Opcional |

Recursos del equipo: al menos 3 GB de RAM libres para Docker y 4 GB de disco. Si se activa el asistente de IA, se necesitan unos 400 MB más para el modelo.

Puertos que deben estar libres en el equipo:

| Puerto | Servicio |
|--------|----------|
| 8000 | API (`http://localhost:8000/api/v1/`) |
| 8025 | Mailpit, bandeja de correos de prueba |
| 5173 | Aplicación web (frontend) |
| 1883 | Broker MQTT de los nodos IoT (solo con `backend/.env.iot`) |

Si alguno está ocupado, se puede cambiar con las variables `API_PORT`, `MAILPIT_PORT` y `FRONTEND_PORT` (ver la sección 7).

### Según el sistema operativo

- **Linux:** instala Docker Engine y el plugin de Compose desde la documentación oficial de Docker. Agrega tu usuario al grupo `docker` (`sudo usermod -aG docker $USER`) y vuelve a iniciar sesión.
- **macOS:** instala Docker Desktop. Bash ya viene incluido.
- **Windows:** instala Docker Desktop con el backend WSL 2 y déjalo abierto. Desde PowerShell o CMD usa `.\levantar.cmd` con las mismas opciones que `levantar.sh` (no hace falta cambiar la política de ejecución). También puedes usar `levantar.sh` desde WSL o Git Bash; `.gitattributes` fija los saltos de línea de cada script al clonar.

Comprueba que todo esté instalado:

```bash
git --version
docker --version
docker compose version
```

---

## 2. Inicio rápido

Este modo levanta la API con adaptadores simulados: WhatsApp, Google y el asistente de IA se simulan, y los correos se capturan en Mailpit. No necesita ninguna cuenta ni clave. Sin Supabase, el monitoreo indica que falta configurarlo (sección 4).

**Paso 1. Clonar el repositorio**

```bash
git clone https://github.com/Ander-Lr/masssend-platform.git atalaya
cd atalaya
```

**Paso 2. Dar permiso de ejecución al script (solo Linux, macOS y WSL)**

```bash
chmod +x levantar.sh
```

**Paso 3. Levantar el proyecto en modo prueba**

```bash
./levantar.sh --prueba          # Linux, macOS, WSL
.\levantar.cmd --prueba         # Windows (PowerShell o CMD)
```

Sin `--prueba` el script levanta el sistema en producción (sección 5).

La primera vez tarda varios minutos porque descarga las imágenes y construye el backend y el frontend. Al terminar, el script muestra las direcciones de la aplicación web, de la API y de Mailpit, junto con la cuenta staff de prueba.

**Paso 4. Comprobar que la API responde**

Abre en el navegador `http://localhost:8000/api/v1/salud` o ejecuta:

```bash
curl http://localhost:8000/api/v1/salud
```

La respuesta debe indicar que la base de datos y la caché están operativas. Después abre la aplicación web en `http://localhost:5173`.

**Paso 5. Apagar**

```bash
./levantar.sh --prueba --apagar
```

La base de datos de prueba vive en memoria, así que al apagar se borran todos los datos.

### Opciones del script

En Windows se usan las mismas opciones con `.\levantar.cmd`.

| Comando | Qué hace |
|---------|----------|
| `./levantar.sh --prueba` | Construye lo que cambió y levanta el modo prueba |
| `./levantar.sh --prueba --limpio` | Borra la base de prueba y empieza de cero |
| `./levantar.sh --prueba --ia` | Agrega el asistente de IA con Ollama |
| `./levantar.sh --prueba --sin iot` | Ignora una integración aunque esté configurada |
| `./levantar.sh --prueba --actualizar` | Trae lo último de `origin/main` antes de levantar |
| `./levantar.sh --prueba --estado` | Muestra los contenedores y las integraciones detectadas |
| `./levantar.sh --prueba --apagar` | Detiene todo y borra los datos de prueba |
| `./levantar.sh --ayuda` | Muestra la ayuda completa |

### Sin el script

El mismo entorno se levanta directamente con Compose:

```bash
docker compose -p atalaya-ci --env-file backend/tests/ci.env --profile ci up --build -d --wait
docker compose -p atalaya-ci --env-file backend/tests/ci.env --profile ci down -v
```

---

## 3. Usar la aplicación web y probar la API con Postman

### Aplicación web

Abre `http://localhost:5173`. Crea una cuenta, verifica el correo con el código que llega a Mailpit (`http://localhost:8025`) y activa el doble factor con Google Authenticator: es obligatorio para todas las cuentas. En modo prueba también puedes entrar con la cuenta staff `staff@prueba.local` y la clave `clave-larga-123`.

| Módulo | Quién lo ve | Qué hace |
|--------|-------------|----------|
| Inicio | Todos | Estado de los nodos y las zonas, alertas entregadas y accesos |
| Monitoreo IoT | Todos | Estado del terreno, gráficas de inclinación, suelo, lluvia y clima, y eventos de riesgo |
| Asistente IA | Todos | Situación de las zonas, guía de uso y comunicados preventivos con Ollama |
| Seguridad | Todos | Doble factor y cambio de contraseña |
| Alertas de emergencia | Staff | Suscriptores por zona, QR de inscripción, eventos de prueba y reintentos |
| Conexión WhatsApp | Staff | Vinculación del número que envía las alertas |
| Notificaciones, Cola de correos | Staff | Envío de correos y control de la cola |

Para trabajar en el frontend sin Docker, consulta `frontend/README.md`.

### Postman

1. Abre Postman e importa el entorno `postman/environments/local.postman_environment.json`.
2. Importa las dos colecciones de `postman/collections/`.
3. Selecciona el entorno **Atalaya local** en la esquina superior derecha.
4. Ejecuta las colecciones en orden.

| Colección | Módulo |
|-----------|--------|
| 01 | Identidad: registro, verificación, inicio de sesión y doble factor |
| 02 | Asistente de IA, correos, monitoreo, alertas de emergencia, WhatsApp y webhooks |

Notas:

- Los archivos de muestra que usan las colecciones están en `postman/archivos/`. Si Postman no los encuentra, configura esa carpeta como directorio de trabajo en *Settings > General > Working directory*.
- Los códigos de verificación llegan a Mailpit (`http://localhost:8025`) y las colecciones los leen solas.
- La colección 02 se ejecuta una vez por arranque, porque activa el doble factor de la cuenta staff. Para repetirla, usa `./levantar.sh --prueba --limpio`.
- Sin `backend/.env.supabase`, el estado en vivo de los nodos y sus lecturas esperan 503 en `application/problem+json`; eventos, alertas, nodos registrados y suscriptores responden 200 siempre, porque viven en la base de Atalaya.
- Cuenta staff de prueba: `staff@prueba.local` con clave `clave-larga-123`. Solo existe en este entorno.
- Para el doble factor se usa Google Authenticator o cualquier aplicación TOTP.

---

## 4. Integraciones reales opcionales

Cada integración tiene una plantilla `backend/.env.<nombre>.example`. Para activarla, se copia como `backend/.env.<nombre>`, se completan sus valores y se vuelve a ejecutar el script, que la detecta y la carga sola. Los mismos archivos sirven en producción (`./levantar.sh`) y en modo prueba (`./levantar.sh --prueba`). Esos archivos nunca se suben al repositorio.

```bash
cp backend/.env.gmail.example backend/.env.gmail
# editar backend/.env.gmail con tus valores
./levantar.sh --prueba
```

El script indica al final qué variables hay que cambiar en el entorno de Postman. Después de cambiarlas, guarda el entorno con Ctrl+S.

| Integración | Plantilla | Qué se necesita | Variable de Postman |
|-------------|-----------|-----------------|---------------------|
| Correos reales | `.env.gmail.example` | Cuenta de Gmail y una contraseña de aplicación | `modoCorreo=gmail`, `correoReal` |
| Acceso con Google | `.env.google.example` | Cliente OAuth de Google Cloud | `modoGoogle=google` |
| Monitoreo y alertas | `.env.supabase.example` | URL y clave secreta del proyecto de Supabase (pídela a Carlos en privado) | Ninguna |
| Nodos IoT por MQTT | `.env.iot.example` | Nada: levanta el broker y el puente hacia Supabase | Ninguna |
| Asistente de IA | `.env.ia.example` | Nada, el modelo se descarga solo | Ninguna |

### Correos con Gmail

1. Activa la verificación en dos pasos en tu cuenta de Google.
2. Genera una contraseña de aplicación en `https://myaccount.google.com/apppasswords`.
3. Completa `EMAIL_USER` y `EMAIL_APP_PASSWORD` (16 letras, sin espacios) en `backend/.env.gmail`.
4. En Postman cambia `modoCorreo` a `gmail` y escribe tu correo en `correoReal`. Los códigos se copian desde tu bandeja.

### Acceso con Google

1. En Google Cloud crea un ID de cliente OAuth de tipo *Aplicación web*.
2. Agrega la URI de redireccionamiento `http://localhost:8000/api/v1/auth/google/callback`.
3. Pega el ID y el secreto en `backend/.env.google`.
4. Desde la aplicación web, el botón **Continuar con Google** hace todo solo: Google vuelve a la API, la API reenvía el navegador a la web y la web te lleva a activar o escribir el doble factor.
5. En Postman cambia `modoGoogle` a `google`. La petición **Iniciar Google** devuelve una URL que se abre en el navegador antes de 10 minutos. Al volver, el navegador entra a la aplicación web y completa ahí el acceso. La petición **Completar Google** se omite en este modo.

### Monitoreo y alertas con Supabase

Atalaya solo **lee** la tabla `lecturas_sensores`, que escribe el programa de IA del nodo (MQTT → modelo `modelo_riesgo_rf` → Supabase, con `nivel_riesgo_ia`, `confianza_ia` y `diagnostico_ia`). No hay que ejecutar ningún SQL en ese proyecto: nodos, eventos, suscriptores y alertas viven en el PostgreSQL de Atalaya.

1. Copia `backend/.env.supabase.example` como `backend/.env.supabase` y completa `SUPABASE_URL` y `SUPABASE_SERVICE_KEY` (clave secreta, nunca la publicable).
2. Levanta con `./levantar.sh`. Cada nodo aparece solo con su primera lectura.
3. En **Alertas de emergencia → Nodos y zonas** asigna a cada nodo su zona, el punto seguro y la ruta de evacuación: es lo que dicen las alertas.
4. Opcional: `EMERGENCIAS_NUMERO_WHATSAPP`. Si falta, los QR de inscripción usan el número vinculado en Conexión WhatsApp.

**Motor de riesgo** (`emergencias-worker`). Cada lectura se evalúa con las reglas de umbral (inclinación > 25° o `alerta_deslizamiento`, suelo > 80 % con lluvia > 60 % o `alerta_inundacion` → peligro; inclinación > 12° o suelo > 65 % → precaución) y con el diagnóstico de la IA cuando su confianza es de al menos 60 %; gana el nivel más alto. Para subir hacen falta 2 lecturas seguidas y para bajar, 5. Solo los cambios confirmados se registran como evento y se avisan por WhatsApp.

Sin el nodo real, se puede probar con un Supabase propio: ejecuta `infra/supabase/sandbox.sql` (crea solo `lecturas_sensores`) y luego el simulador, que inserta cada 3 s lecturas con el mismo formato del programa de IA:

```bash
python3 infra/supabase/simulador.py --escenario deslizamiento   # o inundacion, normal
```

### Nodos IoT por MQTT

```bash
cp backend/.env.iot.example backend/.env.iot
./levantar.sh
```

Levanta `mosquitto` (puerto 1883) y `puente-mqtt`, que recibe lo que publica cada nodo en `ecohack/<nodo>/sensores`, valida los números y lo guarda en `lecturas_sensores` de Supabase, sin diagnóstico de IA. Necesita `backend/.env.supabase`. Si ya corre el programa de IA del nodo, no levantes el puente: los dos escribirían cada lectura dos veces. El broker acepta conexiones anónimas: úsalo solo en una red local de demostración.

### Asistente de IA con Ollama

```bash
cp backend/.env.ia.example backend/.env.ia
./levantar.sh --prueba
```

También se puede activar solo por una vez con `./levantar.sh --prueba --ia`. La primera vez se descarga el modelo `qwen2.5:0.5b`. Por su tamaño reducido, el modelo puede dar respuestas imprecisas, así que solo redacta: la situación de las zonas se responde con los datos del monitoreo, nunca inventada.

---

## 5. Sistema completo con WhatsApp

El perfil `real` levanta todos los servicios con integraciones reales, incluido el gateway de WhatsApp.

| Servicio | Función | Acceso |
|----------|---------|--------|
| `frontend` | Aplicación web React servida con Nginx | `http://localhost:5173` |
| `backend` | API Django | `http://localhost:8000` |
| `email-worker` | Procesa la cola de correos | Interno |
| `emergencias-worker` | Convierte eventos de riesgo en alertas por WhatsApp | Interno |
| `monitor-nodos` | Avisa cuando un nodo se queda sin señal | Interno |
| `whatsapp` | Gateway Node.js con Baileys: envía alertas y recibe ALTA y BAJA | Interno |
| `ollama` | Asistente de IA local | Interno |
| `mosquitto`, `puente-mqtt` | Broker MQTT y puente hacia Supabase (con `.env.iot`) | Puerto 1883 |
| `postgres` | Base de datos de cuentas y correos | Interno |
| `redis` | Caché y límites de peticiones | Interno |

Es el modo por defecto del script y no necesita configuración previa:

```bash
./levantar.sh          # Linux, macOS, WSL
.\levantar.cmd         # Windows (PowerShell o CMD)
```

Qué hace por ti:

- La primera vez genera los secretos internos (base de datos, firma de tokens, webhooks y administrador) en `backend/.env.secretos`. Ese archivo no se sube al repositorio y **no debe borrarse** mientras existan los datos, porque la base quedó creada con esa clave.
- Usa los archivos de integración que existan (`backend/.env.gmail`, `.env.google`, `.env.supabase`, `.env.iot`, `.env.ia`), igual que el modo prueba.
- Espera a que la API responda, crea el administrador `admin@atalaya.local` y descarga el modelo de IA la primera vez.
- Al final informa el estado de cada parte:

| Parte | Con su archivo | Sin su archivo |
|-------|----------------|----------------|
| Correos | Salen por Gmail | Se quedan en Mailpit (`http://localhost:8025`) |
| Google | Activo | "No configurado": esa función responde con error y nunca se simula |
| Asistente de IA | Modelo de `.env.ia` | Ollama con `qwen2.5:0.5b` |
| Monitoreo y alertas | Supabase en vivo | "No configurado": el panel lo indica |
| Nodos IoT | Broker y puente activos | No se levantan |
| WhatsApp | — | Pide vincularlo con `./levantar.sh --qr` |

La clave del administrador está en `ADMIN_PASSWORD` dentro de `backend/.env.secretos`. `backend/.env` es opcional y solo sirve para ajustes extra, como `ALLOWED_HOSTS` o `FRONTEND_URL`.

| Comando | Qué hace |
|---------|----------|
| `./levantar.sh` | Levanta o actualiza producción e informa el estado |
| `./levantar.sh --estado` | Informa el estado sin levantar nada |
| `./levantar.sh --qr` | Muestra el código QR para vincular WhatsApp (*Dispositivos vinculados*) |
| `./levantar.sh --sin iot` | Deja una integración sin usar aunque exista su archivo |
| `./levantar.sh --apagar` | Detiene todo y conserva los datos |
| `./levantar.sh --borrar-datos` | Borra base y modelos (pide escribir `BORRAR`) |

El modo prueba y producción usan los mismos puertos. Al levantar producción, el script apaga el modo prueba si estaba arriba; al revés, te pide apagar producción primero.

### Despliegue en un VPS con Ubuntu

Probado en Ubuntu 22.04 y 24.04. El VPS necesita al menos 2 vCPU, 4 GB de RAM y 20 GB de disco. Necesitas un dominio que apunte a la IP del VPS (registro A), porque el inicio de sesión del panel usa cookies seguras que solo funcionan con HTTPS.

**1. Docker y el repositorio**

```bash
sudo apt update && sudo apt install -y git make ca-certificates curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER      # cierra la sesión SSH y vuelve a entrar
git clone <url-del-repositorio> atalaya && cd atalaya
```

**2. Los archivos que no están en el repositorio.** Cópialos desde tu equipo con `scp`; nunca los subas a Git:

```bash
# desde tu equipo, en la carpeta del proyecto
scp backend/.env.supabase usuario@IP_DEL_VPS:~/atalaya/backend/
scp backend/.env.gmail    usuario@IP_DEL_VPS:~/atalaya/backend/   # si usas Gmail
```

En el VPS, crea `backend/.env` solo con estas líneas. No copies `backend/.env.example` completo: sus valores vacíos taparían los secretos que genera el script.

```bash
IP_PUBLICACION=127.0.0.1
ALLOWED_HOSTS=atalaya.midominio.com,localhost,127.0.0.1,backend
FRONTEND_URL=https://atalaya.midominio.com
CSRF_TRUSTED_ORIGINS=https://atalaya.midominio.com
```

Con `IP_PUBLICACION=127.0.0.1` la API (8000) y la web (5173) solo se abren dentro del VPS. Es necesario porque **Docker publica sus puertos aunque `ufw` los bloquee**. Si usas Google, cambia también su URI de retorno en la consola de Google y en `backend/.env.google`.

**3. Levantar y vincular WhatsApp**

```bash
./levantar.sh          # genera backend/.env.secretos, migra y crea el administrador
./levantar.sh --qr     # escanea el QR desde WhatsApp > Dispositivos vinculados
```

**4. HTTPS con Caddy**, que pide y renueva el certificado solo:

```bash
sudo apt install -y caddy
sudo tee /etc/caddy/Caddyfile > /dev/null <<'CADDY'
atalaya.midominio.com {
    reverse_proxy /admin/* 127.0.0.1:8000
    reverse_proxy /static/* 127.0.0.1:8000
    reverse_proxy 127.0.0.1:5173
}
CADDY
sudo systemctl reload caddy
```

**5. Firewall.** Abre solo SSH y la web. Si los nodos ESP32 envían por MQTT a este VPS (`backend/.env.iot`), abre también el 1883. El broker acepta conexiones anónimas, así que limítalo a la IP de la red de los nodos.

```bash
sudo ufw allow OpenSSH && sudo ufw allow 80,443/tcp && sudo ufw enable
```

**Mantenimiento**

- Los contenedores se reinician solos tras un reinicio del VPS (`restart: unless-stopped`).
- Actualizar: `git pull && ./levantar.sh`. Las migraciones se aplican al arrancar.
- Respalda fuera del VPS `backend/.env.secretos` (sin él no se abre la base), `backend/.env.*` y `backend/whatsapp_api/auth_info_baileys/` (la sesión de WhatsApp; sin ella hay que volver a escanear el QR).
- Respaldo de la base: `docker compose -p atalaya exec -T postgres pg_dump -U atalaya_user atalaya_db > respaldo.sql`.

---

## 6. Pruebas automatizadas

Se ejecutan en contenedores desde la carpeta `backend/` y solo requieren Docker y `make`.

```bash
cd backend
make check
```

| Comando | Qué comprueba |
|---------|---------------|
| `make check` | Estilo, tipos, contratos de arquitectura, pruebas unitarias y migraciones |
| `make test` | Solo las pruebas unitarias de dominio y aplicación |
| `make arch` | Que ningún anillo dependa de uno exterior |
| `make test-int` | Integración con un PostgreSQL temporal |
| `make test-gateway` | Sintaxis del gateway de WhatsApp, sin arrancarlo |
| `cd iot/puente-mqtt && npm test` | Conversión de los mensajes MQTT a lecturas |
| `make e2e` | Las colecciones de Postman con adaptadores simulados, requiere Postman CLI |

---

## 7. Solución de problemas

| Problema | Solución |
|----------|----------|
| `permission denied` al ejecutar `./levantar.sh` | Ejecuta `chmod +x levantar.sh` o usa `bash levantar.sh` |
| `no se puede cargar ... levantar.ps1` en Windows | Usa `.\levantar.cmd`, que omite la política de ejecución |
| Una función aparece como "no configurado" | Crea el archivo que indica el informe y vuelve a ejecutar `./levantar.sh` |
| `Hay datos de produccion pero falta backend/.env.secretos` | Recupera ese archivo; si los datos no importan, `./levantar.sh --borrar-datos` |
| `bad interpreter` o `\r: command not found` en Windows | El archivo se clonó con saltos de línea de Windows. Ejecuta `git config --global core.autocrlf input`, borra la carpeta y vuelve a clonar |
| `permission denied` al conectar con Docker en Linux | Agrega tu usuario al grupo `docker` y vuelve a iniciar sesión |
| `port is already allocated` | Apaga el otro modo o cambia el puerto: `API_PORT=8080 ./levantar.sh` (Windows: `$env:API_PORT="8080"`), y actualiza `baseUrl` en Postman |
| El backend no arranca | El script muestra las últimas líneas del registro. Para verlo completo: `docker compose -p atalaya-ci logs backend-ci` |
| Datos de pruebas anteriores interfieren | `./levantar.sh --prueba --limpio` |
| La colección 02 falla en la segunda ejecución | Es esperado, porque el doble factor de la cuenta staff ya se activó. Usa `./levantar.sh --prueba --limpio` |
| Una integración aparece como simulada | `./levantar.sh --prueba --estado` indica qué valores faltan en su archivo |
| El asistente responde con texto simulado | Crea `backend/.env.ia` o ejecuta `./levantar.sh --prueba --ia` |

---

## 8. Estructura del proyecto

```
backend/
├── atalaya/
│   ├── domain/           entidades, objetos de valor, reglas de riesgo y puertos de repositorio
│   ├── application/      casos de uso y puertos
│   ├── infrastructure/   repositorios ORM, adaptadores (Supabase, WhatsApp, Ollama) y composición
│   └── interfaces/       API REST, webhooks y workers
├── email_auth/           cola y plantillas de correo
├── config/               configuración de Django
├── tests/                pruebas unitarias, de integración y dobles de prueba
└── whatsapp_api/         gateway de WhatsApp
frontend/
├── public/marca/         recortes del logo (ver frontend/README.md)
├── src/api/              cliente HTTP de la v1 y un archivo por módulo
├── src/components/ui/    kit de componentes y estados de carga con Tailwind CSS
├── src/pages/            una página por módulo y las pantallas de acceso
└── docker/               configuración de Nginx (proxy de /api al backend)
iot/
├── puente-mqtt/          MQTT de los nodos → lecturas_sensores (sin IA)
└── mosquitto/            configuración del broker
infra/supabase/           tabla de prueba (sandbox.sql) y simulador del nodo con IA
logo/                     logo original
postman/                  colecciones 01 y 02, entorno local y archivos de muestra
compose.yaml              orquestación con los perfiles real, ci, iot e ia
levantar.sh               arranque en un solo paso (producción o --prueba)
levantar.cmd, .ps1        equivalente para Windows
```

Los módulos son `identidad`, `ia` y `emergencias`, más `shared` para lo común. Cada uno existe dentro de cada anillo, y el núcleo (`domain` y `application`) solo usa la biblioteca estándar de Python.

## Licencia

MIT. Consulta [LICENSE](./LICENSE).

Logotipo hecho con [DesignEvo](https://www.designevo.com/es/).
