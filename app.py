import json
from base64 import b64encode
from html import escape
from math import isfinite
from pathlib import Path
from threading import Thread

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
from supabase import create_client

from service import configuration, now, process_run, rows, upload_video

st.set_page_config(page_title="Monitoreo por cuadrantes", layout="wide")


def show_header(title, *, login=False):
    """Aplica los estilos de la vista actual y muestra su encabezado."""
    if login:
        image_path = Path(__file__).with_name("vigia_fondo_ia.png")
        background = "linear-gradient(135deg, #0b2037, #164858)"
        try:
            image = b64encode(image_path.read_bytes()).decode("ascii")
        except OSError:
            image = ""
        if image:
            background = (
                "linear-gradient(135deg, rgba(8, 23, 39, .76), rgba(8, 23, 39, .45)), "
                f'url("data:image/png;base64,{image}")'
            )

        st.markdown(
            f"""
            <style>
                [data-testid="stAppViewContainer"] {{
                    background: {background} center / cover no-repeat fixed;
                }}
                [data-testid="stHeader"] {{
                    background: #0b2037;
                    color: #fff;
                }}
                .vigia-login {{
                    max-width: 780px;
                    margin: clamp(1rem, 7vh, 5rem) auto 1.5rem;
                    text-align: center;
                }}
                .vigia-login h1 {{
                    color: white;
                    font-size: clamp(2rem, 5vw, 3.5rem);
                    line-height: 1.12;
                    margin: 0;
                    padding: 0;
                    text-shadow: 0 2px 10px #081727;
                }}
                .vigia-login p {{
                    color: #e0f2fe;
                    font-size: 1.05rem;
                    margin: .75rem 0 0;
                }}
                [data-testid="stForm"] {{
                    background: var(--background-color, #fff);
                    box-sizing: border-box;
                    max-width: 440px;
                    margin-inline: auto;
                    padding: clamp(1rem, 4vw, 1.75rem);
                    border: 1px solid #6d8da1;
                    border-radius: 16px;
                    box-shadow: 0 18px 45px rgba(8, 23, 39, .28);
                }}
                [data-testid="stFormSubmitButton"] button {{
                    width: 100%;
                    background: #116074;
                    border-color: #116074;
                    color: #fff;
                }}
                [data-testid="stFormSubmitButton"] button:hover {{
                    background: #0b4657;
                    border-color: #0b4657;
                    color: #fff;
                }}
            </style>
            <header class="vigia-login">
                <h1>{escape(title)}</h1>
                <p>Provincia de Huamanga · Ayacucho</p>
            </header>
            """,
            unsafe_allow_html=True,
        )
        return

    st.markdown(
        f"""
        <style>
            [data-testid="stAppViewContainer"],
            [data-testid="stHeader"] {{
                background-color: #edf3f8;
                background-color: color-mix(
                    in srgb, var(--background-color, #fff) 92%, #397697
                );
            }}
            [data-testid="stSidebar"] {{
                border-right: 1px solid rgba(51, 100, 123, .27);
            }}
            [data-testid="stSidebar"] [data-testid="stRadio"] {{
                padding-top: .85rem;
                border-top: 1px solid rgba(51, 100, 123, .27);
            }}
            .vigia-panel {{
                margin-bottom: 1rem;
                padding: clamp(1rem, 3vw, 1.75rem);
                border-radius: 14px;
                background: linear-gradient(115deg, #122d46, #176072);
            }}
            .vigia-panel h1 {{
                color: #fff;
                font-size: clamp(1.6rem, 4vw, 2.5rem);
                line-height: 1.15;
                margin: 0;
                padding: 0;
            }}
            [data-testid="stMetric"] {{
                padding: .85rem 1rem;
                border: 1px solid rgba(51, 100, 123, .27);
                border-radius: 12px;
                background-color: var(--background-color, #fff);
            }}
        </style>
        <header class="vigia-panel">
            <p style="color:#e4f3f8;margin:0 0 .5rem;font-size:1rem;line-height:1.4;">
                <strong>VIGIA:</strong> Sistema inteligente de vigilancia por cuadrantes
            </p>
            <h1>{escape(title)}</h1>
        </header>
        """,
        unsafe_allow_html=True,
    )


