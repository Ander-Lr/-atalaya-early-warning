-- Atalaya · Supabase de PRUEBA (proyecto personal de Anderson)
-- Copia las tablas de Carlos (bridge.js + archivo 05) para probar sin la maqueta.
-- NO ejecutar en el proyecto real de Carlos: allí ya existen estas tablas.
--
-- Orden en un proyecto nuevo de Supabase (SQL Editor):
--   1. este archivo
--   2. infra/supabase/emergencias.sql
-- Se puede ejecutar varias veces: no borra datos.

-- ─── Lecturas (las escribe bridge.js; aquí las escribe simulador.py) ────────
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
  alerta_inundacion smallint
);
alter table public.lecturas_sensores enable row level security;
drop policy if exists "lecturas_lectura" on public.lecturas_sensores;
create policy "lecturas_lectura" on public.lecturas_sensores for select to anon using (true);

-- ─── Eventos y nodos (SQL del archivo 05) ───────────────────────────────────
create table if not exists public.eventos_riesgo (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  nodo_id text not null,
  zona text,
  nivel smallint not null check (nivel between 0 and 2),
  nivel_anterior smallint check (nivel_anterior between 0 and 2),
  tipo text not null check (tipo in ('deslizamiento', 'inundacion', 'nodo_offline')),
  motivo text,
  fuente text not null default 'reglas' check (fuente in ('reglas', 'modelo', 'prueba')),
  probabilidad real
);
alter table public.eventos_riesgo enable row level security;
drop policy if exists "eventos_lectura" on public.eventos_riesgo;
create policy "eventos_lectura" on public.eventos_riesgo for select to anon using (true);

create table if not exists public.nodos (
  nodo_id text primary key,
  nombre text,
  zona text not null,
  lat double precision,
  lon double precision,
  tipo text,
  punto_seguro text,
  ruta text
);
alter table public.nodos enable row level security;
drop policy if exists "nodos_lectura" on public.nodos;
create policy "nodos_lectura" on public.nodos for select to anon using (true);

-- Realtime, igual que en el proyecto de Carlos (Atalaya no lo usa).
do $$
begin
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and tablename = 'lecturas_sensores') then
    alter publication supabase_realtime add table public.lecturas_sensores;
  end if;
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and tablename = 'eventos_riesgo') then
    alter publication supabase_realtime add table public.eventos_riesgo;
  end if;
end $$;

-- ─── Nodo de ejemplo ────────────────────────────────────────────────────────
insert into public.nodos (nodo_id, nombre, zona, lat, lon, tipo, punto_seguro, ruta)
values ('nodo1', 'Talud Valle Hermoso', 'Valle Hermoso', -0.1190, -79.2510, 'talud',
        'la cancha de la escuela', 'la vía principal hacia el parque central')
on conflict (nodo_id) do nothing;
