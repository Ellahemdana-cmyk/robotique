"""Évaluation locale du prototype IA #1 (YOLOv8n) sur les images de référence.

Charge les poids `ai_vision/weights/best.pt`, effectue un warm-up puis mesure la
latence CPU (moyenne sur 3 passes) et les détections (seuils calibrés D-Fire :
smoke >= 0.30, fire >= 0.35) sur les 4 scènes de validation.
Génère :
- docs/figures/yolo_sample_<nom>.jpg (4 images annotées)
- docs/figures/yolo_prototype_grid.png (planche comparative 2x2)
- data/yolo_local_benchmark.json (métriques locales chiffrées)
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS_PT = ROOT / "ai_vision" / "weights" / "best.pt"
SAMPLES_DIR = ROOT / "ai_vision" / "samples"
FIGURES_DIR = ROOT / "docs" / "figures"
OUTPUT_JSON = ROOT / "data" / "yolo_local_benchmark.json"

THRESHOLDS = {"smoke": 0.30, "fire": 0.35}
SAMPLE_META = [
    ("fire_and_smoke.jpg", "Feu + Fumée (scène réelle)"),
    ("smoke.jpg", "Fumée précoce sans flamme"),
    ("no_fire.jpg", "Scène saine (aucun danger)"),
    ("sunset_glare.jpg", "Test faux positif (coucher de soleil)"),
]
COLOURS_BGR = {"smoke": (180, 180, 180), "fire": (30, 50, 235)}


def extract_detections(
    result,
    names: dict[int, str],
    img_width: int,
    thresholds: dict[str, float],
) -> tuple[list[dict], float, float, float]:
    """Filtre les détections selon les seuils calibrés et calcule offset_x."""
    boxes_out: list[dict] = []
    max_smoke = 0.0
    max_fire = 0.0
    best_score = -1.0
    best_offset_x = 0.0

    if result.boxes is None or len(result.boxes) == 0:
        return boxes_out, 0.0, 0.0, 0.0

    xyxy_list = result.boxes.xyxy.tolist()
    confs = result.boxes.conf.tolist()
    classes = result.boxes.cls.int().tolist()

    for xyxy, conf, cls_id in zip(xyxy_list, confs, classes):
        label = str(names.get(cls_id, cls_id)).lower()
        thr = thresholds.get(label, 0.50)
        if conf < thr:
            continue

        x1, y1, x2, y2 = [float(v) for v in xyxy]
        cx = 0.5 * (x1 + x2)
        offset_x = float(np.clip((cx / max(img_width, 1) - 0.5) * 2.0, -1.0, 1.0))

        boxes_out.append(
            {
                "label": label,
                "confidence": round(float(conf), 4),
                "bbox_xyxy": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                "offset_x": round(offset_x, 4),
            }
        )
        if label == "smoke":
            max_smoke = max(max_smoke, float(conf))
        elif label == "fire":
            max_fire = max(max_fire, float(conf))

        # Priorité au foyer feu, sinon score le plus élevé pour le centrage caméra
        priority_score = float(conf) + (0.25 if label == "fire" else 0.0)
        if priority_score > best_score:
            best_score = priority_score
            best_offset_x = offset_x

    return boxes_out, round(max_smoke, 4), round(max_fire, 4), round(best_offset_x, 4)


def annotate_image(
    img_bgr: np.ndarray,
    boxes: list[dict],
    latency_ms: float,
) -> np.ndarray:
    """Dessine les boîtes englobantes et le bandeau de statut sur l'image."""
    canvas = img_bgr.copy()
    h, w = canvas.shape[:2]

    for b in boxes:
        x1, y1, x2, y2 = [int(round(v)) for v in b["bbox_xyxy"]]
        label = b["label"]
        conf = b["confidence"]
        color = COLOURS_BGR.get(label, (0, 200, 255))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 3)

        tag = f"{label.upper()} {conf:.2f}"
        (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2)
        ty = max(y1, th + 10)
        cv2.rectangle(canvas, (x1, ty - th - 8), (x1 + tw + 10, ty + 2), color, -1)
        cv2.putText(
            canvas,
            tag,
            (x1 + 5, ty - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 255, 255),
            2,
        )

    status = "ALERTE" if boxes else "SAIN"
    status_color = (30, 50, 230) if boxes else (45, 160, 60)
    footer = f"{status} | {len(boxes)} det. | {latency_ms:.1f} ms"
    font_scale = max(0.55, w / 920.0)
    bar_h = max(32, int(round(h * 0.085)))
    thickness = 2 if w < 900 else 3
    cv2.rectangle(canvas, (0, h - bar_h), (w, h), (15, 23, 42), -1)
    cv2.putText(
        canvas,
        footer,
        (max(10, int(w * 0.018)), h - max(9, int(bar_h * 0.28))),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        status_color if not boxes else (120, 180, 255),
        thickness,
    )
    return canvas


