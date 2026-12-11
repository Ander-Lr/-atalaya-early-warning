# Cambios de contrato de la API v1

## 2026-12-11 · Emergencias: Supabase solo aporta lecturas

**Nuevo**

- `GET /api/v1/emergencias/nodos` (staff): nodos registrados con su zona, punto seguro, ruta y nivel actual. No necesita Supabase.
- `PUT /api/v1/emergencias/nodos/{nodo_id}` (staff): asigna `zona` (obligatoria), `nombre`, `punto_seguro`, `ruta`, `lat` y `lon`. Responde 200 con el nodo, 404 si no está registrado y 422 si los datos no son válidos.

**Cambia**

- `GET /api/v1/monitoreo/eventos`, `GET /api/v1/monitoreo/alertas` y `GET /api/v1/emergencias/suscriptores` responden 200 aunque Supabase no esté configurado: esos datos ahora viven en el PostgreSQL de Atalaya. Antes respondían 503.
- `GET /api/v1/monitoreo/configuracion` lista como zonas las de los nodos registrados, con o sin Supabase.
- Los webhooks de mensajes del gateway atienden ALTA y BAJA aunque Supabase no esté configurado.
- Los eventos con `fuente: "modelo"` vienen del diagnóstico de la IA del nodo. Su `motivo` dice el diagnóstico y la confianza, por ejemplo `IA: PELIGRO CRÍTICO DE DESLIZAMIENTO (91% de confianza)`.

**Sin cambios**

- `GET /api/v1/monitoreo/nodos` y `GET /api/v1/monitoreo/nodos/{nodo_id}/lecturas` siguen respondiendo 503 sin Supabase, porque leen `lecturas_sensores`.
