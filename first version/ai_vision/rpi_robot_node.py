"""Noeud embarqué Raspberry Pi 4/5 unifiant vision YOLOv8n et Arbre de Décision.

Conçu pour le robot Depthinkers :
1. Acquisition caméra -> inférence YOLOv8n (NCNN / ONNX / PyTorch) + lissage 5/10 frames.
2. Lecture des capteurs (HTTP JSON ESP8266 `/data`, UART série Arduino, ou `--mock-sensors`).
3. Fusion en vecteur de 9 variables -> prédiction par l'Arbre de Décision `movement_tree.joblib`.
4. Couche matérielle/logicielle `SafetyOverride` garantissant le recul en cas de feu proche.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import cv2
import joblib
import numpy as np
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VISION_MODEL = ROOT / "ai_vision" / "weights" / "best_ncnn_640"
FALLBACK_VISION_PT = ROOT / "ai_vision" / "weights" / "best.pt"
DEFAULT_TREE_MODEL = ROOT / "ai_movement" / "models" / "movement_tree.joblib"

FEATURE_ORDER = [
    "dist_front_cm",
    "dist_left_cm",
    "dist_right_cm",
    "mq2_smoke_pct",
    "flame_ir",
    "temp_c",
    "yolo_smoke_conf",
    "yolo_fire_conf",
    "yolo_offset_x",
]

THRESHOLDS = {"smoke": 0.30, "fire": 0.35}


@dataclass
class SensorTelemetry:
    """Mesures instantanées issues de l'ESP8266 / Arduino."""

    dist_front_cm: float = 180.0
    dist_left_cm: float = 150.0
    dist_right_cm: float = 150.0
    mq2_smoke_pct: float = 18.0
    flame_ir: int = 0
    temp_c: float = 24.0


def apply_safety_override(
    predicted_action: str,
    telemetry: SensorTelemetry,
    yolo_fire_conf: float,
    yolo_confirmed: bool,
) -> tuple[str, bool, str]:
    """Garantit les réflexes de sécurité critiques par-dessus le modèle appris."""
    if telemetry.flame_ir == 1 and telemetry.dist_front_cm < 85.0:
        return "RETREAT_SAFE", True, "SafetyOverride: flamme IR proche (<85 cm)"
    if telemetry.temp_c >= 55.0:
        return "RETREAT_SAFE", True, "SafetyOverride: température critique (>=55 °C)"
    if telemetry.mq2_smoke_pct >= 75.0 and yolo_fire_conf >= THRESHOLDS["fire"]:
        return "RETREAT_SAFE", True, "SafetyOverride: fumée dense + flamme YOLO"
    if telemetry.dist_front_cm < 20.0 and predicted_action in {"PATROL_FORWARD", "APPROACH_SMOKE"}:
        fallback = "TURN_LEFT" if telemetry.dist_left_cm >= telemetry.dist_right_cm else "TURN_RIGHT"
        return fallback, True, "SafetyOverride: collision imminente (<20 cm)"
    if yolo_confirmed and predicted_action == "PATROL_FORWARD":
        return "STOP_ALERT", True, "SafetyOverride: alerte visuelle confirmée (>=5/10)"
    return predicted_action, False, ""


def read_sensors_http(url: str, timeout: float = 0.4) -> SensorTelemetry:
    """Interroge l'endpoint JSON `/data` exposé par `esp8266_smoke_flame.ino`."""
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return SensorTelemetry(
        dist_front_cm=float(data.get("dist_front_cm", 180.0)),
        dist_left_cm=float(data.get("dist_left_cm", 150.0)),
        dist_right_cm=float(data.get("dist_right_cm", 150.0)),
        mq2_smoke_pct=float(data.get("smoke_percent", 0.0)),
        flame_ir=1 if data.get("flame_detected", False) else 0,
        temp_c=float(data.get("temp_c", 25.0)),
    )


