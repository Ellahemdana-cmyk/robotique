"""Simulateur robotique 2D Physics-Informed v2 (Pygame) — Groupe Depthinkers.

Intègre les 5 modèles de lois physiques :
1. Diffusion-Advection 2D de Fick (Neumann sur murs) + Chimiotaxie (gradient ∇C).
2. Rayonnement thermique de Stefan-Boltzmann (q_rad kW/m²) + Loi de refroidissement de Newton.
3. Acoustique des ultrasons HC-SR04 (Loi de Laplace : c(T) = 331.3 + 0.606 * T).
4. Dynamique de Newton (m dv/dt = F - b*v, distance de freinage) + Champs de potentiels (1/d²).
5. Loi d'Ohm / modèle moteur DC & consommation énergie LiPo (SoC %, courant crête).

Inclut :
- 4 scénarios (`S1 Patrouille`, `S2 Fumée Fick`, `S3 Feu Stefan-B.`, `S4 Feu Caché ∇C`)
- Bascule temps réel `[P] Physique ON / OFF` et `[V] Vent ON / OFF`
- Caméra YOLOv8n + `+ Upload Photo (U)` + Glisser-Déposer + `Cam Tel (L)` DroidCam + `Cam 2D (C)`
- Pilotage manuel `8/2/4/6` (ou flèches) + `--record-scenarios`.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import math
import os
import sys
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

if "--record-scenarios" in sys.argv:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import cv2
import joblib
import numpy as np
import pygame
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from physics import (
    ElectromechanicalPowerModel,
    FickAdvectionDiffusion2D,
    NewtonDynamicsAndPotentialField,
    ThermalRadiationModel,
    UltrasonicAcousticsModel,
)

VISION_PT = ROOT / "ai_vision" / "weights" / "best.pt"
SAMPLES_DIR = ROOT / "ai_vision" / "samples"
TREE_V2_JOBLIB = ROOT / "ai_movement" / "models" / "movement_tree_v2.joblib"
FIGURES_DIR = ROOT / "docs" / "figures"
LOG_JSON = ROOT / "data" / "simulation_v2_scenarios_log.json"

WIN_W, WIN_H = 1280, 720
ARENA_RECT = pygame.Rect(16, 48, 814, 660)
HUD_RECT = pygame.Rect(844, 10, 422, 700)

CM_PER_PX = 0.65
MAX_SONAR_CM = 300.0
YOLO_THRESHOLDS = {"smoke": 0.30, "fire": 0.35}
CAM_W, CAM_H = 390, 140

ACTION_COLORS = {
    "PATROL_FORWARD": (34, 197, 94),
    "TURN_LEFT": (56, 189, 248),
    "TURN_RIGHT": (14, 165, 233),
    "APPROACH_SMOKE": (245, 158, 11),
    "STOP_ALERT": (239, 68, 68),
    "RETREAT_SAFE": (190, 18, 60),
}

ACTION_LABELS_FR = {
    "PATROL_FORWARD": "PATROUILLE (Voie libre)",
    "TURN_LEFT": "ROTATION GAUCHE (Évitement)",
    "TURN_RIGHT": "ROTATION DROITE (Évitement)",
    "APPROACH_SMOKE": "APPROCHE FUMÉE (Chimiotaxie grad C)",
    "STOP_ALERT": "ARRÊT + ALERTE CONFIRMÉE",
    "RETREAT_SAFE": "RECUL SÉCURITÉ (Radiatif / Critique)",
}


def build_warehouse_obstacles() -> list[pygame.Rect]:
    """Obstacles internes fixes de la pièce/entrepôt (identiques à la v1 pour comparaison A/B)."""
    ax, ay, _, _ = ARENA_RECT
    return [
        pygame.Rect(ax + 185, ay + 145, 22, 195),
        pygame.Rect(ax + 515, ay + 110, 150, 44),
        pygame.Rect(ax + 125, ay + 470, 130, 54),
        pygame.Rect(ax + 540, ay + 440, 74, 120),
    ]


def point_hits_wall(x: float, y: float, obstacles: list[pygame.Rect]) -> bool:
    if not ARENA_RECT.inflate(-6, -6).collidepoint(x, y):
        return True
    for obs in obstacles:
        if obs.collidepoint(x, y):
            return True
    return False


def segment_blocked(
    p1: tuple[float, float], p2: tuple[float, float], obstacles: list[pygame.Rect], steps: int = 24
) -> bool:
    x1, y1 = p1
    x2, y2 = p2
    for i in range(1, steps):
        t = i / steps
        px = x1 + (x2 - x1) * t
        py = y1 + (y2 - y1) * t
        for obs in obstacles:
            if obs.collidepoint(px, py):
                return True
    return False


def cast_sonar_ray(
    origin_x: float,
    origin_y: float,
    angle_rad: float,
    obstacles: list[pygame.Rect],
    max_cm: float = MAX_SONAR_CM,
) -> tuple[float, tuple[float, float]]:
    max_px = max_cm / CM_PER_PX
    step_px = 3.0
    dx = math.cos(angle_rad)
    dy = math.sin(angle_rad)
    dist_px = 14.0
    while dist_px < max_px:
        px = origin_x + dx * dist_px
        py = origin_y + dy * dist_px
        if point_hits_wall(px, py, obstacles):
            return min(max_cm, round(dist_px * CM_PER_PX, 1)), (px, py)
        dist_px += step_px
    return max_cm, (origin_x + dx * max_px, origin_y + dy * max_px)


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR),
        ("lpstrCustomFilter", wintypes.LPWSTR),
        ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD),
        ("lpstrFile", wintypes.LPWSTR),
        ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR),
        ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR),
        ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD),
        ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", ctypes.c_void_p),
        ("lpfnHook", ctypes.c_void_p),
        ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", ctypes.c_void_p),
        ("dwReserved", wintypes.DWORD),
        ("FlagsEx", wintypes.DWORD),
    ]


def _open_windows_image_dialog(hwnd: int = 0) -> str:
    buf = ctypes.create_unicode_buffer(4096)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = hwnd or 0
    ofn.lpstrFilter = (
        "Images (*.jpg;*.jpeg;*.png;*.bmp;*.webp)\0*.jpg;*.jpeg;*.png;*.bmp;*.webp\0"
        "Tous les fichiers (*.*)\0*.*\0\0"
    )
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = 4096
    ofn.lpstrInitialDir = str(SAMPLES_DIR)
    ofn.lpstrTitle = "Choisir une photo de feu ou fumée (YOLOv8n v2)"
    ofn.Flags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008
    if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
        return buf.value
    return ""


def _get_clipboard_text() -> str:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not user32.OpenClipboard(0):
        return ""
    try:
        handle = user32.GetClipboardData(13)
        if not handle:
            return ""
        kernel32.GlobalLock.restype = ctypes.c_void_p
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr).strip()
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def normalize_camera_source(raw: str) -> str | int:
    s = raw.strip()
    if not s:
        return 0
    if s.isdigit():
        return int(s)
    if Path(s).exists():
        return s
    if "://" not in s:
        s = f"http://{s}"
    parts = urlsplit(s)
    if parts.scheme in ("http", "https"):
        netloc = parts.netloc
        if netloc and ":" not in netloc:
            netloc = f"{netloc}:4747"
        path = parts.path if parts.path and parts.path != "/" else "/video"
        return urlunsplit((parts.scheme, netloc, path, parts.query, ""))
    return s


def _letterbox_rgb(img_bgr: np.ndarray, target_w: int = CAM_W, target_h: int = CAM_H) -> np.ndarray:
    h, w = img_bgr.shape[:2]
    scale = min(target_w / max(w, 1), target_h / max(h, 1))
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    resized = cv2.resize(img_bgr, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.full((target_h, target_w, 3), (15, 23, 42), dtype=np.uint8)
    x_off = (target_w - nw) // 2
    y_off = (target_h - nh) // 2
    canvas[y_off : y_off + nh, x_off : x_off + nw] = resized
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)


def _rgb_to_surface(rgb: np.ndarray) -> pygame.Surface:
    h, w = rgb.shape[:2]
    return pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB").copy()


def _make_status_surface(msg: str, color: tuple[int, int, int] = (203, 213, 225), w: int = CAM_W, h: int = CAM_H) -> pygame.Surface:
    surf = pygame.Surface((w, h))
    surf.fill((15, 23, 42))
    fnt = pygame.font.SysFont("segoeui", 13, bold=True)
    txt = fnt.render(msg[:48], True, color)
    surf.blit(txt, (w // 2 - txt.get_width() // 2, h // 2 - txt.get_height() // 2))
    return surf


class YoloVisionBridge:
    def __init__(self) -> None:
        self.model = YOLO(str(VISION_PT), task="detect")
        self._infer_lock = threading.Lock()
        self.samples = {
            "clear": cv2.imread(str(SAMPLES_DIR / "no_fire.jpg")),
            "smoke": cv2.imread(str(SAMPLES_DIR / "smoke.jpg")),
            "fire": cv2.imread(str(SAMPLES_DIR / "fire_and_smoke.jpg")),
        }
        self._cache: dict[str, dict] = {}
        _ = self.model.predict(self.samples["clear"], imgsz=640, conf=0.30, verbose=False)
        for key in ("clear", "smoke", "fire"):
            self.run_inference(key, force=True)

    def infer_image_bgr(
        self,
        img_bgr: np.ndarray,
        scene_key: str = "custom",
        source_name: str = "",
        make_surface: bool = True,
    ) -> dict:
        annotated = img_bgr.copy()
        min_conf = min(YOLO_THRESHOLDS.values())

        t_start = time.perf_counter()
        with self._infer_lock:
            res = self.model.predict(annotated, imgsz=640, conf=min_conf, verbose=False)[0]
        latency_ms = (time.perf_counter() - t_start) * 1000.0

        smoke_conf = 0.0
        fire_conf = 0.0
        best_score = -1.0
        best_ox = 0.0
        num_det = 0
        h, w = annotated.shape[:2]
        font_scale = max(0.65, w / 800.0)
        box_thick = max(2, int(round(w / 240.0)))

        if res.boxes is not None and len(res.boxes) > 0:
            for xyxy, conf, cls_id in zip(
                res.boxes.xyxy.tolist(),
                res.boxes.conf.tolist(),
                res.boxes.cls.int().tolist(),
            ):
                label = str(self.model.names.get(cls_id, cls_id)).lower()
                if conf < YOLO_THRESHOLDS.get(label, 0.50):
                    continue
                num_det += 1
                x1, y1, x2, y2 = [int(round(v)) for v in xyxy]
                color = (190, 190, 190) if label == "smoke" else (40, 60, 240)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, box_thick)
                cv2.putText(
                    annotated,
                    f"{label.upper()} {conf:.2f}",
                    (x1, max(y1 - 8, int(24 * font_scale))),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale,
                    color,
                    max(2, box_thick - 1),
                )
                cx = 0.5 * (x1 + x2)
                ox = float(np.clip((cx / max(w, 1) - 0.5) * 2.0, -1.0, 1.0))
                if label == "smoke":
                    smoke_conf = max(smoke_conf, float(conf))
                elif label == "fire":
                    fire_conf = max(fire_conf, float(conf))
                prio = float(conf) + (0.25 if label == "fire" else 0.0)
                if prio > best_score:
                    best_score = prio
                    best_ox = ox

        if fire_conf >= YOLO_THRESHOLDS["fire"] and smoke_conf >= YOLO_THRESHOLDS["smoke"]:
            verdict_text = "FEU + FUMÉE"
        elif fire_conf >= YOLO_THRESHOLDS["fire"]:
            verdict_text = "FEU DÉTECTÉ"
        elif smoke_conf >= YOLO_THRESHOLDS["smoke"]:
            verdict_text = "FUMÉE DÉTECTÉE"
        else:
            verdict_text = "SAIN (Aucun danger)"

        thumb_rgb = _letterbox_rgb(annotated, CAM_W, CAM_H)
        surf = _rgb_to_surface(thumb_rgb) if make_surface else None
        return {
            "scene_key": scene_key,
            "source_name": source_name,
            "thumb_rgb": thumb_rgb,
            "surface": surf,
            "smoke_conf": round(smoke_conf, 3),
            "fire_conf": round(fire_conf, 3),
            "offset_x": round(best_ox, 3),
            "latency_ms": round(latency_ms, 1),
            "num_detections": num_det,
            "verdict_text": verdict_text,
        }

    def run_inference(self, scene_key: str, force: bool = False) -> dict:
        if not force and scene_key in self._cache:
            return self._cache[scene_key]
        data = self.infer_image_bgr(self.samples[scene_key], scene_key=scene_key)
        self._cache[scene_key] = data
        return data


class LiveCameraWorker:
    def __init__(self, bridge: YoloVisionBridge) -> None:
        self.bridge = bridge
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self.source: str | int = ""
        self.source_label: str = ""
        self._connected = False
        self._error_msg = ""
        self._latest_res: dict | None = None
        self._seq = 0
        self._cached_surf_seq = -1
        self._cached_surf: pygame.Surface | None = None

    def start(self, raw_source: str) -> None:
        self.stop()
        self._stop_evt.clear()
        src = normalize_camera_source(raw_source)
        self.source = src
        self.source_label = f"Webcam {src}" if isinstance(src, int) else Path(str(src)).name if Path(str(src)).exists() else str(src)
        with self._lock:
            self._connected = False
            self._error_msg = ""
            self._latest_res = None
            self._seq = 0
            self._cached_surf_seq = -1
            self._cached_surf = None
        self._thread = threading.Thread(target=self._run, args=(src,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None
        with self._lock:
            self._connected = False

    def _run(self, src: str | int) -> None:
        is_file = isinstance(src, str) and Path(src).exists()
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            with self._lock:
                self._error_msg = f"Flux introuvable : {self.source_label}"
            return
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            fail_count = 0
            while not self._stop_evt.is_set():
                if not is_file:
                    cap.grab()
                ok, frame = cap.read()
                if not ok or frame is None:
                    if is_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    fail_count += 1
                    if fail_count >= 15:
                        with self._lock:
                            self._connected = False
                            self._error_msg = "Flux caméra interrompu"
                        break
                    time.sleep(0.08)
                    continue
                fail_count = 0
                res = self.bridge.infer_image_bgr(frame, scene_key="live", source_name=self.source_label, make_surface=False)
                with self._lock:
                    self._connected = True
                    self._error_msg = ""
                    self._latest_res = res
                    self._seq += 1
        finally:
            cap.release()

    def get_latest(self) -> tuple[dict | None, bool, str, int]:
        with self._lock:
            res = self._latest_res
            connected = self._connected
            err = self._error_msg
            seq = self._seq
        if res is not None:
            if seq != self._cached_surf_seq:
                self._cached_surf = _rgb_to_surface(res["thumb_rgb"])
                self._cached_surf_seq = seq
            out = dict(res)
            out["surface"] = self._cached_surf
            return out, connected, err, seq
        return None, connected, err, seq


class RobotSimulatorV2:
    """Moteur complet de simulation 2D v2 avec les 5 lois physiques."""

    def __init__(self, headless: bool = False, physics_enabled: bool = True) -> None:
        pygame.init()
        pygame.display.set_caption("Depthinkers v2 — Simulateur Physics-Informed (Fick · Stefan-B. · Laplace · Newton · Ohm)")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        self.clock = pygame.time.Clock()
        self.headless = headless

        self.font_title = pygame.font.SysFont("segoeui", 16, bold=True)
        self.font_h2 = pygame.font.SysFont("segoeui", 13, bold=True)
        self.font_body = pygame.font.SysFont("segoeui", 12)
        self.font_small = pygame.font.SysFont("segoeui", 11)
        self.font_mono = pygame.font.SysFont("consolas", 11, bold=True)

        self.obstacles = build_warehouse_obstacles()
        self.yolo_bridge = YoloVisionBridge()
        tree_bundle = joblib.load(TREE_V2_JOBLIB)
        self.tree_model = tree_bundle["model"] if isinstance(tree_bundle, dict) else tree_bundle

        # Instanciation des 5 modèles de lois physiques
        self.fick = FickAdvectionDiffusion2D(ARENA_RECT, self.obstacles)
        self.thermal = ThermalRadiationModel()
        self.acoustics = UltrasonicAcousticsModel()
        self.dynamics = NewtonDynamicsAndPotentialField()
        self.power = ElectromechanicalPowerModel()

        self.physics_enabled = bool(physics_enabled)
        self.wind_enabled = True
        self.manual_mode = False
        self.paused = False
        self.scenario_id = 1
        self.tick_count = 0

        self.custom_image_result: dict | None = None
        self.live_cam = LiveCameraWorker(self.yolo_bridge)
        self.live_cam_active = False
        self._last_live_seq = -1
        self.live_cam_status = ""
        self.url_modal_open = False
        self.url_input_text = "http://192.168.1.25:4747/video"
        self.ui_buttons: list[tuple[pygame.Rect, callable]] = []
        self.modal_buttons: list[tuple[pygame.Rect, callable]] = []

        self.load_scenario(1)

    def start_live_camera(self, source_str: str) -> None:
        self.custom_image_result = None
        self.vision_history.clear()
        self._last_live_seq = -1
        self.url_modal_open = False
        self.live_cam_active = True
        self.live_cam.start(source_str)
        print(f"[LIVE CAM] Connexion à : {self.live_cam.source}")
        self.telemetry = self.sense_environment()

    def stop_live_camera(self) -> None:
        if self.live_cam_active:
            self.live_cam.stop()
            self.live_cam_active = False
            self.live_cam_status = ""
            self.vision_history.clear()
            self.telemetry = self.sense_environment()

    def analyze_image_file(self, file_path: str | Path) -> dict:
        self.stop_live_camera()
        path = Path(file_path)
        raw = np.fromfile(str(path), dtype=np.uint8)
        img_bgr = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if img_bgr is None:
            raise ValueError(f"Impossible de lire l'image : {path}")
        res = self.yolo_bridge.infer_image_bgr(img_bgr, scene_key="custom", source_name=path.name)
        self.custom_image_result = res
        self.vision_history.clear()
        for _ in range(10):
            self.vision_history.append(
                (res["smoke_conf"] >= YOLO_THRESHOLDS["smoke"]) or (res["fire_conf"] >= YOLO_THRESHOLDS["fire"])
            )
        print(f"[UPLOAD PHOTO v2] {path.name} -> {res['verdict_text']} (S={res['smoke_conf']:.2f}, F={res['fire_conf']:.2f})")
        self.telemetry = self.sense_environment()
        return res

    def upload_custom_photo(self) -> None:
        hwnd = 0
        try:
            hwnd = pygame.display.get_wm_info().get("window", 0)
        except Exception:
            hwnd = 0
        chosen = _open_windows_image_dialog(hwnd=hwnd)
        if chosen:
            try:
                self.analyze_image_file(chosen)
            except Exception as exc:
                print(f"Erreur lecture image : {exc}")

    def clear_custom_photo(self) -> None:
        changed = self.custom_image_result is not None or self.live_cam_active
        self.stop_live_camera()
        if self.custom_image_result is not None:
            self.custom_image_result = None
            self.vision_history.clear()
        if changed:
            self.telemetry = self.sense_environment()

    def toggle_physics(self) -> None:
        self.physics_enabled = not self.physics_enabled
        self.telemetry = self.sense_environment()

    def toggle_wind(self) -> None:
        self.wind_enabled = not self.wind_enabled
        self.fick.set_wind(0.06, 0.015, enabled=self.wind_enabled)
        if self.smoke_source is not None:
            self.fick.reset()
            self.fick.set_source(self.smoke_source, strength=1.0)
            self.fick.prewarm(steps=120, dt_s=0.35)
        self.telemetry = self.sense_environment()

    def load_scenario(self, scenario_id: int) -> None:
        self.scenario_id = scenario_id
        self.tick_count = 0
        self.trail: deque[tuple[float, float]] = deque(maxlen=220)
        self.stop_live_camera()
        self.custom_image_result = None
        self.vision_history: deque[bool] = deque(maxlen=10)
        self.override_reason = ""
        self.last_action = "PATROL_FORWARD"
        self.turn_commit_frames = 0
        self.turn_commit_dir = "TURN_LEFT"

        # État dynamique Newton & thermique
        self.vel_mps = 0.0
        self.omega_rps = 0.0
        self.chassis_temp_c = 23.5
        self.prev_mq2_pct = 12.0
        self.ema_dcdt = 0.0
        self.wall_contacts = 0
        self.max_chassis_temp_c = 23.5
        self.power.reset()

        ax, ay, _, _ = ARENA_RECT
        self.fick.reset()
        self.fick.set_wind(0.06, 0.015, enabled=self.wind_enabled)

        if scenario_id == 1:
            # S1 : Patrouille & évitement fluide Newton + Champs de potentiels
            self.robot_x = ax + 310.0
            self.robot_y = ay + 255.0
            self.robot_angle = -0.22
            self.smoke_source: tuple[float, float] | None = None
            self.smoke_radius = 0.0
            self.fire_source: tuple[float, float] | None = None
            self.fick.set_source(None)
            self.scenario_name = "S1 : Patrouille (Newton + Potentiels)"
        elif scenario_id == 2:
            # S2 : Fumée Fick + Chimiotaxie ∇C + YOLOv8n
            self.robot_x = ax + 245.0
            self.robot_y = ay + 345.0
            self.robot_angle = -0.05
            self.smoke_source = (ax + 455.0, ay + 330.0)
            self.smoke_radius = 235.0
            self.fire_source = None
            self.fick.set_source(self.smoke_source, strength=1.0)
            self.fick.prewarm(steps=140, dt_s=0.35)
            self.scenario_name = "S2 : Fumée (Loi de Fick 2D + YOLOv8n)"
        elif scenario_id == 3:
            # S3 : Feu critique -> Stefan-Boltzmann (r_crit=0.75m) + Laplace (ultrasons corrigés)
            self.robot_x = ax + 392.0
            self.robot_y = ay + 335.0
            self.robot_angle = 0.0
            self.smoke_source = (ax + 485.0, ay + 335.0)
            self.smoke_radius = 250.0
            self.fire_source = (ax + 485.0, ay + 335.0)
            self.fick.set_source(self.smoke_source, strength=1.0)
            self.fick.prewarm(steps=140, dt_s=0.35)
            self.scenario_name = "S3 : Feu (Stefan-B. + Laplace)"
        else:
            # S4 : Feu CACHÉ derrière la cloison centrale -> seule la chimiotaxie Fick grad(C) contourne la cloison
            self.robot_x = ax + 270.0
            self.robot_y = ay + 195.0
            self.robot_angle = 0.05  # Le robot regarde à droite (dos à la cloison et au foyer caché)
            self.smoke_source = (ax + 115.0, ay + 215.0)
            self.smoke_radius = 240.0
            self.fire_source = (ax + 115.0, ay + 215.0)
            self.fick.set_source(self.smoke_source, strength=1.0)
            self.fick.prewarm(steps=175, dt_s=0.35)
            self.scenario_name = "S4 : Foyer Caché (Fick grad C)"

        self.prev_mq2_pct = self._raw_mq2_gaussian_fallback() if not self.physics_enabled else self.fick.sample_concentration(self.robot_x, self.robot_y, 0)
        self.telemetry = self.sense_environment()

    def _raw_mq2_gaussian_fallback(self) -> float:
        mq2 = 12.0 + 1.5 * math.sin(self.tick_count * 0.08)
        if self.smoke_source is not None:
            sx, sy = self.smoke_source
            dist_s = math.hypot(self.robot_x - sx, self.robot_y - sy)
            atten = 0.35 if segment_blocked((self.robot_x, self.robot_y), (sx, sy), self.obstacles) else 1.0
            plume = 82.0 * math.exp(-((dist_s / max(self.smoke_radius * 0.68, 1.0)) ** 2)) * atten
            mq2 = max(mq2, 14.0 + plume)
        return float(np.clip(mq2, 0.0, 99.0))

    def sense_environment(self) -> dict:
        # 1. Distances physiques exactes (raycasting HC-SR04) + température réelle de l'air devant le feu
        d_front_true, pt_front = cast_sonar_ray(self.robot_x, self.robot_y, self.robot_angle, self.obstacles)
        d_left_true, pt_left = cast_sonar_ray(self.robot_x, self.robot_y, self.robot_angle - math.radians(42), self.obstacles)
        d_right_true, pt_right = cast_sonar_ray(self.robot_x, self.robot_y, self.robot_angle + math.radians(42), self.obstacles)

        # Flux radiatif réel de Stefan-Boltzmann et température réelle du châssis/air (toujours évalués en vérité terrain physique)
        if self.fire_source is not None:
            fx, fy = self.fire_source
            dist_fire_m = math.hypot(self.robot_x - fx, self.robot_y - fy) * CM_PER_PX / 100.0
            los_fire = not segment_blocked((self.robot_x, self.robot_y), (fx, fy), self.obstacles)
        else:
            dist_fire_m = None
            los_fire = False

        true_q_rad = self.thermal.radiative_flux_kw_m2(dist_fire_m, los_fire)
        # L'air sur le trajet acoustique devant le feu peut chauffer (max ~82 °C très près)
        air_path_temp_c = 23.5 + true_q_rad * 26.0
        if dist_fire_m is not None and los_fire and dist_fire_m < 1.25:
            air_path_temp_c = max(air_path_temp_c, 68.0 - 22.0 * dist_fire_m)
        air_path_temp_c = float(np.clip(air_path_temp_c, 20.0, 95.0))

        # Biais HC-SR04 natif à la température de l'air (Loi de Laplace)
        d_front_naive = self.acoustics.simulate_naive_reading(d_front_true, air_path_temp_c)
        d_left_naive = self.acoustics.simulate_naive_reading(d_left_true, air_path_temp_c)
        d_right_naive = self.acoustics.simulate_naive_reading(d_right_true, air_path_temp_c)

        # 2. Fumée MQ-2 & Gradient de Fick
        if self.physics_enabled:
            mq2_pct = self.fick.sample_concentration(self.robot_x, self.robot_y, self.tick_count)
            gx, gy, grad_mag = self.fick.sample_gradient(self.robot_x, self.robot_y)
            d_front = self.acoustics.compensate_reading(d_front_naive, air_path_temp_c)
            d_left = self.acoustics.compensate_reading(d_left_naive, air_path_temp_c)
            d_right = self.acoustics.compensate_reading(d_right_naive, air_path_temp_c)
            c_sound = self.acoustics.speed_of_sound(air_path_temp_c)
            sonar_bias_cm = abs(d_front - d_front_true)
            q_rad_used = true_q_rad
        else:
            mq2_pct = self._raw_mq2_gaussian_fallback()
            gx, gy, grad_mag = 0.0, 0.0, 0.0
            d_front, d_left, d_right = d_front_naive, d_left_naive, d_right_naive
            c_sound = self.acoustics.speed_of_sound(20.0)
            sonar_bias_cm = abs(d_front_naive - d_front_true)
            q_rad_used = 0.0

        mq2_adc = int(round((mq2_pct / 100.0) * 1023.0))

        # Flamme IR KY-026 (lobe optique directionnel ±30°, ligne de vue dégagée sous 215 px)
        flame_ir = 0
        if self.fire_source is not None and los_fire:
            fx, fy = self.fire_source
            dist_f_px = math.hypot(self.robot_x - fx, self.robot_y - fy)
            ang_f = math.atan2(fy - self.robot_y, fx - self.robot_x)
            diff_f = abs((ang_f - self.robot_angle + math.pi) % (2 * math.pi) - math.pi)
            if dist_f_px <= 215.0 and diff_f <= math.radians(30):
                flame_ir = 1

        # 3. Caméra YOLOv8n (Live Tel / Photo / Cam 2D)
        if self.live_cam_active:
            live_res, _, live_err, seq = self.live_cam.get_latest()
            scene_key = "live"
            if live_res is not None:
                yolo_out = live_res
                yolo_smoke, yolo_fire, yolo_ox = live_res["smoke_conf"], live_res["fire_conf"], live_res["offset_x"]
                self.live_cam_status = live_res["verdict_text"]
                if seq != self._last_live_seq:
                    self._last_live_seq = seq
                    self.vision_history.append((yolo_smoke >= YOLO_THRESHOLDS["smoke"]) or (yolo_fire >= YOLO_THRESHOLDS["fire"]))
            else:
                msg = live_err if live_err else f"Connexion à {self.live_cam.source_label}..."
                col = (248, 113, 113) if live_err else (250, 204, 21)
                self.live_cam_status = live_err if live_err else "Connexion..."
                yolo_out = {
                    "surface": _make_status_surface(msg, color=col),
                    "smoke_conf": 0.0,
                    "fire_conf": 0.0,
                    "offset_x": 0.0,
                    "latency_ms": 0.0,
                    "verdict_text": self.live_cam_status,
                }
                yolo_smoke, yolo_fire, yolo_ox = 0.0, 0.0, 0.0
        elif self.custom_image_result is not None:
            yolo_out = self.custom_image_result
            scene_key = "custom"
            yolo_smoke, yolo_fire, yolo_ox = yolo_out["smoke_conf"], yolo_out["fire_conf"], yolo_out["offset_x"]
            self.vision_history.append((yolo_smoke >= YOLO_THRESHOLDS["smoke"]) or (yolo_fire >= YOLO_THRESHOLDS["fire"]))
        else:
            scene_key = "clear"
            cam_ox = 0.0

            def in_cam(target: tuple[float, float] | None, max_r: float) -> tuple[bool, float]:
                if target is None:
                    return False, 0.0
                tx, ty = target
                if math.hypot(tx - self.robot_x, ty - self.robot_y) > max_r:
                    return False, 0.0
                if segment_blocked((self.robot_x, self.robot_y), target, self.obstacles):
                    return False, 0.0
                ang = math.atan2(ty - self.robot_y, tx - self.robot_x)
                diff = (ang - self.robot_angle + math.pi) % (2 * math.pi) - math.pi
                if abs(diff) <= math.radians(36):
                    return True, float(np.clip(diff / math.radians(36), -1.0, 1.0))
                return False, 0.0

            see_f, ox_f = in_cam(self.fire_source, 275.0)
            see_s, ox_s = in_cam(self.smoke_source, 295.0)
            if see_f:
                scene_key, cam_ox = "fire", ox_f
            elif see_s:
                scene_key, cam_ox = "smoke", ox_s
            yolo_out = self.yolo_bridge.run_inference(scene_key)
            yolo_smoke, yolo_fire = yolo_out["smoke_conf"], yolo_out["fire_conf"]
            yolo_ox = cam_ox if scene_key != "clear" else 0.0
            self.vision_history.append((yolo_smoke >= YOLO_THRESHOLDS["smoke"]) or (yolo_fire >= YOLO_THRESHOLDS["fire"]))

        yolo_confirmed = sum(self.vision_history) >= 5

        # 4. Arbre de Décision Physics-Informed (12 variables)
        temp_c = self.chassis_temp_c
        x_vec = np.array(
            [[d_front, d_left, d_right, mq2_pct, flame_ir, temp_c, yolo_smoke, yolo_fire, yolo_ox, grad_mag, self.ema_dcdt, q_rad_used]],
            dtype=float,
        )
        tree_action = str(self.tree_model.predict(x_vec)[0])

        # 5. Bouclier Physique & Sécurité déterministe
        dist_fire_cm = dist_fire_m * 100.0 if dist_fire_m is not None else 999.0
        final_action = tree_action
        override_reason = ""
        if self.physics_enabled and q_rad_used >= self.thermal.q_crit_kw_m2:
            final_action = "RETREAT_SAFE"
            override_reason = f"Stefan-Boltzmann : q_rad={q_rad_used:.2f} kW/m² >= 1.20"
        elif flame_ir == 1 and min(d_front, dist_fire_cm) < 85.0:
            final_action = "RETREAT_SAFE"
            if tree_action != "RETREAT_SAFE":
                override_reason = "SafetyOverride : flamme IR proche (<85 cm)"
        elif temp_c >= 55.0:
            final_action = "RETREAT_SAFE"
            if tree_action != "RETREAT_SAFE":
                override_reason = "SafetyOverride : T châssis >= 55 °C"
        elif d_front < (24.0 + (self.dynamics.braking_distance_cm(abs(self.vel_mps)) if self.physics_enabled else 0.0)) and final_action in {"PATROL_FORWARD", "APPROACH_SMOKE"}:
            final_action = "TURN_LEFT" if d_left >= d_right else "TURN_RIGHT"
            override_reason = "Freinage physique : distance < d_frein + marge"

        if self.turn_commit_frames > 0 and final_action in {"TURN_LEFT", "TURN_RIGHT"}:
            final_action = self.turn_commit_dir
            self.turn_commit_frames -= 1
        elif final_action in {"TURN_LEFT", "TURN_RIGHT"}:
            self.turn_commit_dir = final_action
            self.turn_commit_frames = 12

        alarm_active = (
            (mq2_pct >= 54.0)
            or (flame_ir == 1)
            or yolo_confirmed
            or (q_rad_used >= self.thermal.q_crit_kw_m2)
            or (final_action in {"STOP_ALERT", "RETREAT_SAFE"})
        )

        # Champs de potentiels pour visualisation & guidage
        fire_vec = (self.fire_source[0] - self.robot_x, self.fire_source[1] - self.robot_y) if (self.fire_source is not None and los_fire) else None
        if self.physics_enabled:
            vt, wt, fvec = self.dynamics.potential_field_guidance(
                d_left, d_front, d_right, self.robot_angle, (gx, gy), q_rad_used, fire_vec, final_action, self.tick_count
            )
        else:
            vt, wt, fvec = 0.0, 0.0, (0.0, 0.0)

        t_eq = self.thermal.equilibrium_temp_c(mq2_pct, true_q_rad)
        t_overheat = self.thermal.time_to_overheat_s(temp_c, t_eq, 55.0)
        b_dist_cm = self.dynamics.braking_distance_cm(abs(self.vel_mps)) if self.physics_enabled else 0.0
        r_crit_m = self.thermal.critical_distance_m()

        self.override_reason = override_reason
        self.last_action = final_action

        return {
            "dist_front_cm": round(d_front, 1),
            "dist_left_cm": round(d_left, 1),
            "dist_right_cm": round(d_right, 1),
            "dist_front_true_cm": round(d_front_true, 1),
            "sonar_bias_cm": round(sonar_bias_cm, 2),
            "sound_speed_mps": round(c_sound, 1),
            "air_temp_c": round(air_path_temp_c, 1),
            "sonar_pts": (pt_left, pt_front, pt_right),
            "mq2_smoke_pct": round(mq2_pct, 1),
            "mq2_adc": mq2_adc,
            "grad_xy": (round(gx, 2), round(gy, 2)),
            "grad_mag": round(grad_mag, 2),
            "dcdt": round(self.ema_dcdt, 2),
            "flame_ir": flame_ir,
            "temp_c": round(temp_c, 1),
            "q_rad_kw_m2": round(true_q_rad, 2),
            "r_crit_m": round(r_crit_m, 2),
            "time_overheat_s": round(t_overheat, 1) if math.isfinite(t_overheat) else 999.0,
            "vel_mps": round(self.vel_mps, 2),
            "braking_cm": round(b_dist_cm, 2),
            "pot_force": (round(fvec[0], 3), round(fvec[1], 3)),
            "v_target": round(vt, 3),
            "w_target": round(wt, 3),
            "scene_key": scene_key,
            "yolo_surface": yolo_out["surface"],
            "yolo_smoke_conf": yolo_smoke,
            "yolo_fire_conf": yolo_fire,
            "yolo_offset_x": round(yolo_ox, 2),
            "yolo_latency_ms": yolo_out["latency_ms"],
            "yolo_hits": sum(self.vision_history),
            "yolo_window": len(self.vision_history),
            "yolo_confirmed": yolo_confirmed,
            "tree_action": tree_action,
            "final_action": final_action,
            "override_reason": override_reason,
            "alarm_active": alarm_active,
            "power": {
                "energy_mwh": round(self.power.energy_wh * 1000.0, 2),
                "soc_pct": round(100.0 * (1.0 - self.power.energy_wh / self.power.total_wh), 2),
                "peak_current_a": round(self.power.peak_current_a, 2),
            },
        }

    def step_physics(self, keys: pygame.key.ScancodeWrapper | None = None) -> None:
        if self.paused:
            return
        dt_sim = 0.08
        self.tick_count += 1
        self.fick.step(dt_s=0.14, n_sub=2)

        tel = self.sense_environment()
        # Mise à jour dC/dt lissée
        inst_dcdt = (tel["mq2_smoke_pct"] - self.prev_mq2_pct) / max(dt_sim, 1e-3)
        self.ema_dcdt = 0.35 * inst_dcdt + 0.65 * self.ema_dcdt
        self.prev_mq2_pct = tel["mq2_smoke_pct"]

        # Mise à jour thermique réelle du châssis (Newton cooling ODE sur vérité q_rad)
        self.chassis_temp_c = self.thermal.step_chassis_temp(
            self.chassis_temp_c, tel["mq2_smoke_pct"], tel["q_rad_kw_m2"], dt_s=0.12
        )
        self.max_chassis_temp_c = max(self.max_chassis_temp_c, self.chassis_temp_c)

        if self.manual_mode and keys is not None:
            v_tgt, w_tgt = 0.0, 0.0
            if keys[pygame.K_UP] or keys[pygame.K_KP8] or keys[pygame.K_8]:
                v_tgt = 0.42
            elif keys[pygame.K_DOWN] or keys[pygame.K_KP2] or keys[pygame.K_2]:
                v_tgt = -0.32
            if keys[pygame.K_LEFT] or keys[pygame.K_KP4] or keys[pygame.K_4]:
                w_tgt = -2.2
            elif keys[pygame.K_RIGHT] or keys[pygame.K_KP6] or keys[pygame.K_6]:
                w_tgt = 2.2
            self.vel_mps, self.omega_rps, f_mot, acc = self.dynamics.step_dynamics(self.vel_mps, self.omega_rps, v_tgt, w_tgt, dt_s=dt_sim)
        elif self.physics_enabled:
            v_tgt, w_tgt = tel["v_target"], tel["w_target"]
            self.vel_mps, self.omega_rps, f_mot, acc = self.dynamics.step_dynamics(self.vel_mps, self.omega_rps, v_tgt, w_tgt, dt_s=dt_sim)
        else:
            # Mode v1 naïf : sauts brusques de vitesse cinématique (provoque appels de courant et chocs)
            act = tel["final_action"]
            px_to_mps = CM_PER_PX / 100.0 / dt_sim
            old_v = self.vel_mps
            if act == "PATROL_FORWARD":
                new_v, new_w = 2.2 * px_to_mps, (0.008 * math.sin(self.tick_count * 0.03)) / dt_sim
            elif act == "TURN_LEFT":
                new_v, new_w = (-0.8 * px_to_mps if tel["dist_front_cm"] < 20.0 else 0.0), -0.095 / dt_sim
            elif act == "TURN_RIGHT":
                new_v, new_w = (-0.8 * px_to_mps if tel["dist_front_cm"] < 20.0 else 0.0), 0.095 / dt_sim
            elif act == "APPROACH_SMOKE":
                new_v, new_w = 1.55 * px_to_mps, (0.05 * tel["yolo_offset_x"]) / dt_sim
            elif act == "STOP_ALERT":
                new_v, new_w = 0.0, 0.0
            else:
                new_v, new_w = -1.9 * px_to_mps, 0.015 / dt_sim
            acc = (new_v - old_v) / dt_sim
            f_mot = float(np.clip(self.dynamics.mass_kg * acc + self.dynamics.b_v * new_v, -self.dynamics.f_max * 1.4, self.dynamics.f_max * 1.4))
            self.vel_mps, self.omega_rps = new_v, new_w

        # Bilan énergie moteur & SoC batterie
        p_stats = self.power.step(f_mot, self.vel_mps, acc, dt_s=dt_sim)

        # Intégration pose en pixels (1 m = 100 / CM_PER_PX px)
        px_per_m = 100.0 / CM_PER_PX
        self.robot_angle = (self.robot_angle + self.omega_rps * dt_sim) % (2 * math.pi)
        step_px = self.vel_mps * px_per_m * dt_sim
        nx = self.robot_x + math.cos(self.robot_angle) * step_px
        ny = self.robot_y + math.sin(self.robot_angle) * step_px

        def _collides(px: float, py: float) -> bool:
            for a in np.linspace(0, 2 * math.pi, 8, endpoint=False):
                if point_hits_wall(px + 15 * math.cos(a), py + 15 * math.sin(a), self.obstacles):
                    return True
            return False

        if not _collides(nx, ny):
            self.robot_x, self.robot_y = nx, ny
        else:
            self.wall_contacts += 1
            self.vel_mps *= -0.25
            bx = self.robot_x - math.cos(self.robot_angle) * 2.5
            by = self.robot_y - math.sin(self.robot_angle) * 2.5
            if not _collides(bx, by):
                self.robot_x, self.robot_y = bx, by
            turn_step = math.copysign(0.14, self.omega_rps) if abs(self.omega_rps) > 0.1 else (-0.14 if tel["dist_left_cm"] >= tel["dist_right_cm"] else 0.14)
            self.robot_angle = (self.robot_angle + turn_step) % (2 * math.pi)

        if self.tick_count % 3 == 0:
            self.trail.append((self.robot_x, self.robot_y))

        self.telemetry = self.sense_environment()
        self.telemetry["power"] = p_stats

    def draw_arena(self) -> None:
        self.screen.fill((11, 18, 32))

        title_surf = self.font_title.render(f"DEPTHINKERS v2 — {self.scenario_name}", True, (241, 245, 249))
        self.screen.blit(title_surf, (16, 13))

        phys_tag = "PHYSIQUE v2 : ON" if self.physics_enabled else "MODE v1 NAÏF (OFF)"
        phys_col = (22, 163, 74) if self.physics_enabled else (217, 119, 6)
        phys_pill = pygame.Rect(ARENA_RECT.right - 332, 11, 134, 26)
        pygame.draw.rect(self.screen, phys_col, phys_pill, border_radius=6)
        ptxt = self.font_small.render(phys_tag, True, (255, 255, 255))
        self.screen.blit(ptxt, (phys_pill.centerx - ptxt.get_width() // 2, phys_pill.centery - ptxt.get_height() // 2))

        mode_tag = "MANUEL (8/2/4/6)" if self.manual_mode else "AUTONOME (Arbre v2)"
        mode_col = (250, 204, 21) if self.manual_mode else (52, 211, 153)
        mode_surf = self.font_h2.render(mode_tag, True, mode_col)
        self.screen.blit(mode_surf, (ARENA_RECT.right - mode_surf.get_width(), 15))

        pygame.draw.rect(self.screen, (20, 30, 48), ARENA_RECT, border_radius=8)
        for gx in range(ARENA_RECT.left + 40, ARENA_RECT.right, 45):
            pygame.draw.line(self.screen, (29, 42, 66), (gx, ARENA_RECT.top), (gx, ARENA_RECT.bottom), 1)
        for gy in range(ARENA_RECT.top + 40, ARENA_RECT.bottom, 45):
            pygame.draw.line(self.screen, (29, 42, 66), (ARENA_RECT.left, gy), (ARENA_RECT.right, gy), 1)
        pygame.draw.rect(self.screen, (71, 85, 105), ARENA_RECT, width=3, border_radius=8)

        # Champ de diffusion de Fick 2D (contourne les murs)
        if self.smoke_source is not None:
            if self.physics_enabled:
                self.screen.blit(self.fick.render_surface(), ARENA_RECT.topleft)
            else:
                sx, sy = int(self.smoke_source[0]), int(self.smoke_source[1])
                smoke_layer = pygame.Surface((ARENA_RECT.width, ARENA_RECT.height), pygame.SRCALPHA)
                lx, ly = sx - ARENA_RECT.left, sy - ARENA_RECT.top
                for frac, alpha in [(1.0, 34), (0.76, 56), (0.52, 85), (0.30, 120)]:
                    pygame.draw.circle(smoke_layer, (148, 163, 184, alpha), (lx, ly), int(self.smoke_radius * frac))
                self.screen.blit(smoke_layer, ARENA_RECT.topleft)

            sx, sy = int(self.smoke_source[0]), int(self.smoke_source[1])
            lbl = self.font_small.render("SOURCE FUMÉE (Fick)" if self.physics_enabled else "SOURCE FUMÉE", True, (226, 232, 240))
            self.screen.blit(lbl, (sx - lbl.get_width() // 2, max(ARENA_RECT.top + 6, sy - 26)))

        # Indicateur vent discret en haut gauche de l'arène
        if self.physics_enabled and self.wind_enabled:
            wx, wy = ARENA_RECT.left + 16, ARENA_RECT.top + 14
            pygame.draw.line(self.screen, (148, 163, 184), (wx, wy), (wx + 28, wy + 7), 2)
            pygame.draw.circle(self.screen, (56, 189, 248), (wx + 28, wy + 7), 3)
            self.screen.blit(self.font_small.render("Vent advection (0.06 m/s)", True, (148, 163, 184)), (wx + 36, wy - 7))

        # Source feu + cercle critique de Stefan-Boltzmann (r_crit)
        if self.fire_source is not None:
            fx, fy = int(self.fire_source[0]), int(self.fire_source[1])
            pulse = 4 * math.sin(self.tick_count * 0.25)
            fire_layer = pygame.Surface((ARENA_RECT.width, ARENA_RECT.height), pygame.SRCALPHA)
            lx, ly = fx - ARENA_RECT.left, fy - ARENA_RECT.top
            r_crit_px = int((self.telemetry["r_crit_m"] * 100.0) / CM_PER_PX)
            pygame.draw.circle(fire_layer, (239, 68, 68, 65), (lx, ly), int(80 + pulse))
            pygame.draw.circle(fire_layer, (249, 115, 22, 175), (lx, ly), int(25 + pulse * 0.5))
            pygame.draw.circle(fire_layer, (253, 224, 71, 235), (lx, ly), 12)
            # Anneau critique Stefan-Boltzmann q_rad >= 1.2 kW/m²
            if self.physics_enabled:
                pygame.draw.circle(fire_layer, (248, 113, 113, 175), (lx, ly), r_crit_px, width=2)
            self.screen.blit(fire_layer, ARENA_RECT.topleft)
            flbl = self.font_small.render(
                f"FOYER FEU (r_crit={self.telemetry['r_crit_m']:.2f}m)" if self.physics_enabled else "FOYER FEU (IR)",
                True,
                (254, 202, 202),
            )
            self.screen.blit(flbl, (fx - flbl.get_width() // 2, fy + 26))

        for obs in self.obstacles:
            pygame.draw.rect(self.screen, (51, 65, 85), obs, border_radius=4)
            pygame.draw.rect(self.screen, (100, 116, 139), obs, width=2, border_radius=4)

        if len(self.trail) >= 2:
            pygame.draw.lines(self.screen, (56, 189, 248), False, [(int(x), int(y)) for x, y in self.trail], 2)

        cone_layer = pygame.Surface((ARENA_RECT.width, ARENA_RECT.height), pygame.SRCALPHA)
        rx_l = self.robot_x - ARENA_RECT.left
        ry_l = self.robot_y - ARENA_RECT.top
        cone_pts = [(rx_l, ry_l)]
        for ang_deg in range(-32, 33, 4):
            a = self.robot_angle + math.radians(ang_deg)
            cone_pts.append((rx_l + math.cos(a) * 260, ry_l + math.sin(a) * 260))
        cone_col = (248, 113, 113, 45) if self.telemetry["scene_key"] != "clear" else (56, 189, 248, 32)
        pygame.draw.polygon(cone_layer, cone_col, cone_pts)
        self.screen.blit(cone_layer, ARENA_RECT.topleft)

        pt_left, pt_front, pt_right = self.telemetry["sonar_pts"]
        for pt, d_cm in [
            (pt_left, self.telemetry["dist_left_cm"]),
            (pt_front, self.telemetry["dist_front_cm"]),
            (pt_right, self.telemetry["dist_right_cm"]),
        ]:
            beam_col = (248, 113, 113) if d_cm < 35.0 else (16, 185, 129)
            pygame.draw.line(self.screen, beam_col, (int(self.robot_x), int(self.robot_y)), (int(pt[0]), int(pt[1])), 2)
            pygame.draw.circle(self.screen, beam_col, (int(pt[0]), int(pt[1])), 4)

        rx, ry = int(self.robot_x), int(self.robot_y)

        # Vecteurs visuels ∇C (Fick, vert) et champ de potentiel résultant (cyan)
        if self.physics_enabled:
            gx, gy = self.telemetry["grad_xy"]
            gmag = self.telemetry["grad_mag"]
            if gmag > 1.5:
                scale_g = min(46.0, 14.0 + gmag * 1.1) / gmag
                pygame.draw.line(self.screen, (74, 222, 128), (rx, ry), (int(rx + gx * scale_g), int(ry + gy * scale_g)), 3)
            fx_p, fy_p = self.telemetry["pot_force"]
            fmag = math.hypot(fx_p, fy_p)
            if fmag > 0.05:
                scale_f = min(38.0, 48.0 * fmag) / fmag
                pygame.draw.line(self.screen, (34, 211, 238), (rx, ry), (int(rx + fx_p * scale_f), int(ry + fy_p * scale_f)), 2)

        act_col = ACTION_COLORS.get(self.telemetry["final_action"], (56, 189, 248))
        pygame.draw.circle(self.screen, (30, 41, 59), (rx, ry), 18)
        pygame.draw.circle(self.screen, act_col, (rx, ry), 18, 3)

        fx_h = rx + math.cos(self.robot_angle) * 22
        fy_h = ry + math.sin(self.robot_angle) * 22
        pygame.draw.line(self.screen, (248, 250, 252), (rx, ry), (int(fx_h), int(fy_h)), 4)
        led_col = (239, 68, 68) if self.telemetry["alarm_active"] else (34, 197, 94)
        pygame.draw.circle(self.screen, led_col, (rx, ry), 6)

    def _draw_bar(self, x: int, y: int, w: int, h: int, frac: float, color: tuple[int, int, int], thresh_frac: float | None = None) -> None:
        pygame.draw.rect(self.screen, (30, 41, 59), (x, y, w, h), border_radius=4)
        fill_w = max(0, min(w, int(round(w * frac))))
        if fill_w > 0:
            pygame.draw.rect(self.screen, color, (x, y, fill_w, h), border_radius=4)
        if thresh_frac is not None:
            tx = x + int(round(w * thresh_frac))
            pygame.draw.line(self.screen, (248, 250, 252), (tx, y - 2), (tx, y + h + 2), 2)

    def draw_hud(self) -> None:
        pygame.draw.rect(self.screen, (15, 23, 42), HUD_RECT, border_radius=10)
        pygame.draw.rect(self.screen, (51, 65, 85), HUD_RECT, width=2, border_radius=10)

        x0 = HUD_RECT.left + 16
        y = HUD_RECT.top + 8
        tel = self.telemetry
        self.ui_buttons = []

        def _draw_btn(rect: pygame.Rect, label: str, bg: tuple[int, int, int], border: tuple[int, int, int], txt_col: tuple[int, int, int], action_fn) -> None:
            pygame.draw.rect(self.screen, bg, rect, border_radius=6)
            pygame.draw.rect(self.screen, border, rect, width=1, border_radius=6)
            lbl = self.font_small.render(label, True, txt_col)
            self.screen.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))
            self.ui_buttons.append((rect, action_fn))

        # 1. Caméra YOLOv8n
        if self.live_cam_active:
            is_danger = (tel["yolo_fire_conf"] >= YOLO_THRESHOLDS["fire"]) or (tel["yolo_smoke_conf"] >= YOLO_THRESHOLDS["smoke"])
            status_txt = self.live_cam_status or "Connexion..."
            hdr_col = (248, 113, 113) if is_danger else (74, 222, 128) if "SAIN" in status_txt else (250, 204, 21)
            lat_part = f" ({tel['yolo_latency_ms']:.0f} ms)" if tel["yolo_latency_ms"] > 0 else ""
            hdr_txt = f"LIVE TEL : {status_txt[:22]}{lat_part}"
        elif self.custom_image_result is not None:
            ci = self.custom_image_result
            is_danger = (ci["fire_conf"] >= YOLO_THRESHOLDS["fire"]) or (ci["smoke_conf"] >= YOLO_THRESHOLDS["smoke"])
            hdr_col = (248, 113, 113) if is_danger else (74, 222, 128)
            hdr_txt = f"PHOTO ({ci['source_name'][:14]}) : {ci['verdict_text']}"
        else:
            hdr_col = (56, 189, 248)
            hdr_txt = f"CAMÉRA RPi — YOLOv8n ({tel['yolo_latency_ms']:.1f} ms)"
        self.screen.blit(self.font_h2.render(hdr_txt, True, hdr_col), (x0, y))
        y += 19
        self.screen.blit(tel["yolo_surface"], (x0, y))
        pygame.draw.rect(self.screen, (71, 85, 105), (x0, y, CAM_W, CAM_H), 2)
        y += CAM_H + 4

        vis_line = f"Smoke: {tel['yolo_smoke_conf']:.2f} | Fire: {tel['yolo_fire_conf']:.2f} | Lissage: {tel['yolo_hits']}/{tel['yolo_window']}"
        self.screen.blit(self.font_mono.render(vis_line, True, (248, 113, 113) if tel["yolo_confirmed"] else (203, 213, 225)), (x0, y))
        y += 17

        _draw_btn(pygame.Rect(x0, y, 148, 25), "+ Upload Photo (U)", (2, 132, 199), (125, 211, 252), (255, 255, 255), self.upload_custom_photo)
        _draw_btn(
            pygame.Rect(x0 + 154, y, 132, 25),
            "Stop Live (L)" if self.live_cam_active else "Cam Tel (L)",
            (22, 163, 74) if self.live_cam_active else (79, 70, 229),
            (134, 239, 172) if self.live_cam_active else (165, 180, 252),
            (255, 255, 255),
            self.stop_live_camera if self.live_cam_active else lambda: setattr(self, "url_modal_open", True),
        )
        cam_active = (self.custom_image_result is not None) or self.live_cam_active
        _draw_btn(
            pygame.Rect(x0 + 292, y, 98, 25),
            "Cam 2D (C)",
            (245, 158, 11) if cam_active else (30, 41, 59),
            (253, 224, 71) if cam_active else (71, 85, 105),
            (15, 23, 42) if cam_active else (148, 163, 184),
            self.clear_custom_photo,
        )
        y += 31

        # 2. Capteurs & Télémétrie des 5 Lois Physiques
        pygame.draw.line(self.screen, (51, 65, 85), (x0, y), (HUD_RECT.right - 16, y), 1)
        y += 5
        self.screen.blit(self.font_h2.render("CAPTEURS & MODÈLES PHYSIQUES (v2)", True, (56, 189, 248)), (x0, y))
        y += 18

        mq_col = (239, 68, 68) if tel["mq2_smoke_pct"] >= 54.0 else (245, 158, 11) if tel["mq2_smoke_pct"] >= 25.0 else (34, 197, 94)
        self.screen.blit(
            self.font_body.render(f"Fick MQ-2 : {tel['mq2_smoke_pct']:.1f}% | gradC={tel['grad_mag']:.1f} %/m | dC/dt={tel['dcdt']:+.1f}", True, (241, 245, 249)),
            (x0, y),
        )
        y += 16
        self._draw_bar(x0, y, CAM_W, 9, tel["mq2_smoke_pct"] / 100.0, mq_col, thresh_frac=0.54)
        y += 14

        t_col = (239, 68, 68) if tel["temp_c"] >= 55.0 or tel["q_rad_kw_m2"] >= 1.2 else (245, 158, 11) if tel["temp_c"] >= 35.0 else (56, 189, 248)
        self.screen.blit(
            self.font_body.render(f"Thermique : T={tel['temp_c']:.1f}°C | q_rad={tel['q_rad_kw_m2']:.2f} kW/m² (seuil 1.2)", True, (241, 245, 249)),
            (x0, y),
        )
        y += 16
        self._draw_bar(x0, y, CAM_W, 9, (tel["temp_c"] - 15.0) / 70.0, t_col, thresh_frac=(55.0 - 15.0) / 70.0)
        y += 15

        ir_txt = "IR : FLAMME !" if tel["flame_ir"] else "IR : OK"
        ir_col = (248, 113, 113) if tel["flame_ir"] else (74, 222, 128)
        self.screen.blit(self.font_h2.render(ir_txt, True, ir_col), (x0, y))
        lap_col = (52, 211, 153) if self.physics_enabled else (251, 191, 36)
        self.screen.blit(
            self.font_mono.render(f"Laplace c(T)={tel['sound_speed_mps']:.1f} m/s (biais {tel['sonar_bias_cm']:.1f}cm)", True, lap_col),
            (x0 + 98, y + 1),
        )
        y += 18

        sonar_txt = f"HC-SR04 : G={tel['dist_left_cm']:5.1f}  Av={tel['dist_front_cm']:5.1f}  D={tel['dist_right_cm']:5.1f} cm"
        self.screen.blit(self.font_mono.render(sonar_txt, True, (226, 232, 240)), (x0, y))
        y += 16

        pwr = tel["power"]
        dyn_txt = f"Newton v={tel['vel_mps']:+.2f}m/s fr={tel['braking_cm']:.1f}cm | SoC {pwr['soc_pct']:.1f}% ({pwr['energy_mwh']:.1f}mWh)"
        self.screen.blit(self.font_mono.render(dyn_txt[:56], True, (186, 230, 253)), (x0, y))
        y += 18

        # 3. IA #2 : Arbre Physics-Informed + Alarme
        pygame.draw.line(self.screen, (51, 65, 85), (x0, y), (HUD_RECT.right - 16, y), 1)
        y += 5
        self.screen.blit(self.font_h2.render("IA #2 : ARBRE PHYSICS-INFORMED (12 variables)", True, (56, 189, 248)), (x0, y))
        y += 18

        act = tel["final_action"]
        badge_rect = pygame.Rect(x0, y, CAM_W, 38)
        pygame.draw.rect(self.screen, ACTION_COLORS.get(act, (100, 116, 139)), badge_rect, border_radius=8)
        self.screen.blit(self.font_h2.render(act, True, (15, 23, 42)), (x0 + 10, y + 3))
        self.screen.blit(self.font_small.render(ACTION_LABELS_FR.get(act, ""), True, (15, 23, 42)), (x0 + 10, y + 20))
        y += 42

        sub_txt = tel["override_reason"] if tel["override_reason"] else f"Modèle brut : {tel['tree_action']} | Chocs murs : {self.wall_contacts}"
        self.screen.blit(self.font_small.render(sub_txt[:58], True, (251, 191, 36) if tel["override_reason"] else (148, 163, 184)), (x0, y))
        y += 16

        alarm_rect = pygame.Rect(x0, y, CAM_W, 24)
        if tel["alarm_active"]:
            pygame.draw.rect(self.screen, (153, 27, 27), alarm_rect, border_radius=6)
            al_txt, al_col = "ALERTE ACTIVE : Buzzer ON | LED Rouge | Wi-Fi /data", (254, 226, 226)
        else:
            pygame.draw.rect(self.screen, (20, 83, 45), alarm_rect, border_radius=6)
            al_txt, al_col = "ÉTAT NOMINAL : Buzzer OFF | LED Verte | Surveillance", (220, 252, 231)
        self.screen.blit(self.font_small.render(al_txt, True, al_col), (x0 + 10, y + 4))
        y += 30

        # 4. Boutons scénarios S1..S4 & contrôles Phys/Vent/Auto/Reset
        pygame.draw.line(self.screen, (51, 65, 85), (x0, y), (HUD_RECT.right - 16, y), 1)
        y += 5
        bw4, gap4 = 93, 6  # 93*4 + 6*3 = 390
        s_defs = [
            ("S1:Patrouille", self.scenario_id == 1, (34, 197, 94), lambda: self.load_scenario(1)),
            ("S2:Fumée", self.scenario_id == 2, (245, 158, 11), lambda: self.load_scenario(2)),
            ("S3:Feu", self.scenario_id == 3, (239, 68, 68), lambda: self.load_scenario(3)),
            ("S4:Caché 2D", self.scenario_id == 4, (168, 85, 247), lambda: self.load_scenario(4)),
        ]
        for idx, (lbl, act_f, acol, fn) in enumerate(s_defs):
            r = pygame.Rect(x0 + idx * (bw4 + gap4), y, bw4, 25)
            _draw_btn(r, lbl, acol if act_f else (30, 41, 59), (248, 250, 252) if act_f else (71, 85, 105), (15, 23, 42) if act_f else (226, 232, 240), fn)
        y += 30

        c_defs = [
            ("Phys: ON" if self.physics_enabled else "Phys: OFF", self.physics_enabled, (22, 163, 74), self.toggle_physics),
            ("Vent: ON" if self.wind_enabled else "Vent: OFF", self.wind_enabled, (2, 132, 199), self.toggle_wind),
            ("Manuel" if self.manual_mode else "Mode: Auto", self.manual_mode, (250, 204, 21), lambda: setattr(self, "manual_mode", not self.manual_mode)),
            ("Reset (R)", False, (56, 189, 248), lambda: self.load_scenario(self.scenario_id)),
        ]
        for idx, (lbl, act_f, acol, fn) in enumerate(c_defs):
            r = pygame.Rect(x0 + idx * (bw4 + gap4), y, bw4, 24)
            _draw_btn(r, lbl, acol if act_f else (30, 41, 59), (248, 250, 252) if act_f else (71, 85, 105), (15, 23, 42) if act_f else (226, 232, 240), fn)
        y += 29

        for line in [
            "Clavier : [P] Physique ON/OFF | [V] Vent | [8/2/4/6] Manuel | [R] Reset",
            "Caméra  : [L] Cam Tel (DroidCam) | [U] Photo / Glisser | [C] Cam 2D",
            "Souris  : [Clic G] Fumée (Fick) | [Clic D] Feu | [Espace] Pause",
        ]:
            self.screen.blit(self.font_small.render(line, True, (148, 163, 184)), (x0, y))
            y += 14

    def draw_url_modal(self) -> None:
        overlay = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        overlay.fill((2, 6, 23, 175))
        self.screen.blit(overlay, (0, 0))
        mw, mh = 640, 270
        mx, my = (WIN_W - mw) // 2, (WIN_H - mh) // 2
        card = pygame.Rect(mx, my, mw, mh)
        pygame.draw.rect(self.screen, (15, 23, 42), card, border_radius=12)
        pygame.draw.rect(self.screen, (56, 189, 248), card, width=2, border_radius=12)

        self.modal_buttons = []
        x_in, y_cur = mx + 24, my + 20
        self.screen.blit(self.font_title.render("Connecter Caméra Téléphone (DroidCam / IP Webcam)", True, (248, 250, 252)), (x_in, y_cur))
        y_cur += 30
        self.screen.blit(self.font_body.render("1. Ouvrez DroidCam sur votre tél.   2. Tapez l'IP (ex: 192.168.1.25) ou 0 (Webcam) :", True, (203, 213, 225)), (x_in, y_cur))
        y_cur += 28

        input_box = pygame.Rect(x_in, y_cur, mw - 48, 38)
        pygame.draw.rect(self.screen, (30, 41, 59), input_box, border_radius=6)
        pygame.draw.rect(self.screen, (56, 189, 248), input_box, width=2, border_radius=6)
        cursor = "|" if (time.time() % 1.0) < 0.55 else ""
        self.screen.blit(self.font_mono.render((self.url_input_text + cursor)[-58:], True, (248, 250, 252)), (x_in + 12, y_cur + 11))
        y_cur += 52

        def _draw_modal_btn(rect: pygame.Rect, label: str, bg: tuple[int, int, int], txt_col: tuple[int, int, int], fn) -> None:
            pygame.draw.rect(self.screen, bg, rect, border_radius=6)
            pygame.draw.rect(self.screen, (148, 163, 184), rect, width=1, border_radius=6)
            lbl = self.font_small.render(label, True, txt_col)
            self.screen.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))
            self.modal_buttons.append((rect, fn))

        presets = [
            ("DroidCam (:4747/video)", "http://192.168.1.25:4747/video"),
            ("IP Webcam (:8080/video)", "http://192.168.1.25:8080/video"),
            ("Webcam PC / USB (0)", "0"),
        ]
        pw, pgap = 190, 11
        for i, (plbl, pval) in enumerate(presets):
            _draw_modal_btn(pygame.Rect(x_in + i * (pw + pgap), y_cur, pw, 28), plbl, (30, 41, 59), (226, 232, 240), lambda v=pval: setattr(self, "url_input_text", v))
        y_cur += 44

        _draw_modal_btn(pygame.Rect(x_in + 96, y_cur, 210, 34), "Connecter (Entrée)", (22, 163, 74), (255, 255, 255), lambda: self.start_live_camera(self.url_input_text))
        _draw_modal_btn(pygame.Rect(x_in + 324, y_cur, 170, 34), "Annuler (Échap)", (71, 85, 105), (248, 250, 252), lambda: setattr(self, "url_modal_open", False))

    def render(self) -> None:
        self.draw_arena()
        self.draw_hud()
        if self.url_modal_open:
            self.draw_url_modal()
        if not self.headless:
            pygame.display.flip()

    def run_interactive(self) -> None:
        running = True
        try:
            while running:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif self.url_modal_open:
                        if event.type == pygame.KEYDOWN:
                            if event.key == pygame.K_ESCAPE:
                                self.url_modal_open = False
                            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                                self.start_live_camera(self.url_input_text)
                            elif event.key == pygame.K_BACKSPACE:
                                self.url_input_text = self.url_input_text[:-1]
                            elif event.key == pygame.K_v and (event.mod & pygame.KMOD_CTRL):
                                clip = _get_clipboard_text()
                                if clip:
                                    self.url_input_text = (self.url_input_text + clip)[:120]
                            elif event.unicode and event.unicode.isprintable() and len(self.url_input_text) < 120:
                                self.url_input_text += event.unicode
                        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                            for rect, action_fn in self.modal_buttons:
                                if rect.collidepoint(event.pos):
                                    action_fn()
                                    break
                        continue
                    elif event.type == pygame.KEYDOWN:
                        ch = event.unicode.lower() if event.unicode else ""
                        drive_keys = (
                            pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT,
                            pygame.K_KP8, pygame.K_KP2, pygame.K_KP4, pygame.K_KP6,
                            pygame.K_8, pygame.K_4, pygame.K_6,
                        )
                        if event.key == pygame.K_ESCAPE or ch == "q":
                            running = False
                        elif event.key in drive_keys or ch in ("8", "4", "6"):
                            self.manual_mode = True
                        elif event.key == pygame.K_F1 or (not self.manual_mode and (event.key in (pygame.K_1, pygame.K_KP1) or ch in ("1", "&"))):
                            self.load_scenario(1)
                        elif event.key == pygame.K_F2 or (not self.manual_mode and (event.key == pygame.K_2 or ch in ("2", "é"))):
                            self.load_scenario(2)
                        elif event.key == pygame.K_F3 or (not self.manual_mode and (event.key in (pygame.K_3, pygame.K_KP3) or ch in ("3", '"'))):
                            self.load_scenario(3)
                        elif event.key == pygame.K_F4 or (not self.manual_mode and (event.key in (pygame.K_4, pygame.K_KP4) or ch in ("4", "'"))):
                            self.load_scenario(4)
                        elif event.key == pygame.K_p or ch == "p":
                            self.toggle_physics()
                        elif event.key == pygame.K_v or ch == "v":
                            self.toggle_wind()
                        elif event.key == pygame.K_m or ch == "m":
                            self.manual_mode = not self.manual_mode
                        elif event.key == pygame.K_SPACE:
                            self.paused = not self.paused
                        elif event.key == pygame.K_r or ch == "r":
                            self.load_scenario(self.scenario_id)
                        elif event.key == pygame.K_u or ch == "u":
                            self.upload_custom_photo()
                        elif event.key == pygame.K_l or ch == "l":
                            if self.live_cam_active:
                                self.stop_live_camera()
                            else:
                                self.url_modal_open = True
                        elif event.key == pygame.K_c or ch == "c":
                            self.clear_custom_photo()
                        elif event.key == pygame.K_y or ch == "y":
                            if self.telemetry["scene_key"] in self.yolo_bridge.samples:
                                self.yolo_bridge.run_inference(self.telemetry["scene_key"], force=True)
                        elif event.key == pygame.K_s or ch == "s":
                            FIGURES_DIR.mkdir(parents=True, exist_ok=True)
                            out = FIGURES_DIR / f"sim_v2_capture_s{self.scenario_id}.png"
                            pygame.image.save(self.screen, str(out))
                            print(f"Capture enregistrée : {out}")
                    elif event.type == pygame.DROPFILE:
                        try:
                            self.analyze_image_file(event.file)
                        except Exception as exc:
                            print(f"Fichier déposé ignoré ({exc})")
                    elif event.type == pygame.MOUSEBUTTONDOWN:
                        if event.button == 1:
                            clicked_btn = False
                            for rect, action_fn in self.ui_buttons:
                                if rect.collidepoint(event.pos):
                                    action_fn()
                                    clicked_btn = True
                                    break
                            if not clicked_btn and ARENA_RECT.collidepoint(event.pos):
                                self.smoke_source = (float(event.pos[0]), float(event.pos[1]))
                                self.smoke_radius = 235.0
                                self.fick.set_source(self.smoke_source, strength=1.0)
                                self.fick.prewarm(steps=75, dt_s=0.25)
                        elif event.button == 3 and ARENA_RECT.collidepoint(event.pos):
                            if self.fire_source is None:
                                self.fire_source = (float(event.pos[0]), float(event.pos[1]))
                                if self.smoke_source is None:
                                    self.smoke_source = self.fire_source
                                    self.smoke_radius = 240.0
                                    self.fick.set_source(self.smoke_source, strength=1.0)
                                    self.fick.prewarm(steps=75, dt_s=0.25)
                            else:
                                self.fire_source = None

                if not self.url_modal_open:
                    self.step_physics(pygame.key.get_pressed())
                self.render()
                self.clock.tick(35)
        finally:
            self.stop_live_camera()
            pygame.quit()

    def record_scenarios(self) -> None:
        FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        LOG_JSON.parent.mkdir(parents=True, exist_ok=True)

        configs = [
            (1, "sim_v2_s1_patrol.png", 125, None),
            (2, "sim_v2_s2_fick_smoke.png", 200, lambda t: t["final_action"] == "STOP_ALERT" and t["yolo_confirmed"] and self.tick_count >= 15),
            (3, "sim_v2_s3_stefan_fire.png", 120, lambda t: t["final_action"] == "RETREAT_SAFE" and t["yolo_confirmed"] and self.tick_count >= 6),
            (4, "sim_v2_s4_hidden_gradient.png", 240, lambda t: t["scene_key"] == "fire" and t["yolo_confirmed"] and self.tick_count >= 20),
        ]

        logs: list[dict] = []
        for sid, filename, max_steps, stop_cond in configs:
            self.load_scenario(sid)
            for _ in range(max_steps):
                self.step_physics(None)
                if stop_cond is not None and stop_cond(self.telemetry):
                    break
            self.render()
            out_img = FIGURES_DIR / filename
            pygame.image.save(self.screen, str(out_img))

            t = self.telemetry
            logs.append({
                "scenario_id": sid,
                "scenario_name": self.scenario_name,
                "steps_executed": self.tick_count,
                "screenshot": str(out_img.relative_to(ROOT)).replace("\\", "/"),
                "dist_front_cm": t["dist_front_cm"],
                "dist_front_true_cm": t["dist_front_true_cm"],
                "sonar_bias_cm": t["sonar_bias_cm"],
                "sound_speed_mps": t["sound_speed_mps"],
                "mq2_smoke_pct": t["mq2_smoke_pct"],
                "grad_mag": t["grad_mag"],
                "temp_c": t["temp_c"],
                "max_chassis_temp_c": round(self.max_chassis_temp_c, 2),
                "q_rad_kw_m2": t["q_rad_kw_m2"],
                "wall_contacts": self.wall_contacts,
                "power": t["power"],
                "scene_key": t["scene_key"],
                "yolo_confirmed": t["yolo_confirmed"],
                "final_action": t["final_action"],
                "alarm_active": t["alarm_active"],
            })
            print(
                f"v2 S{sid} ({self.tick_count} pas) -> {t['final_action']} | "
                f"MQ2={t['mq2_smoke_pct']}% |∇C|={t['grad_mag']} q_rad={t['q_rad_kw_m2']}kW/m² "
                f"Tmax={self.max_chassis_temp_c:.1f}°C chocs={self.wall_contacts} scene={t['scene_key']}"
            )

        LOG_JSON.write_text(json.dumps(logs, indent=2, ensure_ascii=False), encoding="utf-8")
        pygame.quit()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulateur 2D Physics-Informed Robot Depthinkers v2")
    parser.add_argument("--record-scenarios", action="store_true", help="Exécute et capture les 4 scénarios headless.")
    parser.add_argument("--camera", default=None, help="URL DroidCam / IP Webcam ou index webcam (0).")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    sim = RobotSimulatorV2(headless=args.record_scenarios)
    if args.camera is not None:
        sim.start_live_camera(args.camera)
    if args.record_scenarios:
        sim.record_scenarios()
    else:
        sim.run_interactive()


if __name__ == "__main__":
    main()