def secret(key):
    return st.secrets["supabase"][key]


@st.cache_resource
def server_client():
    return create_client(secret("url"), secret("service_role_key"))


def auth_client():
    return create_client(secret("url"), secret("anon_key"))


def sign_in(db):
    with st.form("login"):
        email = st.text_input("Correo")
        password = st.text_input("Contraseña", type="password")
        if st.form_submit_button("Ingresar"):
            try:
                result = auth_client().auth.sign_in_with_password({"email": email.strip(), "password": password})
                profile = db.table("perfiles").select("*").eq("id", result.user.id).eq("activo", True).execute().data
                if not profile:
                    st.error("La cuenta no tiene un perfil activo.")
                    return
                db.table("accesos").insert({"usuario": result.user.id}).execute()
                st.session_state.token = result.session.access_token
                st.session_state.refresh_token = result.session.refresh_token
                st.rerun()
            except Exception:
                st.error("No se pudo iniciar sesión. Revisa las credenciales y la configuración del proyecto.")


def current_user(db):
    if "token" not in st.session_state:
        return None
    client = auth_client()
    try:
        user = client.auth.get_user(st.session_state.token).user
    except Exception:
        try:
            session = client.auth.refresh_session(st.session_state.refresh_token).session
            st.session_state.token = session.access_token
            st.session_state.refresh_token = session.refresh_token
            user = session.user
        except Exception:
            st.session_state.pop("token", None)
            st.session_state.pop("refresh_token", None)
            return None
    profiles = db.table("perfiles").select("*").eq("id", user.id).eq("activo", True).execute().data
    return profiles[0] if profiles else None


def label(row):
    return row.get("codigo", str(row["id"])) + " · " + row.get("nombre", row.get("evento", ""))


def pick(options, caption, current=None):
    if not options:
        st.info(f"Registra primero: {caption.lower()}.")
        return None
    ids = list(options)
    return st.selectbox(caption, ids, index=ids.index(current) if current in ids else 0,
                        format_func=lambda item: label(options[item]))


def indexed(db, table):
    return {row["id"]: row for row in rows(db, table)}


def fields(db, table, row):
    value = row.get
    active = st.checkbox("Activo", value=value("activo", True))
    if table == "cuadrantes":
        code = st.text_input("Código", value("codigo", ""))
        name = st.text_input("Nombre", value("nombre", ""))
        example = {"type": "Polygon", "coordinates": [[[-74.230,-13.160],[-74.224,-13.160],
                   [-74.224,-13.154],[-74.230,-13.154],[-74.230,-13.160]]]}
        geometry = st.text_area("Polígono GeoJSON (longitud, latitud)", json.dumps(value("poligono", example)))
        return lambda: {"codigo": required(code), "nombre": required(name), "poligono": polygon(geometry), "activo": active}
    if table == "camaras":
        sector = pick(indexed(db, "cuadrantes"), "Cuadrante", value("cuadrante_id"))
        code = st.text_input("Código de la fuente", value("codigo", ""))
        name = st.text_input("Nombre", value("nombre", ""))
        lat = st.number_input("Latitud", -90.0, 90.0, float(value("lat", -13.157)), format="%.6f")
        lon = st.number_input("Longitud", -180.0, 180.0, float(value("lon", -74.227)), format="%.6f")
        description = st.text_input("Características y ubicación de referencia", value("descripcion", ""))
        return lambda: {"codigo": required(code), "nombre": required(name), "lat": lat, "lon": lon,
                        "descripcion": description, "cuadrante_id": required(sector), "activo": active}
    if table == "zonas":
        camera = pick(indexed(db, "camaras"), "Cámara", value("camara_id"))
        name = st.text_input("Nombre", value("nombre", ""))
        st.caption("Coordenadas normalizadas de 0 a 1. El origen es la esquina superior izquierda.")
        rectangle = [st.number_input(key, 0.0, 1.0, float(number), step=.01)
                     for key, number in zip(["Izquierda", "Arriba", "Derecha", "Abajo"],
                                            value("rectangulo", [.25, .25, .75, .85]))]
        return lambda: {"camara_id": required(camera), "nombre": required(name),
                        "rectangulo": valid_rectangle(rectangle), "activo": active}
    if table == "reglas":
        zone = pick(indexed(db, "zonas"), "Zona de análisis", value("zona_id"))
        types = ["ingreso", "permanencia", "concentracion"]
        event = st.selectbox("Evento", types, index=types.index(value("evento", "ingreso")))
        seconds = st.number_input("Umbral en segundos (permanencia o concentración)", 0.0, 600.0,
                                  float(value("segundos", 5)), step=.5)
        count = st.number_input("Personas (concentración)", 1, 100, value("cantidad", 3))
        priorities = ["Baja", "Media", "Alta"]
        priority = st.selectbox("Prioridad", priorities, index=priorities.index(value("prioridad", "Media")))
        return lambda: {"zona_id": required(zone), "evento": event, "segundos": seconds,
                        "cantidad": count, "prioridad": priority, "activo": active}
    if table == "videos":
        name = st.text_input("Nombre", value("nombre", ""))
        order = st.number_input("Orden", min_value=0, value=value("orden", 0))
        return lambda: {"nombre": required(name), "orden": order, "activo": active}
    name = st.text_input("Nombre", value("nombre", ""))
    roles = ["Administrador", "Operador"]
    role = st.selectbox("Rol", roles, index=roles.index(value("rol", "Operador")))
    return lambda: {"nombre": required(name), "rol": role, "activo": active}


