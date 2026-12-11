"""Configuracion de Atalaya: sistema comunitario de alerta temprana.

Todo valor sensible llega por variables de entorno (backend/.env y los
.env.<integracion> que lee levantar.sh). Nada secreto vive en el repositorio.
"""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent.parent

API_VERSION = "1.0.0"
NOMBRE_PRODUCTO = "Atalaya"


def _opcion(variable: str, permitidas: tuple[str, ...], por_defecto: str) -> str:
    valor = os.environ.get(variable) or por_defecto
    if valor not in permitidas:
        raise ImproperlyConfigured(f"{variable} debe ser uno de {permitidas}.")
    return valor


# ── Seguridad ─────────────────────────────────────────────────────
SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "Configura SECRET_KEY fuera del repositorio antes de iniciar Django."
    )

DEBUG = os.environ.get("DEBUG", "False") == "True"

_hosts = os.environ.get("ALLOWED_HOSTS", "")
ALLOWED_HOSTS = (
    [h.strip() for h in _hosts.split(",") if h.strip()]
    if _hosts
    else ["localhost", "127.0.0.1", "backend"]
)
if not DEBUG and "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("ALLOWED_HOSTS no puede contener * cuando DEBUG está desactivado.")

CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()
]
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True

# ── Aplicaciones ──────────────────────────────────────────────────
INSTALLED_APPS = [
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    # Cola de correos, perfil de seguridad (MFA) y plantillas de correo.
    "email_auth",
    "atalaya.infrastructure.persistence.identidad",
    "atalaya.infrastructure.persistence.emergencias",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "global_templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

UNFOLD = {
    "SITE_TITLE": "Atalaya",
    "SITE_HEADER": "Atalaya — Alerta temprana",
    "SITE_SYMBOL": "landslide",
}

# ── Base de datos ─────────────────────────────────────────────────
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            ssl_require=os.environ.get("DB_SSL_REQUIRE", "False" if DEBUG else "True") == "True",
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("SQLITE_PATH", BASE_DIR / "db.sqlite3"),
        }
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ── Idioma, zona horaria y archivos estáticos ─────────────────────
LANGUAGE_CODE = "es-es"
TIME_ZONE = "America/Guayaquil"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_STORAGE = "whitenoise.storage.CompressedStaticFilesStorage"

FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")

# ── Selección de adaptadores ──────────────────────────────────────
CANAL_MENSAJERIA = _opcion("CANAL_MENSAJERIA", ("whatsapp", "fake"), "whatsapp")
GENERADOR_TEXTO = _opcion("GENERADOR_TEXTO", ("ollama", "fake"), "ollama")
DESTINO_CORREO = _opcion("DESTINO_CORREO", ("gmail", "mailpit"), "gmail")
PROVEEDOR_GOOGLE = _opcion("PROVEEDOR_GOOGLE", ("google", "fake"), "google")

# ── Gateway de WhatsApp (Node.js + Baileys) ───────────────────────
WHATSAPP_API_URL = os.environ.get("WHATSAPP_API_URL", "http://localhost:3000")
# Secreto compartido solo entre Django y el gateway dentro de la red privada.
WHATSAPP_WEBHOOK_TOKEN = os.environ.get("WHATSAPP_WEBHOOK_TOKEN", "")

# ── IA local (Ollama): asistente y redacción de comunicados ──────
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b")
OLLAMA_TIMEOUT_SECONDS = int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "60"))

# ── Emergencias: Supabase es el contrato con los nodos IoT ───────
# Sin URL y clave, el módulo responde "no configurado" y sus trabajadores esperan.
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
EMERGENCIAS_ESPERA_MINUTOS = int(os.environ.get("EMERGENCIAS_ESPERA_MINUTOS") or 15)
EMERGENCIAS_ANTIGUEDAD_MINUTOS = int(os.environ.get("EMERGENCIAS_ANTIGUEDAD_MINUTOS") or 30)
NODO_SIN_SENAL_SEGUNDOS = int(os.environ.get("NODO_SIN_SENAL_SEGUNDOS") or 60)
# Número de la plataforma para el QR de suscripción (wa.me), solo dígitos.
EMERGENCIAS_NUMERO_WHATSAPP = "".join(
    c for c in os.environ.get("EMERGENCIAS_NUMERO_WHATSAPP", "") if c.isdigit()
)

