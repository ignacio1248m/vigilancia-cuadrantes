# Monitoreo automático por cuadrantes

Piloto de tesis con cinco fuentes simuladas mediante videos MP4. Python analiza los clips y registra alertas por ingreso, permanencia o concentración. Streamlit presenta el mapa, monitoreo, administración, verificación e historial. PostgreSQL, Auth y Storage se alojan en Supabase.

## 1. Supabase

1. Crea un proyecto en Supabase. Desde **SQL Editor**, ejecuta una sola vez `schema.sql`. Crea las tablas, las restricciones, la función transaccional de revisión y dos buckets privados.
2. Ejecuta `demo.sql` para registrar cinco cámaras simuladas y tres **cuadrantes ficticios**. Puedes editar esa configuración desde la aplicación.
3. Desde **Authentication → Users**, crea y confirma el correo del administrador. Después ejecuta en SQL Editor, sustituyendo el correo.

```sql
insert into public.perfiles(id,nombre,email,rol)
select id,'Administrador del piloto',email,'Administrador'
from auth.users where email='TU-CORREO@EJEMPLO.COM';
```

4. Guarda la URL del proyecto y sus claves de API. El programa usa las claves JWT heredadas `anon` y `service_role`. Conserva la clave de servidor en el gestor de secretos. No la incluyas en el repositorio ni la compartas por chat. El acceso a las tablas y objetos privados lo realiza el servidor después de verificar cuenta y rol.

## 2. Publicación

1. Sube el contenido de este directorio a un repositorio GitHub. Incluye `.streamlit/config.toml`, `requirements.txt` y `packages.txt`.
2. En Streamlit Community Cloud, elige ese repositorio y `app.py` como archivo principal. Selecciona Python 3.11 en la configuración avanzada si está disponible.
3. Agrega los siguientes secretos en la configuración de la aplicación. Usa las credenciales del paso anterior.

```toml
[supabase]
url = "https://TU-PROYECTO.supabase.co"
anon_key = "TU-CLAVE-ANON"
service_role_key = "TU-CLAVE-SERVICE-ROLE"
```

Al iniciar el primer análisis, Ultralytics obtiene el modelo `yolo11n.pt` si los pesos todavía no están disponibles en el entorno. La aplicación usa un solo modelo y procesa un clip a la vez para reducir la carga. El rendimiento máximo y la disponibilidad dependen del alojamiento. Consultar las condiciones de licencia de Ultralytics antes de reutilizar el programa para otros fines.

## 3. Prueba con videos

1. Abre la aplicación, inicia sesión como administrador y entra en **Administración → Videos → Nuevo registro**. Sube MP4 cortos, idealmente de 10 a 25 segundos, y asócialos con las cámaras de demostración. Para los ejemplos de permanencia y concentración mantén a las personas dentro del área durante el umbral configurado.
2. En **Zonas de análisis**, ajusta el rectángulo de cada fuente con coordenadas normalizadas. Por ejemplo, `[0.25,0.25,0.75,0.85]` abarca el área comprendida entre el 25 % y el 75 % del ancho y el 25 % y el 85 % de la altura. Usa clips con encuadre fijo. El detector aplica la regla al punto inferior central de cada persona detectada.
3. En **Reglas**, revisa las prioridades y umbrales. Para la concentración se necesita que el conteo alcance el mínimo y se mantenga durante el intervalo. Ingreso requiere observar una trayectoria fuera y luego dentro.
4. En **Monitoreo**, pulsa **Iniciar piloto** una vez. El servidor procesa los clips activos de las cinco fuentes en secuencia y registra los errores por clip. Una nueva ejecución vuelve a analizar los videos activos y genera su propio historial.
5. Consulta el **Mapa de cuadrantes** y abre **Alertas** para revisar la evidencia. Crea un operador desde **Administración → Usuarios** y comprueba que la cuenta ve la bandeja sin disponer de acceso de administración.

Se requieren clips de prueba aportados por el investigador. La referencia territorial de cada cámara se fija en la configuración. El rectángulo sobre la imagen solo determina dónde se aplica la regla. Para el piloto, usa clips preparados para la investigación y conserva las evidencias en el almacenamiento privado.

## 4. Verificación del piloto

| Código | Comprobación |
|---|---|
| CP-01 | Guardar y recuperar una fuente de video. |
| CP-02 | Vincular la fuente a su cuadrante y confirmar el punto en el mapa. |
| CP-03 | Analizar un ingreso o una permanencia anotada previamente. |
| CP-04 | Revisar que la detección genera una alerta con evidencia y segundo del clip. |
| CP-05 | Localizar la alerta en el cuadrante asignado. |
| CP-06 | Verificar o descartar la alerta y guardar la observación. |
| CP-07 | Volver a abrir la aplicación y recuperar la revisión en el historial. |
| CP-08 | Ingresar como operador y comprobar la restricción de administración. |

Incluye al menos un clip sin eventos, uno con un ingreso, uno con permanencia y uno con concentración. Para documentar la detección, anota los eventos esperados por segundo y contrástalos con la exportación de alertas. Las pruebas del software aportan evidencia técnica del piloto. El cuestionario pretest y postest se aplica según el alcance metodológico aprobado.

## 5. Operación y fallos

- El mantenimiento usa bajas lógicas para conservar la trazabilidad. Las alertas guardan el cuadrante en el momento del evento.
- Una ejecución permanece activa hasta que el proceso termina. Si el servidor se reinicia mientras procesa clips, verifica primero que la instancia anterior esté detenida. Luego marca la ejecución interrumpida desde SQL Editor con las siguientes sentencias y vuelve a iniciar un piloto. Sustituye `123` por su identificador.

```sql
update public.procesamientos set estado='Error', detalle='Servidor reiniciado'
where ejecucion_id=123 and estado in ('Pendiente','En proceso');
update public.ejecuciones set estado='Error', finalizada=now(), detalle='Servidor reiniciado'
where id=123 and estado='En proceso';
```

- Los archivos y fotogramas cuentan para la cuota de Storage. La baja de un registro conserva el objeto para trazabilidad. El administrador de Supabase puede gestionar la retención conforme al protocolo del piloto.
- Pruebas unitarias sin Supabase ni dependencias de IA: `python -m unittest -v test_vision.py`.