def build_grid_figure(annotated_items: list[dict], out_path: Path) -> None:
    """Crée la planche 2x2 haute résolution des prédictions YOLOv8n."""
    fig, axes = plt.subplots(2, 2, figsize=(13.6, 9.6), dpi=180)
    fig.patch.set_facecolor("#F8FAFC")

    for ax, item in zip(axes.flat, annotated_items):
        rgb = cv2.cvtColor(item["annotated_bgr"], cv2.COLOR_BGR2RGB)
        ax.imshow(rgb)
        ax.set_xticks([])
        ax.set_yticks([])

        if item["detections"]:
            badge = f"ALERTE ({len(item['detections'])} boîte(s))"
            title_col = "#B91C1C"
        else:
            badge = "SAIN (0 fausse alerte)"
            title_col = "#15803D"

        ax.set_title(
            f"{item['title']}\n{badge} — smoke={item['yolo_smoke_conf']:.2f}, "
            f"fire={item['yolo_fire_conf']:.2f} | {item['latency_ms']:.1f} ms",
            fontsize=10.5,
            fontweight="bold",
            color=title_col,
            pad=10,
        )
        for spine in ax.spines.values():
            spine.set_edgecolor(title_col)
            spine.set_linewidth(2.2)

    fig.suptitle(
        "Prototype IA #1 : Détection Vision YOLOv8n (D-Fire) — Évaluation Locale CPU",
        fontsize=14,
        fontweight="bold",
        color="#0F172A",
        y=0.975,
    )
    fig.text(
        0.5,
        0.015,
        f"Seuils calibrés : smoke >= {THRESHOLDS['smoke']:.2f} | fire >= {THRESHOLDS['fire']:.2f} "
        f"| Poids : best.pt (PyTorch)",
        ha="center",
        fontsize=9.5,
        color="#475569",
    )
    fig.subplots_adjust(left=0.02, right=0.98, top=0.89, bottom=0.055, wspace=0.08, hspace=0.28)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def main() -> None:
    if not WEIGHTS_PT.exists():
        raise FileNotFoundError(f"Poids YOLOv8n introuvables : {WEIGHTS_PT}")

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    model = YOLO(str(WEIGHTS_PT), task="detect")
    min_conf = min(THRESHOLDS.values())

    # Warm-up CPU sur le premier échantillon
    first_img = cv2.imread(str(SAMPLES_DIR / SAMPLE_META[0][0]))
    if first_img is None:
        raise RuntimeError("Impossible de lire la première image de test.")
    _ = model.predict(first_img, imgsz=640, conf=min_conf, verbose=False)

    results_summary: list[dict] = []
    annotated_items: list[dict] = []

    for filename, title in SAMPLE_META:
        img_path = SAMPLES_DIR / filename
        img_bgr = cv2.imread(str(img_path))
        if img_bgr is None:
            raise FileNotFoundError(f"Image introuvable : {img_path}")

        timings_ms: list[float] = []
        last_res = None
        for _ in range(3):
            t0 = time.perf_counter()
            last_res = model.predict(img_bgr, imgsz=640, conf=min_conf, verbose=False)[0]
            timings_ms.append((time.perf_counter() - t0) * 1000.0)

        avg_ms = float(np.mean(timings_ms))
        boxes, smoke_conf, fire_conf, offset_x = extract_detections(
            last_res, model.names, img_bgr.shape[1], THRESHOLDS
        )
        annotated_bgr = annotate_image(img_bgr, boxes, avg_ms)

        sample_out = FIGURES_DIR / f"yolo_sample_{img_path.stem}.jpg"
        cv2.imwrite(str(sample_out), annotated_bgr)

        record = {
            "sample": filename,
            "title": title,
            "image_size": [int(img_bgr.shape[1]), int(img_bgr.shape[0])],
            "latency_ms": round(avg_ms, 2),
            "fps_cpu_est": round(1000.0 / max(avg_ms, 1e-3), 2),
            "num_detections": len(boxes),
            "yolo_smoke_conf": smoke_conf,
            "yolo_fire_conf": fire_conf,
            "yolo_offset_x": offset_x,
            "detections": boxes,
            "annotated_path": str(sample_out.relative_to(ROOT)).replace("\\", "/"),
        }
        results_summary.append(record)
        annotated_items.append(
            {
                "title": title,
                "annotated_bgr": annotated_bgr,
                "detections": boxes,
                "yolo_smoke_conf": smoke_conf,
                "yolo_fire_conf": fire_conf,
                "latency_ms": avg_ms,
            }
        )

    grid_path = FIGURES_DIR / "yolo_prototype_grid.png"
    build_grid_figure(annotated_items, grid_path)

    mean_latency = float(np.mean([r["latency_ms"] for r in results_summary]))
    payload = {
        "model_path": str(WEIGHTS_PT.relative_to(ROOT)).replace("\\", "/"),
        "imgsz": 640,
        "thresholds": THRESHOLDS,
        "runs_per_sample": 3,
        "mean_latency_ms": round(mean_latency, 2),
        "mean_fps_cpu": round(1000.0 / max(mean_latency, 1e-3), 2),
        "grid_figure": str(grid_path.relative_to(ROOT)).replace("\\", "/"),
        "samples": results_summary,
    }
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Benchmark YOLOv8n terminé : latence moyenne = {mean_latency:.1f} ms ({payload['mean_fps_cpu']:.1f} FPS)")
    for r in results_summary:
        print(
            f"  - {r['sample']:20s} | det={r['num_detections']} "
            f"| smoke={r['yolo_smoke_conf']:.2f} | fire={r['yolo_fire_conf']:.2f} "
            f"| {r['latency_ms']:.1f} ms"
        )


if __name__ == "__main__":
    main()