# ── Correo: verificación, MFA, recuperación y notificaciones ─────
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 465
EMAIL_USE_SSL = True
EMAIL_USE_TLS = False
EMAIL_HOST_USER = os.environ.get("EMAIL_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_APP_PASSWORD", "").replace(" ", "")
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER

if DESTINO_CORREO == "mailpit":
    EMAIL_HOST = os.environ.get("MAILPIT_HOST", "mailpit")
    EMAIL_PORT = 1025
    EMAIL_USE_SSL = False
    # Sin contraseña, Django no intenta autenticarse contra Mailpit.
    EMAIL_HOST_USER = "atalaya@prueba.local"
    EMAIL_HOST_PASSWORD = ""
    DEFAULT_FROM_EMAIL = EMAIL_HOST_USER

if (
    DESTINO_CORREO == "gmail"
    and os.environ.get("DESTINO_CORREO")
    and not (EMAIL_HOST_USER and EMAIL_HOST_PASSWORD)
):
    raise ImproperlyConfigured("DESTINO_CORREO=gmail exige EMAIL_USER y EMAIL_APP_PASSWORD.")

EMAIL_CODE_TTL_MINUTES = int(os.environ.get("EMAIL_CODE_TTL_MINUTES", "5"))
EMAIL_MAX_VERIFICATION_ATTEMPTS = int(os.environ.get("EMAIL_MAX_VERIFICATION_ATTEMPTS", "5"))
EMAIL_QUEUE_MAX_ATTEMPTS = int(os.environ.get("EMAIL_MAX_QUEUE_ATTEMPTS", "3"))
EMAIL_QUEUE_INTERVAL_MS = int(os.environ.get("EMAIL_QUEUE_INTERVAL_MS", "5000"))
EMAIL_MAX_ATTACHMENT_SIZE_MB = int(os.environ.get("EMAIL_MAX_ATTACHMENT_SIZE_MB", "20"))

# ── Doble factor (TOTP) y Google OAuth ────────────────────────────
MFA_ISSUER = os.environ.get("MFA_ISSUER", "Atalaya")
MFA_WINDOW = int(os.environ.get("MFA_WINDOW", "1"))

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_RETORNO_V1 = (
    os.environ.get("GOOGLE_RETORNO_V1") or "http://localhost:8000/api/v1/auth/google/callback"
)

# ── JWT ───────────────────────────────────────────────────────────
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    raise ImproperlyConfigured("Configura JWT_SECRET_KEY independiente de SECRET_KEY.")

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": JWT_SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ── Caché y límites de peticiones ─────────────────────────────────
# Sin Redis se usa la caché en memoria del proceso.
REDIS_URL = os.environ.get("REDIS_URL")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }

# NUM_PROXIES en 0 ignora X-Forwarded-For, que el cliente podría falsificar
# para evadir el límite.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "NUM_PROXIES": 0,
    "DEFAULT_THROTTLE_RATES": {
        "anonimo_v1": os.environ.get("API_LIMITE_ANONIMO") or "60/min",
        "usuario_v1": os.environ.get("API_LIMITE_USUARIO") or "600/min",
        "sensible_v1": os.environ.get("API_LIMITE_SENSIBLE") or "10/min",
        "asistente_v1": os.environ.get("API_LIMITE_ASISTENTE") or "20/min",
    },
}

# ── Logs ──────────────────────────────────────────────────────────
# A la consola, sin correos, teléfonos, contenido de mensajes ni tokens.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
