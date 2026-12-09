begin;
create table public.cuadrantes (
 id bigint generated always as identity primary key, codigo text unique not null,
 nombre text not null, poligono jsonb not null, activo boolean not null default true
);
create table public.camaras (
 id bigint generated always as identity primary key, codigo text unique not null,
 nombre text not null, cuadrante_id bigint not null references public.cuadrantes,
 lat double precision not null check(lat between -90 and 90),
 lon double precision not null check(lon between -180 and 180),
 descripcion text not null default '', activo boolean not null default true
);
create table public.videos (
 id bigint generated always as identity primary key, camara_id bigint not null references public.camaras,
 nombre text not null, ruta text unique not null, orden integer not null default 0,
 activo boolean not null default true
);
create table public.zonas (
 id bigint generated always as identity primary key, camara_id bigint not null references public.camaras,
 nombre text not null, rectangulo jsonb not null, activo boolean not null default true
);
create table public.reglas (
 id bigint generated always as identity primary key, zona_id bigint not null references public.zonas,
 evento text not null check(evento in ('ingreso','permanencia','concentracion')),
 segundos double precision not null check(segundos >= 0),
 cantidad integer not null check(cantidad >= 1),
 prioridad text not null check(prioridad in ('Baja','Media','Alta')),
 activo boolean not null default true, unique(zona_id,evento)
);
create table public.perfiles (
 id uuid primary key references auth.users, nombre text not null, email text unique not null,
 rol text not null check(rol in ('Administrador','Operador')), activo boolean not null default true
);
create table public.ejecuciones (
 id bigint generated always as identity primary key, iniciada timestamptz not null default now(),
 finalizada timestamptz, usuario uuid not null references public.perfiles,
 estado text not null default 'En proceso', detalle text
);
create unique index una_ejecucion_activa on public.ejecuciones(estado) where estado = 'En proceso';
create table public.procesamientos (
 id bigint generated always as identity primary key,
 ejecucion_id bigint not null references public.ejecuciones,
 video_id bigint not null references public.videos, estado text not null default 'Pendiente',
 detalle text, unique(ejecucion_id,video_id)
);
create table public.alertas (
 id bigint generated always as identity primary key,
 procesamiento_id bigint not null references public.procesamientos,
 camara_id bigint not null references public.camaras,
 cuadrante_id bigint not null references public.cuadrantes,
 regla_id bigint not null references public.reglas, episodio integer not null,
 evento text not null, prioridad text not null, segundo double precision not null,
 confianza double precision, evidencia text not null,
 fecha timestamptz not null default now(),
 estado text not null default 'Pendiente' check(estado in ('Pendiente','Verificada','Descartada')),
 archivada boolean not null default false, unique(procesamiento_id,regla_id,episodio)
);
create table public.detecciones (
 id bigint generated always as identity primary key,
 procesamiento_id bigint not null references public.procesamientos,
 regla_id bigint not null references public.reglas, episodio integer not null,
 segundo double precision not null check(segundo >= 0), confianza double precision,
 fecha timestamptz not null default now(),
 unique(procesamiento_id,regla_id,episodio)
);
create function public.recibir_evento(datos jsonb)
returns void language plpgsql set search_path = public as $$
declare
 trabajo bigint := (datos->>'procesamiento_id')::bigint;
 regla bigint := (datos->>'regla_id')::bigint;
 secuencia integer := (datos->>'episodio')::integer;
 camara bigint := (datos->>'camara_id')::bigint;
begin
 if not exists (
   select 1 from procesamientos p join videos v on v.id=p.video_id
   join reglas r on r.id=regla join zonas z on z.id=r.zona_id
   where p.id=trabajo and p.estado='En proceso' and v.camara_id=camara and z.camara_id=camara
 ) then raise exception 'Origen de detección inválido'; end if;
 insert into detecciones(procesamiento_id,regla_id,episodio,segundo,confianza)
 values(trabajo,regla,secuencia,(datos->>'segundo')::double precision,(datos->>'confianza')::double precision)
 on conflict do nothing;
 insert into alertas(procesamiento_id,camara_id,cuadrante_id,regla_id,episodio,
                     evento,prioridad,segundo,confianza,evidencia)
 values(trabajo,camara,(datos->>'cuadrante_id')::bigint,regla,secuencia,
        datos->>'evento',datos->>'prioridad',(datos->>'segundo')::double precision,
        (datos->>'confianza')::double precision,datos->>'evidencia')
 on conflict do nothing;
end $$;
revoke execute on function public.recibir_evento(jsonb) from public, anon, authenticated;
grant execute on function public.recibir_evento(jsonb) to service_role;
create table public.historial_alertas (
 id bigint generated always as identity primary key, alerta_id bigint not null references public.alertas,
 usuario uuid not null references public.perfiles, anterior text not null, nuevo text not null,
 observacion text not null, fecha timestamptz not null default now()
);
create table public.accesos (
 id bigint generated always as identity primary key, usuario uuid not null references public.perfiles,
 fecha timestamptz not null default now()
);
create function public.revisar_alerta(alerta bigint, actor uuid, esperado text, estado_nuevo text, nota text)
returns void language plpgsql set search_path = public as $$
begin
 if not exists (select 1 from perfiles where id = actor and activo) then
   raise exception 'Usuario inactivo';
 end if;
 update alertas set estado = estado_nuevo where id = alerta and estado = esperado and not archivada;
 if not found then raise exception 'La alerta cambió. Actualiza la bandeja.'; end if;
 insert into historial_alertas(alerta_id,usuario,anterior,nuevo,observacion)
 values(alerta,actor,esperado,estado_nuevo,nota);
end $$;
revoke execute on function public.revisar_alerta(bigint,uuid,text,text,text) from public, anon, authenticated;
grant execute on function public.revisar_alerta(bigint,uuid,text,text,text) to service_role;
do $$
declare t text;
begin
 foreach t in array array['cuadrantes','camaras','videos','zonas','reglas','perfiles','ejecuciones',
 'procesamientos','detecciones','alertas','historial_alertas','accesos'] loop
   execute format('alter table public.%I enable row level security',t);
   execute format('revoke all on public.%I from anon, authenticated',t);
   execute format('grant all on public.%I to service_role',t);
 end loop;
end $$;
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types) values
 ('videos','videos',false,50000000,array['video/mp4']),
 ('evidencias','evidencias',false,5000000,array['image/jpeg']);
commit;
