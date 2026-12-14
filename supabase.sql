-- Pega todo esto en Supabase → SQL Editor → New query → Run.
-- Cambia los dos correos del final por el tuyo y el de tu esposa.

create table if not exists miembros (
  email  text primary key,
  nombre text not null
);

create table if not exists estado (
  key             text primary key,
  estado          text not null default '',
  comentarios     jsonb not null default '[]',
  actualizado_por text,
  updated_at      timestamptz not null default now()
);

alter table miembros enable row level security;
alter table estado   enable row level security;

create or replace function es_miembro() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from miembros where email = lower(auth.jwt() ->> 'email'))
$$;

create policy "miembros: leer" on miembros for select to authenticated using (es_miembro());
create policy "estado: leer"   on estado   for select to authenticated using (es_miembro());
create policy "estado: crear"  on estado   for insert to authenticated with check (es_miembro());
create policy "estado: editar" on estado   for update to authenticated using (es_miembro()) with check (es_miembro());

-- Cambios en vivo entre los dos teléfonos
alter publication supabase_realtime add table estado;

insert into miembros (email, nombre) values
  ('TU_CORREO@gmail.com', 'Diego'),
  ('CORREO_DE_TU_ESPOSA@gmail.com', 'Esposa')
on conflict (email) do update set nombre = excluded.nombre;
