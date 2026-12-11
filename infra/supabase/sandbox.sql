-- Atalaya · Supabase de PRUEBA (un proyecto propio, no el del nodo real)
-- Crea solo lecturas_sensores, igual a la que escribe el programa de IA del nodo
-- (MQTT → modelo_riesgo_rf → Supabase). Atalaya no necesita nada más en Supabase:
-- nodos, eventos, suscriptores y alertas viven en su propia base.
--
-- Luego llénala con: python3 infra/supabase/simulador.py
-- Se puede ejecutar varias veces: no borra datos.

create table if not exists public.lecturas_sensores (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  nodo_id text not null,
  rot_x double precision, rot_y double precision, rot_z double precision,
  accel_x double precision, accel_y double precision, accel_z double precision,
  suelo_20cm integer,
  gota_lluvia integer,
  temperatura double precision,
  humedad_aire double precision,
  alerta_deslizamiento smallint,
  alerta_inundacion smallint,
  nivel_riesgo_ia smallint,
  confianza_ia double precision,
  diagnostico_ia text
);

-- Columnas de la IA, por si la tabla se creó antes sin ellas.
alter table public.lecturas_sensores add column if not exists nivel_riesgo_ia smallint;
alter table public.lecturas_sensores add column if not exists confianza_ia double precision;
alter table public.lecturas_sensores add column if not exists diagnostico_ia text;

-- Atalaya pide las lecturas por nodo y fecha, y las nuevas por id.
create index if not exists lecturas_nodo_fecha on public.lecturas_sensores (nodo_id, created_at desc);
