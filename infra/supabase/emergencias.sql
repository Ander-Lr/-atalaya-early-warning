-- Atalaya · módulo de emergencias (EcoHack ESPE 2026)
-- Lo ejecuta Anderson en Supabase > SQL Editor, DESPUÉS de que existan
-- lecturas_sensores, eventos_riesgo y nodos (las crea Carlos con el SQL del archivo 05).
-- Se puede ejecutar varias veces: no borra datos.

-- ─── 1. Ajuste al contrato de Carlos (avisarle) ─────────────────────────────
-- El node-monitor de Atalaya escribe eventos nodo_offline con fuente 'monitor'.
alter table public.eventos_riesgo drop constraint if exists eventos_riesgo_fuente_check;
alter table public.eventos_riesgo add constraint eventos_riesgo_fuente_check
  check (fuente in ('reglas', 'modelo', 'prueba', 'monitor'));

-- Índices para que el dashboard y el monitor no recorran toda la tabla
-- (una lectura cada 3 s son 28.800 filas al día por nodo).
create index if not exists lecturas_nodo_fecha on public.lecturas_sensores (nodo_id, created_at desc);
create index if not exists eventos_nodo_id on public.eventos_riesgo (nodo_id, id desc);

-- ─── 2. Tablas de Anderson ───────────────────────────────────────────────────
create table if not exists public.suscriptores (
  id bigint generated always as identity primary key,
  telefono text not null unique,          -- E.164: +5939XXXXXXXX
  nombre text,
  zona text not null,
  rol text not null default 'ciudadano' check (rol in ('ciudadano', 'autoridad')),
  activo boolean not null default true,
  consentimiento_at timestamptz not null default now()
);
create index if not exists suscriptores_zona on public.suscriptores (zona, rol) where activo;
-- RLS sin política para anon: solo Atalaya (service_role) ve los teléfonos.
alter table public.suscriptores enable row level security;

create table if not exists public.alertas_enviadas (
  id bigint generated always as identity primary key,
  evento_id bigint references public.eventos_riesgo(id),
  suscriptor_id bigint references public.suscriptores(id) on delete set null,
  plantilla text not null,
  estado text not null default 'en_cola' check (estado in ('en_cola', 'enviado', 'entregado', 'fallido')),
  enviado_at timestamptz not null default now()
);
-- Columnas que Atalaya necesita además del contrato del archivo 05.
alter table public.alertas_enviadas add column if not exists envio_id uuid;
alter table public.alertas_enviadas add column if not exists zona text;
alter table public.alertas_enviadas add column if not exists id_externo text;
alter table public.alertas_enviadas add column if not exists error text;
alter table public.alertas_enviadas add column if not exists actualizado_at timestamptz not null default now();
create unique index if not exists alertas_envio_id on public.alertas_enviadas (envio_id);
-- Un suscriptor recibe cada evento una sola vez, aunque el trabajador se reinicie.
create unique index if not exists alertas_evento_suscriptor on public.alertas_enviadas (evento_id, suscriptor_id);
create index if not exists alertas_externo on public.alertas_enviadas (id_externo);
create index if not exists alertas_zona_plantilla on public.alertas_enviadas (zona, plantilla, enviado_at desc);
-- Si la tabla ya existía con el SQL del archivo 05, se permite borrar suscriptores.
alter table public.alertas_enviadas drop constraint if exists alertas_enviadas_suscriptor_id_fkey;
alter table public.alertas_enviadas add constraint alertas_enviadas_suscriptor_id_fkey
  foreign key (suscriptor_id) references public.suscriptores(id) on delete set null;

alter table public.alertas_enviadas enable row level security;
drop policy if exists "alertas_lectura" on public.alertas_enviadas;
create policy "alertas_lectura" on public.alertas_enviadas for select to anon using (true);

-- Realtime para el dashboard de Carlos (index.html); Atalaya no lo necesita.
do $$
begin
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and tablename = 'alertas_enviadas') then
    alter publication supabase_realtime add table public.alertas_enviadas;
  end if;
end $$;

-- ─── 3. Vistas y función que lee Atalaya ───────────────────────────────────
-- Estado de cada nodo en una sola consulta: última lectura, nivel y último aviso de silencio.
create or replace view public.v_estado_nodos with (security_invoker = true) as
select n.nodo_id, n.nombre, n.zona, n.lat, n.lon, n.tipo, n.punto_seguro, n.ruta,
       l.ultima_lectura,
       coalesce(e.nivel, 0) as nivel,
       o.ultimo_offline
from public.nodos n
left join lateral (
  select max(created_at) as ultima_lectura from public.lecturas_sensores where nodo_id = n.nodo_id
) l on true
left join lateral (
  select nivel from public.eventos_riesgo
  where nodo_id = n.nodo_id and tipo <> 'nodo_offline' order by id desc limit 1
) e on true
left join lateral (
  select max(created_at) as ultimo_offline from public.eventos_riesgo
  where nodo_id = n.nodo_id and tipo = 'nodo_offline'
) o on true;

-- Cuántos mensajes salieron por evento.
create or replace view public.v_resumen_alertas with (security_invoker = true) as
select evento_id,
       max(zona) as zona,
       max(plantilla) as plantilla,
       count(*) as total,
       count(*) filter (where estado = 'en_cola') as en_cola,
       count(*) filter (where estado = 'enviado') as enviados,
       count(*) filter (where estado = 'entregado') as entregados,
       count(*) filter (where estado = 'fallido') as fallidos,
       max(actualizado_at) as ultima
from public.alertas_enviadas
group by evento_id;

-- Series del dashboard agregadas en la base: promedio por cubeta de p_cubeta segundos.
-- delta_incl va en null hasta que Carlos guarde la inclinación relativa al reposo;
-- cuando exista la columna, cambia "null::double precision" por "avg(delta_incl)".
create or replace function public.lecturas_serie(p_nodo text, p_desde timestamptz, p_cubeta integer)
returns table (
  instante timestamptz, rot_x double precision, rot_y double precision,
  delta_incl double precision, suelo double precision, gota double precision,
  temperatura double precision, humedad_aire double precision, muestras bigint
)
language sql stable security invoker as $$
  select to_timestamp(floor(extract(epoch from created_at) / greatest(p_cubeta, 1)) * greatest(p_cubeta, 1)),
         avg(rot_x), avg(rot_y), null::double precision,
         avg(suelo_20cm), avg(gota_lluvia), avg(temperatura), avg(humedad_aire), count(*)
  from public.lecturas_sensores
  where nodo_id = p_nodo and created_at >= p_desde
  group by 1
  order by 1
$$;

-- ─── 4. Datos de la maqueta (completar con lo que pase Carlos) ──────────────
-- insert into public.nodos (nodo_id, nombre, zona, lat, lon, tipo, punto_seguro, ruta)
-- values ('nodo1', 'Talud Valle Hermoso', 'Valle Hermoso', -0.1190, -79.2510, 'talud',
--         'la cancha de la escuela', 'la vía principal hacia el parque central')
-- on conflict (nodo_id) do nothing;
