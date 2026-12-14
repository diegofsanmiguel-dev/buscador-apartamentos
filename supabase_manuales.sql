-- Avisos agregados a mano (Instagram, TikTok, Marketplace...). Pega en Supabase → SQL Editor → Run.
create table if not exists manuales (
  id          bigint generated always as identity primary key,
  url         text not null,
  fuente      text,
  barrio      text,
  precio      numeric,
  area        numeric,
  hab         int,
  contacto    text,
  ascensor    boolean,
  notas       text,
  creado_por  text,
  created_at  timestamptz not null default now()
);
alter table manuales enable row level security;
create policy "manuales: leer"   on manuales for select to authenticated using (es_miembro());
create policy "manuales: crear"  on manuales for insert to authenticated with check (es_miembro());
create policy "manuales: editar" on manuales for update to authenticated using (es_miembro()) with check (es_miembro());
create policy "manuales: borrar" on manuales for delete to authenticated using (es_miembro());
grant select, insert, update, delete on public.manuales to authenticated;
