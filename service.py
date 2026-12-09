from datetime import datetime, timezone
from uuid import uuid4

from vision import analyze


def now():
    return datetime.now(timezone.utc).isoformat()


def rows(db, table, order="id"):
    result = []
    while True:
        page = db.table(table).select("*").order(order).range(len(result), len(result) + 99).execute().data
        result.extend(page)
        if len(page) < 100:
            return result


def configuration(db):
    sectors = {q["id"] for q in rows(db, "cuadrantes") if q["activo"]}
    cameras = {c["id"]: c for c in rows(db, "camaras") if c["activo"] and c["cuadrante_id"] in sectors}
    zones = {z["id"]: z for z in rows(db, "zonas") if z["activo"]}
    rules = {}
    for rule in rows(db, "reglas"):
        zone = zones.get(rule["zona_id"])
        if rule["activo"] and zone:
            rules.setdefault(zone["camara_id"], []).append({**rule, "rectangulo": zone["rectangulo"]})
    return [(video, cameras[video["camara_id"]], rules[video["camara_id"]])
            for video in rows(db, "videos", "orden")
            if video["activo"] and video["camara_id"] in cameras and rules.get(video["camara_id"])]


def process_run(db, run_id, queue, weight):
    def patch(table, key, **changes):
        db.table(table).update(changes).eq("id", key).execute()

    failures = 0
    try:
        from ultralytics import YOLO
        model = YOLO(weight)
        for job, (video, camera, rules) in queue:
            patch("procesamientos", job, estado="En proceso")
            try:
                for tracker in getattr(model.predictor, "trackers", []):
                    tracker.reset()
                payload = db.storage.from_("videos").download(video["ruta"])

                def publish(rule, episode, second, confidence, evidence):
                    key = f"{run_id}/{job}/{rule['id']}-{episode}.jpg"
                    db.storage.from_("evidencias").upload(
                        key, evidence, {"content-type": "image/jpeg", "upsert": "true"}
                    )
                    db.rpc("recibir_evento", {"datos": {
                        "procesamiento_id": job, "camara_id": camera["id"],
                        "cuadrante_id": camera["cuadrante_id"], "regla_id": rule["id"],
                        "episodio": episode, "evento": rule["evento"], "prioridad": rule["prioridad"],
                        "segundo": second, "confianza": confidence, "evidencia": key
                    }}).execute()

                analyze(payload, rules, model, publish)
                patch("procesamientos", job, estado="Procesado")
            except Exception as error:
                failures += 1
                patch("procesamientos", job, estado="Error", detalle=str(error)[:240])
        patch("ejecuciones", run_id, estado="Con incidencias" if failures else "Finalizada", finalizada=now())
    except Exception as error:
        db.table("procesamientos").update({"estado": "Error", "detalle": "Ejecución interrumpida"}).eq(
            "ejecucion_id", run_id).in_("estado", ["Pendiente", "En proceso"]).execute()
        patch("ejecuciones", run_id, estado="Error", detalle=str(error)[:240], finalizada=now())


def upload_video(db, camera, name, content, order):
    path = f"{camera}/{uuid4().hex}.mp4"
    bucket = db.storage.from_("videos")
    bucket.upload(path, content, {"content-type": "video/mp4"})
    try:
        db.table("videos").insert({"camara_id": camera, "nombre": name, "ruta": path, "orden": order}).execute()
    except Exception:
        bucket.remove([path])
        raise