def parse_vision_frame(result, names: dict[int, str], width: int) -> tuple[float, float, float]:
    """Extrait (yolo_smoke_conf, yolo_fire_conf, yolo_offset_x) d'un résultat YOLO."""
    if result.boxes is None or len(result.boxes) == 0:
        return 0.0, 0.0, 0.0
    smoke_c, fire_c, best_score, best_ox = 0.0, 0.0, -1.0, 0.0
    for xyxy, conf, cls_id in zip(
        result.boxes.xyxy.tolist(),
        result.boxes.conf.tolist(),
        result.boxes.cls.int().tolist(),
    ):
        label = str(names.get(cls_id, cls_id)).lower()
        if conf < THRESHOLDS.get(label, 0.50):
            continue
        cx = 0.5 * (float(xyxy[0]) + float(xyxy[2]))
        ox = float(np.clip((cx / max(width, 1) - 0.5) * 2.0, -1.0, 1.0))
        if label == "smoke":
            smoke_c = max(smoke_c, float(conf))
        elif label == "fire":
            fire_c = max(fire_c, float(conf))
        prio = float(conf) + (0.25 if label == "fire" else 0.0)
        if prio > best_score:
            best_score = prio
            best_ox = ox
    return smoke_c, fire_c, best_ox


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Noeud embarqué Raspberry Pi - Robot Depthinkers")
    parser.add_argument("--vision-model", type=Path, default=DEFAULT_VISION_MODEL)
    parser.add_argument("--tree-model", type=Path, default=DEFAULT_TREE_MODEL)
    parser.add_argument("--source", default="0", help="Index caméra (0), vidéo ou flux RTSP")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--esp-url", default="http://192.168.4.1/data")
    parser.add_argument("--mock-sensors", action="store_true", help="Simule l'ESP8266 localement")
    parser.add_argument("--max-frames", type=int, default=0, help="0 = boucle infinie")
    parser.add_argument("--headless", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    vision_path = args.vision_model if args.vision_model.exists() else FALLBACK_VISION_PT
    if not vision_path.exists():
        raise FileNotFoundError(f"Modèle vision introuvable : {vision_path}")
    if not args.tree_model.exists():
        raise FileNotFoundError(f"Modèle arbre de décision introuvable : {args.tree_model}")

    yolo = YOLO(str(vision_path), task="detect")
    tree_bundle = joblib.load(args.tree_model)
    tree_clf = tree_bundle["model"] if isinstance(tree_bundle, dict) else tree_bundle

    source = int(args.source) if args.source.isdigit() else args.source
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise RuntimeError(f"Source vidéo inaccessible : {args.source}")

    history: deque[bool] = deque(maxlen=10)
    frame_idx = 0
    min_conf = min(THRESHOLDS.values())

    try:
        while args.max_frames == 0 or frame_idx < args.max_frames:
            ok, frame = cap.read()
            if not ok:
                break

            t0 = time.perf_counter()
            res = yolo.predict(frame, imgsz=args.imgsz, conf=min_conf, verbose=False)[0]
            smoke_c, fire_c, ox = parse_vision_frame(res, yolo.names, frame.shape[1])
            history.append((smoke_c >= THRESHOLDS["smoke"]) or (fire_c >= THRESHOLDS["fire"]))
            yolo_confirmed = sum(history) >= 5

            if args.mock_sensors:
                tel = SensorTelemetry(mq2_smoke_pct=62.0 if yolo_confirmed else 18.0)
            else:
                try:
                    tel = read_sensors_http(args.esp_url)
                except Exception:
                    tel = SensorTelemetry()

            x_vec = np.array(
                [[
                    tel.dist_front_cm,
                    tel.dist_left_cm,
                    tel.dist_right_cm,
                    tel.mq2_smoke_pct,
                    tel.flame_ir,
                    tel.temp_c,
                    smoke_c,
                    fire_c,
                    ox,
                ]],
                dtype=float,
            )
            raw_action = str(tree_clf.predict(x_vec)[0])
            action, overridden, reason = apply_safety_override(
                raw_action, tel, fire_c, yolo_confirmed
            )
            dt_ms = (time.perf_counter() - t0) * 1000.0

            print(
                f"[{frame_idx:04d}] action={action:14s} "
                f"(override={overridden}) | MQ2={tel.mq2_smoke_pct:4.1f}% "
                f"IR={tel.flame_ir} T={tel.temp_c:4.1f}C | "
                f"YOLO(S={smoke_c:.2f},F={fire_c:.2f},hits={sum(history)}/10) | {dt_ms:.1f} ms"
            )
            if reason:
                print(f"        -> {reason}")

            if not args.headless:
                cv2.imshow("Depthinkers RPi Node", frame)
                if (cv2.waitKey(1) & 0xFF) == ord("q"):
                    break
            frame_idx += 1
    finally:
        cap.release()
        if not args.headless:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
