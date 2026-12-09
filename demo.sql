-- Configuración ficticia para la demostración. Ejecutar después de schema.sql.
begin;
insert into public.cuadrantes(codigo,nombre,poligono)
select codigo, nombre, jsonb_build_object('type','Polygon','coordinates',
 jsonb_build_array(jsonb_build_array(
 jsonb_build_array(oeste,-13.160),jsonb_build_array(este,-13.160),
 jsonb_build_array(este,-13.154),jsonb_build_array(oeste,-13.154),
 jsonb_build_array(oeste,-13.160))))
from (values ('A','Cuadrante de demostración A',-74.230,-74.224),
 ('B','Cuadrante de demostración B',-74.224,-74.218),
 ('C','Cuadrante de demostración C',-74.218,-74.212)) as q(codigo,nombre,oeste,este)
on conflict (codigo) do nothing;
insert into public.camaras(codigo,nombre,cuadrante_id,lat,lon,descripcion)
select c.codigo,c.nombre,q.id,c.lat,c.lon,'Fuente simulada con videos MP4'
from (values ('CAM-01','Acceso principal','A',-13.157,-74.227),
 ('CAM-02','Área de espera','A',-13.156,-74.226),
 ('CAM-03','Zona común','B',-13.157,-74.221),
 ('CAM-04','Acceso secundario','B',-13.156,-74.220),
 ('CAM-05','Área de tránsito','C',-13.157,-74.215)) as c(codigo,nombre,sector,lat,lon)
join public.cuadrantes q on q.codigo=c.sector
on conflict (codigo) do nothing;
insert into public.zonas(camara_id,nombre,rectangulo)
select c.id,'Zona base','[0.25,0.25,0.75,0.85]'::jsonb
from public.camaras c
where c.codigo in ('CAM-01','CAM-02','CAM-03','CAM-04','CAM-05')
and not exists(select 1 from public.zonas z where z.camara_id=c.id and z.nombre='Zona base');
insert into public.reglas(zona_id,evento,segundos,cantidad,prioridad)
select z.id,r.evento,r.segundos,r.cantidad,r.prioridad
from (values ('CAM-01','ingreso',0,1,'Media'),('CAM-02','permanencia',5,1,'Media'),
 ('CAM-03','concentracion',3,3,'Alta'),('CAM-04','ingreso',0,1,'Media'),
 ('CAM-04','permanencia',5,1,'Media'),('CAM-05','concentracion',3,3,'Alta'))
as r(codigo,evento,segundos,cantidad,prioridad)
join public.camaras c on c.codigo=r.codigo
join public.zonas z on z.camara_id=c.id and z.nombre='Zona base'
on conflict (zona_id,evento) do nothing;
commit;
