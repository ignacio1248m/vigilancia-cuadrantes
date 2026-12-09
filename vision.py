from collections import defaultdict
from dataclasses import dataclass, field
from math import isfinite
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Callable


@dataclass
class RuleState:
    previous: dict = field(default_factory=dict)
    entered: dict = field(default_factory=dict)
    fired: set = field(default_factory=set)
    crowded_since: float | None = None
    crowd_fired: bool = False


def evaluate(rule, state, people, second):
    """Return confidence scores for new episodes in the current sample."""
    left, top, right, bottom = rule["rectangulo"]
    hits = []
    occupants = []
    for track, x, y, confidence in people:
        inside = left <= x <= right and top <= y <= bottom
        previous = state.previous.get(track)
        if previous and second - previous[1] > 1:
            previous = None
            state.entered.pop(track, None)
            state.fired.discard(track)
        if inside:
            occupants.append(confidence)
            if track not in state.entered:
                state.entered[track] = second
            if rule["evento"] == "ingreso" and previous and not previous[0]:
                hits.append(confidence)
            if (rule["evento"] == "permanencia" and track not in state.fired
                    and second - state.entered[track] >= rule["segundos"]):
                state.fired.add(track)
                hits.append(confidence)
        else:
            state.entered.pop(track, None)
            state.fired.discard(track)
        state.previous[track] = (inside, second)
    expired = [track for track, (_, time) in state.previous.items() if second - time > 1]
    for track in expired:
        del state.previous[track]
        state.entered.pop(track, None)
        state.fired.discard(track)
    if rule["evento"] == "concentracion":
        if len(occupants) < rule["cantidad"]:
            state.crowded_since = None
            state.crowd_fired = False
        else:
            if state.crowded_since is None:
                state.crowded_since = second
            if not state.crowd_fired and second - state.crowded_since >= rule["segundos"]:
                state.crowd_fired = True
                hits.append(min(occupants))
    return hits


def analyze(payload, rules, model, emit: Callable):
    import cv2

    with TemporaryDirectory() as folder:
        path = Path(folder) / "entrada.mp4"
        path.write_bytes(payload)
        capture = cv2.VideoCapture(str(path))
        try:
            if not capture.isOpened():
                raise ValueError("No se pudo abrir el MP4.")
            fps = capture.get(cv2.CAP_PROP_FPS)
            if not isfinite(fps) or fps <= 0:
                raise ValueError("El MP4 no informa una frecuencia de fotogramas válida.")
            sample_step = max(1, int(fps / 5))
            states = {rule["id"]: RuleState() for rule in rules}
            episodes = defaultdict(int)
            frame_no = 0
            while True:
                available, frame = capture.read()
                if not available:
                    break
                second = frame_no / fps
                frame_no += 1
                if (frame_no - 1) % sample_step:
                    continue
                result = model.track(frame, persist=True, classes=[0], tracker="bytetrack.yaml",
                                     imgsz=320, device="cpu", verbose=False)[0]
                height, width = frame.shape[:2]
                people = []
                if result.boxes is not None and result.boxes.id is not None:
                    for track, box, confidence in zip(result.boxes.id.tolist(),
                                                       result.boxes.xyxy.tolist(),
                                                       result.boxes.conf.tolist()):
                        left, _, right, bottom = box
                        people.append((int(track), (left + right) / (2 * width), bottom / height, confidence))
                for rule in rules:
                    hits = evaluate(rule, states[rule["id"]], people, second)
                    if not hits:
                        continue
                    image = result.plot(labels=False)
                    x1, y1, x2, y2 = rule["rectangulo"]
                    cv2.rectangle(image, (int(x1 * width), int(y1 * height)),
                                  (int(x2 * width), int(y2 * height)), (0, 215, 255), 2)
                    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    if not ok:
                        raise ValueError("No se pudo codificar la evidencia.")
                    for confidence in hits:
                        episodes[rule["id"]] += 1
                        emit(rule, episodes[rule["id"]], round(second, 3), confidence, encoded.tobytes())
            if frame_no == 0:
                raise ValueError("El MP4 no contiene fotogramas legibles.")
        finally:
            capture.release()