def required(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError("Completa los campos obligatorios.")
    return value.strip() if isinstance(value, str) else value


def valid_rectangle(values):
    if values[0] >= values[2] or values[1] >= values[3]:
        raise ValueError("La zona debe tener ancho y alto positivos.")
    return values


def polygon(raw):
    geo = json.loads(raw)
    if not isinstance(geo, dict) or geo.get("type") != "Polygon":
        raise ValueError("Introduce una geometría GeoJSON de tipo Polygon.")
    rings = geo.get("coordinates", [])
    if not rings:
        raise ValueError("El polígono requiere al menos un anillo.")
    for ring in rings:
        if len(ring) < 4 or ring[0] != ring[-1]:
            raise ValueError("Cada anillo debe estar cerrado y contener cuatro o más coordenadas.")
        for lon, lat in ring:
            if not isfinite(lon) or not isfinite(lat) or not (-180 <= lon <= 180 and -90 <= lat <= 90):
                raise ValueError("Coordenadas fuera de rango.")
    return geo


def upload_form(db):
    with st.form("upload"):
        camera = pick(indexed(db, "camaras"), "Cámara")
        video = st.file_uploader("Clip MP4", type=["mp4"])
        order = st.number_input("Orden de reproducción", min_value=0, value=0)
        if st.form_submit_button("Subir video"):
            if not camera or not video:
                st.error("Selecciona la cámara y el archivo.")
                return
            try:
                upload_video(db, camera, video.name, video.getvalue(), order)
                st.rerun()
            except Exception as error:
                st.error(str(error))


def users_form(db):
    with st.form("new_user"):
        email = st.text_input("Correo")
        password = st.text_input("Contraseña inicial", type="password")
        builder = fields(db, "perfiles", {})
        if st.form_submit_button("Crear cuenta"):
            try:
                data = builder()
                if len(password) < 12:
                    raise ValueError("Usa al menos 12 caracteres para la contraseña inicial.")
                normalized_email = required(email).lower()
                account = db.auth.admin.create_user({
                    "email": normalized_email, "password": password, "email_confirm": True
                }).user
                try:
                    db.table("perfiles").insert({**data, "id": account.id, "email": normalized_email}).execute()
                except Exception:
                    db.auth.admin.delete_user(account.id)
                    raise
                st.rerun()
            except Exception as error:
                st.error(str(error))


def administration(db, user):
    names = {"cuadrantes": "Cuadrantes", "camaras": "Cámaras", "videos": "Videos",
             "zonas": "Zonas de análisis", "reglas": "Reglas", "perfiles": "Usuarios"}
    table = st.selectbox("Registro", list(names), format_func=names.get)
    data = indexed(db, table)
    st.dataframe(list(data.values()), hide_index=True)
    choices = list(data)
    selected = st.selectbox("Acción", [None, *choices],
                            format_func=lambda key: "Nuevo registro" if key is None else label(data[key]))
    if selected is None and table == "videos":
        upload_form(db)
        return
    if selected is None and table == "perfiles":
        users_form(db)
        return
    with st.form(f"registro_{table}_{selected}"):
        builder = fields(db, table, data.get(selected, {}))
        save = st.form_submit_button("Guardar")
        disable = st.form_submit_button("Dar de baja", disabled=selected is None)
        if save or disable:
            try:
                changes = {"activo": False} if disable else builder()
                if table == "perfiles" and selected == user["id"]:
                    if not changes["activo"] or changes["rol"] != "Administrador":
                        raise ValueError("La cuenta administradora actual debe permanecer activa.")
                if selected is None:
                    db.table(table).insert(changes).execute()
                else:
                    db.table(table).update(changes).eq("id", selected).execute()
                st.rerun()
            except Exception as error:
                st.error(str(error))


def start_pilot(db, user):
    pending = configuration(db)
    if not pending:
        st.warning("Registra un cuadrante, una cámara activa, un MP4 y una regla activa para su zona.")
        return
    run = db.table("ejecuciones").insert({"usuario": user["id"]}).execute().data[0]["id"]
    try:
        jobs = db.table("procesamientos").insert([
            {"ejecucion_id": run, "video_id": video["id"]} for video, _, _ in pending
        ]).execute().data
        job_ids = {job["video_id"]: job["id"] for job in jobs}
        queue = [(job_ids[video["id"]], (video, camera, rules)) for video, camera, rules in pending]
        worker_db = create_client(secret("url"), secret("service_role_key"))
        Thread(target=process_run, args=(worker_db, run, queue, "yolo11n.pt"), daemon=True).start()
    except Exception:
        db.table("ejecuciones").update({"estado": "Error", "finalizada": now()}).eq("id", run).execute()
        raise


def monitor(db, user):
    st.caption("Fuentes simuladas mediante videos pregrabados")
    runs = rows(db, "ejecuciones")
    active = any(run["estado"] == "En proceso" for run in runs)
    if user["rol"] == "Administrador":
        if st.button("Iniciar piloto", type="primary", disabled=active):
            try:
                start_pilot(db, user)
            except Exception as error:
                st.error(str(error))

    @st.fragment(run_every="4s")
    def status():
        if not current_user(db):
            st.rerun(scope="app")
        runs = rows(db, "ejecuciones")
        if not runs:
            st.info("El piloto aún no tiene ejecuciones.")
            return
        latest = runs[-1]
        st.subheader(f"Ejecución {latest['id']} · {latest['estado']}")
        if latest["detalle"]:
            st.warning(latest["detalle"])
        jobs = [job for job in rows(db, "procesamientos") if job["ejecucion_id"] == latest["id"]]
        videos, cameras = indexed(db, "videos"), indexed(db, "camaras")
        table = []
        for job in jobs:
            video = videos[job["video_id"]]
            table.append({"Cámara": cameras[video["camara_id"]]["codigo"], "Video": video["nombre"],
                          "Estado": job["estado"], "Detalle": job["detalle"]})
        st.dataframe(table, hide_index=True)
        ids = {job["id"] for job in jobs}
        st.metric("Alertas generadas", sum(a["procesamiento_id"] in ids for a in rows(db, "alertas")))
        if active and latest["estado"] != "En proceso":
            if st.button("Actualizar acciones"):
                st.rerun(scope="app")

    status()


def map_panel(db):
    @st.fragment(run_every="5s")
    def live_map():
        if not current_user(db):
            st.rerun(scope="app")
        sectors = indexed(db, "cuadrantes")
        cameras = indexed(db, "camaras")
        alerts = [a for a in rows(db, "alertas") if not a["archivada"]]
        points = [(cam["lat"], cam["lon"]) for cam in cameras.values() if cam["activo"]]
        chart = folium.Map(location=points[0] if points else [-13.157, -74.224], zoom_start=14)
        for sector in sectors.values():
            count = sum(a["cuadrante_id"] == sector["id"] and a["estado"] == "Pendiente" for a in alerts)
            caption = f"{escape(label(sector))} · {count} pendientes"
            folium.GeoJson(sector["poligono"], tooltip=caption,
                           style_function=lambda _, n=count: {"color": "#d97706" if n else "#087e82",
                                                              "fillOpacity": .18}).add_to(chart)
        for cam in cameras.values():
            if cam["activo"]:
                folium.CircleMarker((cam["lat"], cam["lon"]), radius=5,
                                    tooltip=escape(label(cam))).add_to(chart)
        if len(set(points)) > 1:
            chart.fit_bounds(points)
        st_folium(chart, height=440, use_container_width=True, returned_objects=[], key="map")
        sector = pick(sectors, "Consultar alertas del cuadrante")
        if sector:
            data = [a for a in alerts if a["cuadrante_id"] == sector]
            st.dataframe([{"Alerta": a["id"], "Cámara": cameras[a["camara_id"]]["codigo"],
                           "Evento": a["evento"], "Estado": a["estado"], "Prioridad": a["prioridad"]}
                          for a in reversed(data)], hide_index=True)
    live_map()


def alert_panel(db, user):
    sectors = indexed(db, "cuadrantes")
    options = [None, *sectors]
    sector = st.selectbox("Cuadrante", options, format_func=lambda key: "Todos" if key is None else label(sectors[key]))
    state = st.selectbox("Estado", ["Todos", "Pendiente", "Verificada", "Descartada"])
    alerts = [a for a in reversed(rows(db, "alertas")) if not a["archivada"]
              and (sector is None or a["cuadrante_id"] == sector)
              and (state == "Todos" or a["estado"] == state)]
    if not alerts:
        st.info("No hay alertas para esta consulta.")
        return
    choices = {a["id"]: a for a in alerts}
    selected = st.selectbox("Alerta", list(choices), format_func=lambda key: (
        f"{key} · {choices[key]['evento']} · {label(sectors[choices[key]['cuadrante_id']])}"))
    alert = choices[selected]
    signed = db.storage.from_("evidencias").create_signed_url(alert["evidencia"], 300)
    st.image(signed["signedURL"], caption=f"Segundo {alert['segundo']} del video")
    st.write(f"{alert['estado']} · Prioridad {alert['prioridad']} · {alert['fecha']}")
    with st.form(f"revision_{selected}"):
        new_state = st.radio("Verificación", ["Verificada", "Descartada"], horizontal=True)
        note = st.text_area("Observación")
        if st.form_submit_button("Registrar revisión"):
            try:
                db.rpc("revisar_alerta", {"alerta": selected, "actor": user["id"], "esperado": alert["estado"],
                                          "estado_nuevo": new_state, "nota": note.strip()}).execute()
                st.rerun()
            except Exception as error:
                st.error(str(error))
    if user["rol"] == "Administrador" and st.button("Archivar alerta"):
        db.table("alertas").update({"archivada": True}).eq("id", selected).execute()
        st.rerun()
    st.subheader("Historial de la alerta")
    st.dataframe([r for r in rows(db, "historial_alertas") if r["alerta_id"] == selected], hide_index=True)


def report(db, user):
    options = ["alertas", "detecciones", "historial_alertas", "procesamientos", "ejecuciones"]
    if user["rol"] == "Administrador":
        options.append("accesos")
    table = st.selectbox("Registro", options)
    frame = pd.DataFrame(rows(db, table))
    st.dataframe(frame, hide_index=True)
    st.download_button("Descargar CSV", frame.to_csv(index=False).encode("utf-8-sig"), f"{table}.csv", "text/csv")


try:
    db = server_client()
except Exception:
    st.info("Configura los secretos de Supabase indicados en la guía de instalación.")
    st.stop()

user = current_user(db)
if not user:
    show_header("VIGIA: Sistema inteligente de vigilancia por cuadrantes", login=True)
    sign_in(db)
    st.stop()

st.sidebar.write(f"{user['nombre']} · {user['rol']}")
if st.sidebar.button("Cerrar sesión"):
    st.session_state.clear()
    st.rerun()
pages = ["Monitoreo", "Mapa de cuadrantes", "Alertas", "Historial"]
if user["rol"] == "Administrador":
    pages.append("Administración")
page = st.sidebar.radio("Sección", pages)
show_header(page)
if page == "Monitoreo":
    monitor(db, user)
elif page == "Mapa de cuadrantes":
    map_panel(db)
elif page == "Alertas":
    alert_panel(db, user)
elif page == "Historial":
    report(db, user)
else:
    administration(db, user)
