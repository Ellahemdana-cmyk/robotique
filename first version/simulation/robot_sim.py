"""Simulateur robotique 2D interactif (Pygame) — Groupe Depthinkers.

Intègre en temps réel :
- Environnement 2D (entrepôt avec cloisons, porte et obstacles)
- Capteurs simulés : 3× HC-SR04 (raycasting), MQ-2 (diffusion 2D), Flamme IR
  (ligne de vue), DHT22 (température) et Caméra (cône FOV 60°)
- Vrai modèle IA #1 : YOLOv8n (`ai_vision/weights/best.pt`) + lissage 5/10 frames
- Vrai modèle IA #2 : Arbre de Décision (`ai_movement/models/movement_tree.joblib`)
  + couche `SafetyOverride`
- 3 scénarios préconfigurés (touches 1, 2, 3) + mode CLI `--record-scenarios`.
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

# Note : si --record-scenarios est passé, on force le driver vidéo/audio headless avant import pygame
if "--record-scenarios" in sys.argv:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import cv2
import joblib
import numpy as np
import pygame
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
VISION_PT = ROOT / "ai_vision" / "weights" / "best.pt"
SAMPLES_DIR = ROOT / "ai_vision" / "samples"
TREE_JOBLIB = ROOT / "ai_movement" / "models" / "movement_tree.joblib"
FIGURES_DIR = ROOT / "docs" / "figures"
LOG_JSON = ROOT / "data" / "simulation_scenarios_log.json"

WIN_W, WIN_H = 1280, 720
ARENA_RECT = pygame.Rect(16, 48, 814, 660)
HUD_RECT = pygame.Rect(844, 12, 420, 696)

CM_PER_PX = 0.65
MAX_SONAR_CM = 300.0
YOLO_THRESHOLDS = {"smoke": 0.30, "fire": 0.35}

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
    "APPROACH_SMOKE": "APPROCHE FUMÉE (Vérification)",
    "STOP_ALERT": "ARRÊT + ALERTE CONFIRMÉE",
    "RETREAT_SAFE": "RECUL SÉCURITÉ (Feu critique !)",
}


def build_warehouse_obstacles() -> list[pygame.Rect]:
    """Obstacles internes fixes de la pièce/entrepôt."""
    ax, ay, aw, ah = ARENA_RECT
    return [
        # Cloison partielle haute (laisse passage à gauche et porte au centre-droit)
        pygame.Rect(ax + 185, ay + 145, 22, 195),
        # Rayonnage haut-droit
        pygame.Rect(ax + 515, ay + 110, 150, 44),
        # Îlot central bas-gauche
        pygame.Rect(ax + 125, ay + 470, 130, 54),
        # Pilier bas-droit
        pygame.Rect(ax + 540, ay + 440, 74, 120),
    ]


def point_hits_wall(x: float, y: float, obstacles: list[pygame.Rect]) -> bool:
    """Vérifie si (x, y) est hors de l'arène ou dans un obstacle."""
    if not ARENA_RECT.inflate(-6, -6).collidepoint(x, y):
        return True
    for obs in obstacles:
        if obs.collidepoint(x, y):
            return True
    return False


def segment_blocked(
    p1: tuple[float, float], p2: tuple[float, float], obstacles: list[pygame.Rect], steps: int = 24
) -> bool:
    """Teste si un obstacle coupe la ligne de vue entre p1 et p2."""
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
    """Raycasting HC-SR04 retournant (distance_cm, point_impact_px)."""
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
    end_x = origin_x + dx * max_px
    end_y = origin_y + dy * max_px
    return max_cm, (end_x, end_y)


class OPENFILENAMEW(ctypes.Structure):
    """Structure Win32 native pour la boîte de dialogue Ouvrir un fichier."""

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
    """Ouvre la fenêtre Windows de sélection d'image sans dépendre de Tcl/Tk."""
    buf = ctypes.create_unicode_buffer(4096)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = hwnd or 0
    ofn.lpstrFilter = (
        "Images (*.jpg;*.jpeg;*.png;*.bmp;*.webp)\0*.jpg;*.jpeg;*.png;*.bmp;*.webp\0"
        "Tous les fichiers (*.*)\0*.*\0\0"
    )
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.lpstrTitle = "Choisir une photo à analyser par YOLOv8n (Depthinkers)"
    # OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR
    ofn.Flags = 0x00001000 | 0x00000800 | 0x00000008
    if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
        return buf.value
    return ""


def _get_clipboard_text() -> str:
    """Lit le presse-papiers texte Windows via Win32 sans Tcl/Tk."""
    CF_UNICODETEXT = 13
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not user32.OpenClipboard(0):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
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
    except Exception:
        return ""
    finally:
        user32.CloseClipboard()


def normalize_camera_source(raw: str) -> str | int:
    """Normalise une source caméra (index webcam, fichier vidéo, ou IP DroidCam/IP Webcam)."""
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


def _letterbox_rgb(img_bgr: np.ndarray, target_w: int = 388, target_h: int = 150) -> np.ndarray:
    """Redimensionne une image en conservant son ratio (retourne un tableau RGB)."""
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
    """Convertit un tableau RGB (H, W, 3) en Surface Pygame côté thread principal."""
    h, w = rgb.shape[:2]
    return pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB").copy()


def _make_status_surface(msg: str, color: tuple[int, int, int] = (203, 213, 225), w: int = 388, h: int = 150) -> pygame.Surface:
    """Crée une vignette d'attente ou d'erreur caméra."""
    surf = pygame.Surface((w, h))
    surf.fill((15, 23, 42))
    fnt = pygame.font.SysFont("segoeui", 13, bold=True)
    txt = fnt.render(msg[:48], True, color)
    surf.blit(txt, (w // 2 - txt.get_width() // 2, h // 2 - txt.get_height() // 2))
    return surf


class YoloVisionBridge:
    """Connecte le simulateur 2D au vrai modèle YOLOv8n entraîné sur D-Fire."""

    def __init__(self) -> None:
        self.model = YOLO(str(VISION_PT), task="detect")
        self._infer_lock = threading.Lock()
        self.samples = {
            "clear": cv2.imread(str(SAMPLES_DIR / "no_fire.jpg")),
            "smoke": cv2.imread(str(SAMPLES_DIR / "smoke.jpg")),
            "fire": cv2.imread(str(SAMPLES_DIR / "fire_and_smoke.jpg")),
        }
        self._cache: dict[str, dict] = {}
        # Warm-up PyTorch avant chronométrage puis pré-inférence sur chaque scène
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
        """Exécute YOLOv8n sur une image BGR arbitraire et retourne le verdict complet."""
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

        thumb_rgb = _letterbox_rgb(annotated, 388, 150)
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
        """Exécute YOLOv8n (ou retourne le cache) sur une scène simulée."""
        if not force and scene_key in self._cache:
            return self._cache[scene_key]
        data = self.infer_image_bgr(self.samples[scene_key], scene_key=scene_key)
        self._cache[scene_key] = data
        return data


class LiveCameraWorker:
    """Thread asynchrone lisant DroidCam / IP Webcam / Webcam et exécutant YOLOv8n."""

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
        """Démarre la capture asynchrone sur l'URL/index fourni."""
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
        """Arrête proprement le thread de capture."""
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
                # Vider 1 frame tampon sur les flux réseau pour minimiser le retard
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
                res = self.bridge.infer_image_bgr(
                    frame, scene_key="live", source_name=self.source_label, make_surface=False
                )
                with self._lock:
                    self._connected = True
                    self._error_msg = ""
                    self._latest_res = res
                    self._seq += 1
        finally:
            cap.release()

    def get_latest(self) -> tuple[dict | None, bool, str, int]:
        """Retourne (résultat_avec_surface, connecté, message_erreur, seq) côté thread principal."""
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


class RobotSimulator:
    """Moteur complet de simulation 2D + capteurs + double IA."""

    def __init__(self, headless: bool = False) -> None:
        pygame.init()
        pygame.display.set_caption("Depthinkers — Simulateur Robot Détecteur de Fumée (YOLOv8n + Arbre de Décision)")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        self.clock = pygame.time.Clock()
        self.headless = headless

        self.font_title = pygame.font.SysFont("segoeui", 17, bold=True)
        self.font_h2 = pygame.font.SysFont("segoeui", 14, bold=True)
        self.font_body = pygame.font.SysFont("segoeui", 13)
        self.font_small = pygame.font.SysFont("segoeui", 11)
        self.font_mono = pygame.font.SysFont("consolas", 12, bold=True)

        self.obstacles = build_warehouse_obstacles()
        self.yolo_bridge = YoloVisionBridge()
        tree_bundle = joblib.load(TREE_JOBLIB)
        self.tree_model = tree_bundle["model"] if isinstance(tree_bundle, dict) else tree_bundle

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
        """Active le flux caméra live (DroidCam / IP Webcam / Webcam PC)."""
        self.custom_image_result = None
        self.vision_history.clear()
        self._last_live_seq = -1
        self.url_modal_open = False
        self.live_cam_active = True
        self.live_cam.start(source_str)
        print(f"[LIVE CAM] Connexion à : {self.live_cam.source}")
        self.telemetry = self.sense_environment()

    def stop_live_camera(self) -> None:
        """Arrête la capture caméra live."""
        if self.live_cam_active:
            self.live_cam.stop()
            self.live_cam_active = False
            self._last_live_seq = -1
            self.live_cam_status = ""
            self.vision_history.clear()

    def analyze_image_file(self, file_path: str | Path) -> dict:
        """Charge une photo (chemins accentués supportés) et l'analyse avec YOLOv8n."""
        self.stop_live_camera()
        path = Path(file_path)
        raw = np.fromfile(str(path), dtype=np.uint8)
        img_bgr = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if img_bgr is None:
            raise ValueError(f"Impossible de lire l'image : {path}")

        res = self.yolo_bridge.infer_image_bgr(img_bgr, scene_key="custom", source_name=path.name)
        self.custom_image_result = res

        detected = (res["smoke_conf"] >= YOLO_THRESHOLDS["smoke"]) or (
            res["fire_conf"] >= YOLO_THRESHOLDS["fire"]
        )
        self.vision_history.clear()
        for _ in range(5):
            self.vision_history.append(detected)

        self.telemetry = self.sense_environment()
        print(
            f"[PHOTO] {path.name} -> {res['verdict_text']} | "
            f"smoke={res['smoke_conf']:.2f}, fire={res['fire_conf']:.2f} | "
            f"{res['latency_ms']:.1f} ms | action={self.telemetry['final_action']}"
        )
        return res

    def upload_custom_photo(self) -> None:
        """Ouvre le sélecteur de fichier natif Windows pour analyser une photo en direct."""
        hwnd = 0
        try:
            hwnd = int(pygame.display.get_wm_info().get("window", 0) or 0)
        except Exception:
            hwnd = 0

        chosen = _open_windows_image_dialog(hwnd)
        if chosen:
            try:
                self.analyze_image_file(chosen)
            except Exception as exc:
                print(f"Erreur lecture image : {exc}")

    def clear_custom_photo(self) -> None:
        """Revient à la caméra 2D simulée (coupe photo uploadée ou caméra live)."""
        changed = self.custom_image_result is not None or self.live_cam_active
        self.stop_live_camera()
        if self.custom_image_result is not None:
            self.custom_image_result = None
            self.vision_history.clear()
        if changed:
            self.telemetry = self.sense_environment()

    def load_scenario(self, scenario_id: int) -> None:
        """Initialise l'un des 3 scénarios démonstratifs."""
        self.scenario_id = scenario_id
        self.tick_count = 0
        self.trail: deque[tuple[float, float]] = deque(maxlen=180)
        self.stop_live_camera()
        self.custom_image_result = None
        self.vision_history: deque[bool] = deque(maxlen=10)
        self.override_reason = ""
        self.last_action = "PATROL_FORWARD"
        self.turn_commit_frames = 0
        self.turn_commit_dir = "TURN_LEFT"

        ax, ay, _, _ = ARENA_RECT
        if scenario_id == 1:
            # Scénario 1 : Patrouille & évitement d'obstacles (aucune fumée)
            self.robot_x = ax + 310.0
            self.robot_y = ay + 255.0
            self.robot_angle = -0.22
            self.smoke_source: tuple[float, float] | None = None
            self.smoke_radius = 0.0
            self.fire_source: tuple[float, float] | None = None
            self.scenario_name = "Scénario 1 : Patrouille & Évitement"
        elif scenario_id == 2:
            # Scénario 2 : Diffusion de fumée -> MQ-2 + YOLOv8n -> STOP_ALERT
            self.robot_x = ax + 245.0
            self.robot_y = ay + 345.0
            self.robot_angle = -0.05
            self.smoke_source = (ax + 455.0, ay + 330.0)
            self.smoke_radius = 235.0
            self.fire_source = None
            self.scenario_name = "Scénario 2 : Fumée + YOLOv8n -> Alerte"
        else:
            # Scénario 3 : Départ de feu critique (Flamme IR + Fumée + YOLO Fire) -> RETREAT_SAFE
            self.robot_x = ax + 370.0
            self.robot_y = ay + 335.0
            self.robot_angle = 0.0
            self.smoke_source = (ax + 485.0, ay + 335.0)
            self.smoke_radius = 250.0
            self.fire_source = (ax + 485.0, ay + 335.0)
            self.scenario_name = "Scénario 3 : Feu Critique -> Recul Sécurité"

        self.telemetry = self.sense_environment()

    def sense_environment(self) -> dict:
        """Calcule toutes les lectures capteurs + inférence YOLOv8n + Arbre de Décision."""
        # 1. 3× HC-SR04 raycasting
        d_front, pt_front = cast_sonar_ray(self.robot_x, self.robot_y, self.robot_angle, self.obstacles)
        d_left, pt_left = cast_sonar_ray(
            self.robot_x, self.robot_y, self.robot_angle - math.radians(42), self.obstacles
        )
        d_right, pt_right = cast_sonar_ray(
            self.robot_x, self.robot_y, self.robot_angle + math.radians(42), self.obstacles
        )

        # 2. Capteur gaz/fumée MQ-2 (diffusion gaussienne)
        mq2_pct = 12.0 + 1.5 * math.sin(self.tick_count * 0.08)
        if self.smoke_source is not None:
            sx, sy = self.smoke_source
            dist_s = math.hypot(self.robot_x - sx, self.robot_y - sy)
            # Atténuation si cloison entre robot et foyer
            atten = 0.55 if segment_blocked((self.robot_x, self.robot_y), (sx, sy), self.obstacles) else 1.0
            plume = 82.0 * math.exp(-((dist_s / max(self.smoke_radius * 0.68, 1.0)) ** 2)) * atten
            mq2_pct = max(mq2_pct, 14.0 + plume)
        mq2_pct = float(np.clip(mq2_pct, 0.0, 99.0))
        mq2_adc = int(round((mq2_pct / 100.0) * 1023.0))

        # 3. Capteur Flamme IR + Température DHT22
        flame_ir = 0
        temp_c = 23.5 + 0.4 * math.sin(self.tick_count * 0.05)
        if self.smoke_source is not None:
            dist_s = math.hypot(self.robot_x - self.smoke_source[0], self.robot_y - self.smoke_source[1])
            temp_c += 10.0 * math.exp(-((dist_s / 180.0) ** 2))

        if self.fire_source is not None:
            fx, fy = self.fire_source
            dist_f = math.hypot(self.robot_x - fx, self.robot_y - fy)
            if not segment_blocked((self.robot_x, self.robot_y), (fx, fy), self.obstacles):
                if dist_f <= 215.0:
                    flame_ir = 1
                temp_c += 66.0 * math.exp(-((dist_f / 165.0) ** 2))
        temp_c = float(np.clip(temp_c, 18.0, 96.0))

        # 4. Caméra embarquée (Live Cam Tel / Photo importée / Cône caméra 2D)
        if self.live_cam_active:
            live_res, _, live_err, seq = self.live_cam.get_latest()
            scene_key = "live"
            if live_res is not None:
                yolo_out = live_res
                yolo_smoke = live_res["smoke_conf"]
                yolo_fire = live_res["fire_conf"]
                yolo_ox = live_res["offset_x"]
                self.live_cam_status = live_res["verdict_text"]
                if seq != self._last_live_seq:
                    self._last_live_seq = seq
                    self.vision_history.append(
                        (yolo_smoke >= YOLO_THRESHOLDS["smoke"])
                        or (yolo_fire >= YOLO_THRESHOLDS["fire"])
                    )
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
            yolo_smoke = yolo_out["smoke_conf"]
            yolo_fire = yolo_out["fire_conf"]
            yolo_ox = yolo_out["offset_x"]
            self.vision_history.append(
                (yolo_smoke >= YOLO_THRESHOLDS["smoke"]) or (yolo_fire >= YOLO_THRESHOLDS["fire"])
            )
        else:
            scene_key = "clear"
            cam_offset_x = 0.0

            def in_camera_cone(target: tuple[float, float] | None, max_range_px: float = 295.0) -> tuple[bool, float]:
                if target is None:
                    return False, 0.0
                tx, ty = target
                dist = math.hypot(tx - self.robot_x, ty - self.robot_y)
                if dist > max_range_px:
                    return False, 0.0
                if segment_blocked((self.robot_x, self.robot_y), target, self.obstacles):
                    return False, 0.0
                ang = math.atan2(ty - self.robot_y, tx - self.robot_x)
                diff = (ang - self.robot_angle + math.pi) % (2 * math.pi) - math.pi
                if abs(diff) <= math.radians(36):
                    return True, float(np.clip(diff / math.radians(36), -1.0, 1.0))
                return False, 0.0

            see_fire, ox_fire = in_camera_cone(self.fire_source, 275.0)
            see_smoke, ox_smoke = in_camera_cone(self.smoke_source, 295.0)
            if see_fire:
                scene_key = "fire"
                cam_offset_x = ox_fire
            elif see_smoke:
                scene_key = "smoke"
                cam_offset_x = ox_smoke

            yolo_out = self.yolo_bridge.run_inference(scene_key)
            yolo_smoke = yolo_out["smoke_conf"]
            yolo_fire = yolo_out["fire_conf"]
            yolo_ox = cam_offset_x if scene_key != "clear" else 0.0
            self.vision_history.append(
                (yolo_smoke >= YOLO_THRESHOLDS["smoke"]) or (yolo_fire >= YOLO_THRESHOLDS["fire"])
            )
        yolo_confirmed = sum(self.vision_history) >= 5

        # 5. Prédiction Arbre de Décision (9 features exactes)
        x_vec = np.array(
            [[d_front, d_left, d_right, mq2_pct, flame_ir, temp_c, yolo_smoke, yolo_fire, yolo_ox]],
            dtype=float,
        )
        tree_action = str(self.tree_model.predict(x_vec)[0])

        # 6. Couche SafetyOverride (cohérente avec rpi_robot_node.py)
        dist_fire_cm = (
            math.hypot(self.robot_x - self.fire_source[0], self.robot_y - self.fire_source[1]) * CM_PER_PX
            if self.fire_source is not None
            else 999.0
        )
        final_action = tree_action
        override_reason = ""
        if flame_ir == 1 and min(d_front, dist_fire_cm) < 85.0:
            final_action = "RETREAT_SAFE"
            if tree_action != "RETREAT_SAFE":
                override_reason = "SafetyOverride: flamme IR proche (<85 cm)"
        elif temp_c >= 55.0:
            final_action = "RETREAT_SAFE"
            if tree_action != "RETREAT_SAFE":
                override_reason = "SafetyOverride: T >= 55 °C"
        elif d_front < 24.0 and final_action in {"PATROL_FORWARD", "APPROACH_SMOKE"}:
            final_action = "TURN_LEFT" if d_left >= d_right else "TURN_RIGHT"
            override_reason = "SafetyOverride: collision imminente"

        # Hystérésis légère sur rotation d'évitement pour un mouvement naturel
        if self.turn_commit_frames > 0 and final_action in {"TURN_LEFT", "TURN_RIGHT"}:
            final_action = self.turn_commit_dir
            self.turn_commit_frames -= 1
        elif final_action in {"TURN_LEFT", "TURN_RIGHT"}:
            self.turn_commit_dir = final_action
            self.turn_commit_frames = 14

        alarm_active = (
            (mq2_pct >= 54.0)
            or (flame_ir == 1)
            or yolo_confirmed
            or (final_action in {"STOP_ALERT", "RETREAT_SAFE"})
        )

        self.override_reason = override_reason
        self.last_action = final_action

        return {
            "dist_front_cm": d_front,
            "dist_left_cm": d_left,
            "dist_right_cm": d_right,
            "sonar_pts": (pt_left, pt_front, pt_right),
            "mq2_smoke_pct": round(mq2_pct, 1),
            "mq2_adc": mq2_adc,
            "flame_ir": flame_ir,
            "temp_c": round(temp_c, 1),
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
        }

    def step_physics(self, keys: pygame.key.ScancodeWrapper | None = None) -> None:
        """Avance le robot d'un pas selon l'Arbre de Décision (ou clavier si manuel)."""
        if self.paused:
            return

        self.tick_count += 1
        tel = self.sense_environment()
        self.telemetry = tel

        speed = 0.0
        omega = 0.0

        if self.manual_mode and keys is not None:
            if keys[pygame.K_UP] or keys[pygame.K_KP8] or keys[pygame.K_8]:
                speed = 2.6
            elif keys[pygame.K_DOWN] or keys[pygame.K_KP2] or keys[pygame.K_2]:
                speed = -2.0
            if keys[pygame.K_LEFT] or keys[pygame.K_KP4] or keys[pygame.K_4]:
                omega = -0.075
            elif keys[pygame.K_RIGHT] or keys[pygame.K_KP6] or keys[pygame.K_6]:
                omega = 0.075
        else:
            act = tel["final_action"]
            if act == "PATROL_FORWARD":
                speed = 2.2
                # Légère dérive d'exploration pour parcourir toute la pièce
                omega = 0.008 * math.sin(self.tick_count * 0.03)
            elif act == "TURN_LEFT":
                speed = -0.8 if tel["dist_front_cm"] < 20.0 else 0.0
                omega = -0.095
            elif act == "TURN_RIGHT":
                speed = -0.8 if tel["dist_front_cm"] < 20.0 else 0.0
                omega = 0.095
            elif act == "APPROACH_SMOKE":
                speed = 1.55
                omega = 0.05 * tel["yolo_offset_x"]
            elif act == "STOP_ALERT":
                speed = 0.0
                omega = 0.0
            elif act == "RETREAT_SAFE":
                # Recul sécurisé en restant à distance du foyer
                dist_f = (
                    math.hypot(self.robot_x - self.fire_source[0], self.robot_y - self.fire_source[1])
                    if self.fire_source
                    else 999.0
                )
                if dist_f < 165.0:
                    speed = -1.9
                    omega = 0.015
                else:
                    speed = 0.0
                    omega = 0.0

        self.robot_angle = (self.robot_angle + omega) % (2 * math.pi)
        nx = self.robot_x + math.cos(self.robot_angle) * speed
        ny = self.robot_y + math.sin(self.robot_angle) * speed

        def _collides(px: float, py: float) -> bool:
            for a in np.linspace(0, 2 * math.pi, 8, endpoint=False):
                if point_hits_wall(px + 15 * math.cos(a), py + 15 * math.sin(a), self.obstacles):
                    return True
            return False

        # Collision sécurité (rayon châssis = 15 px)
        if not _collides(nx, ny):
            self.robot_x, self.robot_y = nx, ny
        else:
            # Dégagement léger + rotation cohérente avec le sens demandé
            bx = self.robot_x - math.cos(self.robot_angle) * 2.0
            by = self.robot_y - math.sin(self.robot_angle) * 2.0
            if not _collides(bx, by):
                self.robot_x, self.robot_y = bx, by
            turn_step = math.copysign(0.14, omega) if abs(omega) > 1e-4 else (-0.14 if tel["dist_left_cm"] >= tel["dist_right_cm"] else 0.14)
            self.robot_angle = (self.robot_angle + turn_step) % (2 * math.pi)

        if self.tick_count % 3 == 0:
            self.trail.append((self.robot_x, self.robot_y))

        self.telemetry = self.sense_environment()

    def draw_arena(self) -> None:
        """Dessine la scène 2D : local, fumée, feu, capteurs, cône caméra et robot."""
        # Fond général
        self.screen.fill((11, 18, 32))

        # Barre titre haute
        title_surf = self.font_title.render(
            f"DEPTHINKERS — {self.scenario_name}", True, (241, 245, 249)
        )
        self.screen.blit(title_surf, (18, 12))
        mode_tag = "MANUEL (8/2/4/6 ou Flèches)" if self.manual_mode else "AUTONOME (Arbre de Décision)"
        mode_col = (250, 204, 21) if self.manual_mode else (52, 211, 153)
        mode_surf = self.font_h2.render(mode_tag, True, mode_col)
        self.screen.blit(mode_surf, (ARENA_RECT.right - mode_surf.get_width(), 15))

        # Sol arène avec grille métrique
        pygame.draw.rect(self.screen, (20, 30, 48), ARENA_RECT, border_radius=8)
        for gx in range(ARENA_RECT.left + 40, ARENA_RECT.right, 45):
            pygame.draw.line(self.screen, (29, 42, 66), (gx, ARENA_RECT.top), (gx, ARENA_RECT.bottom), 1)
        for gy in range(ARENA_RECT.top + 40, ARENA_RECT.bottom, 45):
            pygame.draw.line(self.screen, (29, 42, 66), (ARENA_RECT.left, gy), (ARENA_RECT.right, gy), 1)
        pygame.draw.rect(self.screen, (71, 85, 105), ARENA_RECT, width=3, border_radius=8)

        # Champ de diffusion fumée 2D (couches alpha)
        if self.smoke_source is not None:
            sx, sy = int(self.smoke_source[0]), int(self.smoke_source[1])
            smoke_layer = pygame.Surface((ARENA_RECT.width, ARENA_RECT.height), pygame.SRCALPHA)
            lx, ly = sx - ARENA_RECT.left, sy - ARENA_RECT.top
            for frac, alpha in [(1.0, 34), (0.76, 56), (0.52, 85), (0.30, 120)]:
                r = int(self.smoke_radius * frac)
                pygame.draw.circle(smoke_layer, (148, 163, 184, alpha), (lx, ly), r)
            self.screen.blit(smoke_layer, ARENA_RECT.topleft)
            lbl = self.font_small.render("SOURCE FUMÉE (MQ-2)", True, (226, 232, 240))
            self.screen.blit(lbl, (sx - lbl.get_width() // 2, sy - 26))

        # Source de flamme active
        if self.fire_source is not None:
            fx, fy = int(self.fire_source[0]), int(self.fire_source[1])
            pulse = 4 * math.sin(self.tick_count * 0.25)
            fire_layer = pygame.Surface((ARENA_RECT.width, ARENA_RECT.height), pygame.SRCALPHA)
            lx, ly = fx - ARENA_RECT.left, fy - ARENA_RECT.top
            pygame.draw.circle(fire_layer, (239, 68, 68, 70), (lx, ly), int(85 + pulse))
            pygame.draw.circle(fire_layer, (249, 115, 22, 175), (lx, ly), int(26 + pulse * 0.5))
            pygame.draw.circle(fire_layer, (253, 224, 71, 235), (lx, ly), 13)
            self.screen.blit(fire_layer, ARENA_RECT.topleft)
            flbl = self.font_small.render("FOYER FEU (IR)", True, (254, 202, 202))
            self.screen.blit(flbl, (fx - flbl.get_width() // 2, fy + 28))

        # Obstacles / cloisons
        for obs in self.obstacles:
            pygame.draw.rect(self.screen, (51, 65, 85), obs, border_radius=4)
            pygame.draw.rect(self.screen, (100, 116, 139), obs, width=2, border_radius=4)

        # Trajectoire du robot
        if len(self.trail) >= 2:
            pygame.draw.lines(
                self.screen, (56, 189, 248), False, [(int(x), int(y)) for x, y in self.trail], 2
            )

        # Cône de vision caméra (60°)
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

        # 3 Faisceaux ultrasons HC-SR04
        pt_left, pt_front, pt_right = self.telemetry["sonar_pts"]
        for pt, d_cm in [
            (pt_left, self.telemetry["dist_left_cm"]),
            (pt_front, self.telemetry["dist_front_cm"]),
            (pt_right, self.telemetry["dist_right_cm"]),
        ]:
            beam_col = (248, 113, 113) if d_cm < 35.0 else (16, 185, 129)
            pygame.draw.line(
                self.screen, beam_col, (int(self.robot_x), int(self.robot_y)), (int(pt[0]), int(pt[1])), 2
            )
            pygame.draw.circle(self.screen, beam_col, (int(pt[0]), int(pt[1])), 4)

        # Châssis du robot différentiel
        rx, ry = int(self.robot_x), int(self.robot_y)
        act_col = ACTION_COLORS.get(self.telemetry["final_action"], (56, 189, 248))
        pygame.draw.circle(self.screen, (30, 41, 59), (rx, ry), 18)
        pygame.draw.circle(self.screen, act_col, (rx, ry), 18, 3)

        # Flèche directionnelle avant + indicateur LED alerte
        fx = rx + math.cos(self.robot_angle) * 22
        fy = ry + math.sin(self.robot_angle) * 22
        pygame.draw.line(self.screen, (248, 250, 252), (rx, ry), (int(fx), int(fy)), 4)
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
        """Dessine le tableau de bord télémétrie, caméra YOLOv8n et Arbre de Décision."""
        pygame.draw.rect(self.screen, (15, 23, 42), HUD_RECT, border_radius=10)
        pygame.draw.rect(self.screen, (51, 65, 85), HUD_RECT, width=2, border_radius=10)

        x0 = HUD_RECT.left + 16
        y = HUD_RECT.top + 10
        tel = self.telemetry
        self.ui_buttons = []

        def _draw_btn(rect: pygame.Rect, label: str, bg: tuple[int, int, int], border: tuple[int, int, int], txt_col: tuple[int, int, int], action_fn, bold: bool = False) -> None:
            pygame.draw.rect(self.screen, bg, rect, border_radius=6)
            pygame.draw.rect(self.screen, border, rect, width=1, border_radius=6)
            fnt = self.font_body if bold else self.font_small
            lbl = fnt.render(label, True, txt_col)
            self.screen.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))
            self.ui_buttons.append((rect, action_fn))

        # 1. Caméra Raspberry Pi + YOLOv8n (Live Tel / Photo importée / Cam 2D)
        if self.live_cam_active:
            is_danger = (tel["yolo_fire_conf"] >= YOLO_THRESHOLDS["fire"]) or (
                tel["yolo_smoke_conf"] >= YOLO_THRESHOLDS["smoke"]
            )
            status_txt = self.live_cam_status or "Connexion..."
            hdr_col = (248, 113, 113) if is_danger else (74, 222, 128) if "SAIN" in status_txt else (250, 204, 21)
            lat_part = f" ({tel['yolo_latency_ms']:.0f} ms)" if tel["yolo_latency_ms"] > 0 else ""
            hdr_txt = f"LIVE TEL : {status_txt[:22]}{lat_part}"
        elif self.custom_image_result is not None:
            ci = self.custom_image_result
            short_name = ci["source_name"][:14]
            is_danger = (ci["fire_conf"] >= YOLO_THRESHOLDS["fire"]) or (
                ci["smoke_conf"] >= YOLO_THRESHOLDS["smoke"]
            )
            hdr_col = (248, 113, 113) if is_danger else (74, 222, 128)
            hdr_txt = f"PHOTO ({short_name}) : {ci['verdict_text']} ({tel['yolo_latency_ms']:.0f} ms)"
        else:
            hdr_col = (56, 189, 248)
            hdr_txt = f"CAMÉRA RPi — YOLOv8n ({tel['yolo_latency_ms']:.1f} ms)"
        hdr = self.font_h2.render(hdr_txt, True, hdr_col)
        self.screen.blit(hdr, (x0, y))
        y += 21
        self.screen.blit(tel["yolo_surface"], (x0, y))
        pygame.draw.rect(self.screen, (71, 85, 105), (x0, y, 388, 150), 2)
        y += 154

        vis_line = (
            f"Smoke: {tel['yolo_smoke_conf']:.2f} | Fire: {tel['yolo_fire_conf']:.2f} "
            f"| Lissage: {tel['yolo_hits']}/{tel['yolo_window']}"
        )
        vis_col = (248, 113, 113) if tel["yolo_confirmed"] else (203, 213, 225)
        self.screen.blit(self.font_mono.render(vis_line, True, vis_col), (x0, y))
        y += 19

        # Barre proéminente Upload Photo & Caméra Téléphone Live (148 + 6 + 132 + 6 + 96 = 388)
        _draw_btn(
            pygame.Rect(x0, y, 148, 28),
            "+ Upload Photo (U)",
            bg=(2, 132, 199),
            border=(125, 211, 252),
            txt_col=(255, 255, 255),
            action_fn=self.upload_custom_photo,
        )
        _draw_btn(
            pygame.Rect(x0 + 154, y, 132, 28),
            "Stop Live (L)" if self.live_cam_active else "Cam Tel (L)",
            bg=(22, 163, 74) if self.live_cam_active else (79, 70, 229),
            border=(134, 239, 172) if self.live_cam_active else (165, 180, 252),
            txt_col=(255, 255, 255),
            action_fn=self.stop_live_camera if self.live_cam_active else lambda: setattr(self, "url_modal_open", True),
        )
        cam_active = (self.custom_image_result is not None) or self.live_cam_active
        _draw_btn(
            pygame.Rect(x0 + 292, y, 96, 28),
            "Cam 2D (C)",
            bg=(245, 158, 11) if cam_active else (30, 41, 59),
            border=(253, 224, 71) if cam_active else (71, 85, 105),
            txt_col=(15, 23, 42) if cam_active else (148, 163, 184),
            action_fn=self.clear_custom_photo,
        )
        y += 34

        # 2. Capteurs embarqués
        pygame.draw.line(self.screen, (51, 65, 85), (x0, y), (HUD_RECT.right - 16, y), 1)
        y += 6
        self.screen.blit(self.font_h2.render("CAPTEURS EMBARQUÉS (ESP8266 / Arduino)", True, (56, 189, 248)), (x0, y))
        y += 20

        # MQ-2
        mq_col = (239, 68, 68) if tel["mq2_smoke_pct"] >= 54.0 else (245, 158, 11) if tel["mq2_smoke_pct"] >= 25.0 else (34, 197, 94)
        self.screen.blit(
            self.font_body.render(f"MQ-2 Fumée : {tel['mq2_smoke_pct']:.1f}%  (ADC {tel['mq2_adc']}/1023 | seuil 54%)", True, (241, 245, 249)),
            (x0, y),
        )
        y += 17
        self._draw_bar(x0, y, 388, 11, tel["mq2_smoke_pct"] / 100.0, mq_col, thresh_frac=0.54)
        y += 17

        # DHT22
        t_col = (239, 68, 68) if tel["temp_c"] >= 55.0 else (245, 158, 11) if tel["temp_c"] >= 38.0 else (56, 189, 248)
        self.screen.blit(
            self.font_body.render(f"Température DHT22 : {tel['temp_c']:.1f} °C  (critique >= 55 °C)", True, (241, 245, 249)),
            (x0, y),
        )
        y += 17
        self._draw_bar(x0, y, 388, 11, (tel["temp_c"] - 15.0) / 85.0, t_col, thresh_frac=(55.0 - 15.0) / 85.0)
        y += 19

        # Flamme IR + Ultrasons
        ir_txt = "FLAMME IR : DÉTECTÉE !" if tel["flame_ir"] else "FLAMME IR : Aucune (OK)"
        ir_col = (248, 113, 113) if tel["flame_ir"] else (74, 222, 128)
        self.screen.blit(self.font_h2.render(ir_txt, True, ir_col), (x0, y))
        y += 20

        sonar_txt = f"HC-SR04 (cm)  |  G: {tel['dist_left_cm']:5.1f}  |  Av: {tel['dist_front_cm']:5.1f}  |  D: {tel['dist_right_cm']:5.1f}"
        self.screen.blit(self.font_mono.render(sonar_txt, True, (226, 232, 240)), (x0, y))
        y += 21

        # 3. Décision Arbre de Décision + Safety
        pygame.draw.line(self.screen, (51, 65, 85), (x0, y), (HUD_RECT.right - 16, y), 1)
        y += 6
        self.screen.blit(self.font_h2.render("IA #2 : ARBRE DE DÉCISION (MOUVEMENT)", True, (56, 189, 248)), (x0, y))
        y += 21

        act = tel["final_action"]
        badge_col = ACTION_COLORS.get(act, (100, 116, 139))
        badge_rect = pygame.Rect(x0, y, 388, 42)
        pygame.draw.rect(self.screen, badge_col, badge_rect, border_radius=8)
        act_title = self.font_h2.render(act, True, (15, 23, 42))
        act_sub = self.font_small.render(ACTION_LABELS_FR.get(act, ""), True, (15, 23, 42))
        self.screen.blit(act_title, (x0 + 12, y + 4))
        self.screen.blit(act_sub, (x0 + 12, y + 23))
        y += 48

        if tel["override_reason"]:
            self.screen.blit(self.font_small.render(tel["override_reason"], True, (251, 191, 36)), (x0, y))
        else:
            self.screen.blit(
                self.font_small.render(f"Modèle brut : {tel['tree_action']} (9 variables capteurs+YOLO)", True, (148, 163, 184)),
                (x0, y),
            )
        y += 18

        # Statut Alarme Buzzer / LED / Wi-Fi
        alarm_rect = pygame.Rect(x0, y, 388, 26)
        if tel["alarm_active"]:
            pygame.draw.rect(self.screen, (153, 27, 27), alarm_rect, border_radius=6)
            al_txt = "ALERTE ACTIVE : Buzzer ON | LED Rouge | Wi-Fi /data"
            al_col = (254, 226, 226)
        else:
            pygame.draw.rect(self.screen, (20, 83, 45), alarm_rect, border_radius=6)
            al_txt = "ÉTAT NOMINAL : Buzzer OFF | LED Verte | Surveillance"
            al_col = (220, 252, 231)
        self.screen.blit(self.font_small.render(al_txt, True, al_col), (x0 + 10, y + 5))
        y += 32

        # 4. Boutons scénarios & contrôles
        pygame.draw.line(self.screen, (51, 65, 85), (x0, y), (HUD_RECT.right - 16, y), 1)
        y += 6
        self.screen.blit(self.font_body.render("Scénarios & Contrôles (Cliquer ou Clavier) :", True, (226, 232, 240)), (x0, y))
        y += 19

        btn_w, gap = 124, 8
        row1_defs = [
            ("S1 : Patrouille", self.scenario_id == 1, (34, 197, 94), lambda: self.load_scenario(1)),
            ("S2 : Fumée", self.scenario_id == 2, (245, 158, 11), lambda: self.load_scenario(2)),
            ("S3 : Feu", self.scenario_id == 3, (239, 68, 68), lambda: self.load_scenario(3)),
        ]
        for idx, (lbl, act_flag, acol, fn) in enumerate(row1_defs):
            r = pygame.Rect(x0 + idx * (btn_w + gap), y, btn_w, 27)
            _draw_btn(
                r,
                lbl,
                bg=acol if act_flag else (30, 41, 59),
                border=(248, 250, 252) if act_flag else (71, 85, 105),
                txt_col=(15, 23, 42) if act_flag else (226, 232, 240),
                action_fn=fn,
            )
        y += 33

        row2_defs = [
            ("Reset (R)", False, (56, 189, 248), lambda: self.load_scenario(self.scenario_id)),
            ("Play" if self.paused else "Pause", self.paused, (250, 204, 21), lambda: setattr(self, "paused", not self.paused)),
            ("Mode: Manuel" if self.manual_mode else "Mode: Auto", self.manual_mode, (56, 189, 248), lambda: setattr(self, "manual_mode", not self.manual_mode)),
        ]
        for idx, (lbl, act_flag, acol, fn) in enumerate(row2_defs):
            r = pygame.Rect(x0 + idx * (btn_w + gap), y, btn_w, 25)
            _draw_btn(
                r,
                lbl,
                bg=acol if act_flag else (30, 41, 59),
                border=(248, 250, 252) if act_flag else (71, 85, 105),
                txt_col=(15, 23, 42) if act_flag else (226, 232, 240),
                action_fn=fn,
            )
        y += 31

        controls = [
            "Piloter : [8] Avancer  [2] Reculer  [4] Gauche  [6] Droite (ou Flèches)",
            "Caméra : [L] Cam Tel (DroidCam) | [U] Photo / Glisser | [C] Cam 2D",
            "Souris : [Clic G] Fumée | [Clic D] Feu | [Y] YOLO live | [S] Capture",
        ]
        for line in controls:
            self.screen.blit(self.font_small.render(line, True, (148, 163, 184)), (x0, y))
            y += 15

    def draw_url_modal(self) -> None:
        """Dessine la fenêtre modale de connexion Caméra Téléphone (DroidCam / IP Webcam)."""
        overlay = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        overlay.fill((2, 6, 23, 175))
        self.screen.blit(overlay, (0, 0))

        mw, mh = 640, 270
        mx, my = (WIN_W - mw) // 2, (WIN_H - mh) // 2
        card = pygame.Rect(mx, my, mw, mh)
        pygame.draw.rect(self.screen, (15, 23, 42), card, border_radius=12)
        pygame.draw.rect(self.screen, (56, 189, 248), card, width=2, border_radius=12)

        self.modal_buttons = []
        x_in = mx + 24
        y_cur = my + 20

        self.screen.blit(
            self.font_title.render("Connecter Caméra Téléphone (DroidCam / IP Webcam)", True, (248, 250, 252)),
            (x_in, y_cur),
        )
        y_cur += 30
        self.screen.blit(
            self.font_body.render("1. Ouvrez DroidCam sur votre tél.   2. Tapez l'IP (ex: 192.168.1.25) ou 0 (Webcam) :", True, (203, 213, 225)),
            (x_in, y_cur),
        )
        y_cur += 28

        # Champ texte éditable
        input_box = pygame.Rect(x_in, y_cur, mw - 48, 38)
        pygame.draw.rect(self.screen, (30, 41, 59), input_box, border_radius=6)
        pygame.draw.rect(self.screen, (56, 189, 248), input_box, width=2, border_radius=6)
        cursor = "|" if (time.time() % 1.0) < 0.55 else ""
        txt_show = (self.url_input_text + cursor)[-58:]
        self.screen.blit(self.font_mono.render(txt_show, True, (248, 250, 252)), (x_in + 12, y_cur + 11))
        y_cur += 52

        def _draw_modal_btn(rect: pygame.Rect, label: str, bg: tuple[int, int, int], txt_col: tuple[int, int, int], fn) -> None:
            pygame.draw.rect(self.screen, bg, rect, border_radius=6)
            pygame.draw.rect(self.screen, (148, 163, 184), rect, width=1, border_radius=6)
            lbl = self.font_small.render(label, True, txt_col)
            self.screen.blit(lbl, (rect.centerx - lbl.get_width() // 2, rect.centery - lbl.get_height() // 2))
            self.modal_buttons.append((rect, fn))

        # 3 boutons pré-remplis (DroidCam par défaut)
        presets = [
            ("DroidCam (:4747/video)", "http://192.168.1.25:4747/video"),
            ("IP Webcam (:8080/video)", "http://192.168.1.25:8080/video"),
            ("Webcam PC / USB (0)", "0"),
        ]
        pw, pgap = 190, 11
        for i, (plbl, pval) in enumerate(presets):
            r = pygame.Rect(x_in + i * (pw + pgap), y_cur, pw, 28)
            _draw_modal_btn(r, plbl, (30, 41, 59), (226, 232, 240), lambda v=pval: setattr(self, "url_input_text", v))
        y_cur += 44

        # Boutons Connecter / Annuler
        _draw_modal_btn(
            pygame.Rect(x_in + 96, y_cur, 210, 34),
            "Connecter (Entrée)",
            (22, 163, 74),
            (255, 255, 255),
            lambda: self.start_live_camera(self.url_input_text),
        )
        _draw_modal_btn(
            pygame.Rect(x_in + 324, y_cur, 170, 34),
            "Annuler (Échap)",
            (71, 85, 105),
            (248, 250, 252),
            lambda: setattr(self, "url_modal_open", False),
        )

    def render(self) -> None:
        self.draw_arena()
        self.draw_hud()
        if self.url_modal_open:
            self.draw_url_modal()
        if not self.headless:
            pygame.display.flip()

    def run_interactive(self) -> None:
        """Boucle interactive temps réel."""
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
                            pygame.K_UP,
                            pygame.K_DOWN,
                            pygame.K_LEFT,
                            pygame.K_RIGHT,
                            pygame.K_KP8,
                            pygame.K_KP2,
                            pygame.K_KP4,
                            pygame.K_KP6,
                            pygame.K_8,
                            pygame.K_4,
                            pygame.K_6,
                        )
                        if event.key == pygame.K_ESCAPE or ch == "q":
                            running = False
                        elif event.key in drive_keys or ch in ("8", "4", "6"):
                            self.manual_mode = True
                        elif event.key in (pygame.K_F1,) or (not self.manual_mode and (event.key in (pygame.K_1, pygame.K_KP1) or ch in ("1", "&"))):
                            self.load_scenario(1)
                        elif event.key in (pygame.K_F2,) or (not self.manual_mode and (event.key == pygame.K_2 or ch in ("2", "é"))):
                            self.load_scenario(2)
                        elif event.key in (pygame.K_F3,) or (not self.manual_mode and (event.key in (pygame.K_3, pygame.K_KP3) or ch in ("3", '"'))):
                            self.load_scenario(3)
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
                            out = FIGURES_DIR / f"sim_capture_s{self.scenario_id}.png"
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
                        elif event.button == 3 and ARENA_RECT.collidepoint(event.pos):
                            if self.fire_source is None:
                                self.fire_source = (float(event.pos[0]), float(event.pos[1]))
                                if self.smoke_source is None:
                                    self.smoke_source = self.fire_source
                                    self.smoke_radius = 240.0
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
        """Exécute et capture automatiquement les 3 scénarios pour validation & dossier."""
        FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        LOG_JSON.parent.mkdir(parents=True, exist_ok=True)

        configs = [
            (1, "sim_scenario1_patrol.png", 125, None),
            (2, "sim_scenario2_smoke_alert.png", 220, lambda t: t["final_action"] == "STOP_ALERT" and t["yolo_confirmed"]),
            (3, "sim_scenario3_fire_retreat.png", 120, lambda t: t["final_action"] == "RETREAT_SAFE" and t["yolo_confirmed"] and self.tick_count >= 12),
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
            logs.append(
                {
                    "scenario_id": sid,
                    "scenario_name": self.scenario_name,
                    "steps_executed": self.tick_count,
                    "screenshot": str(out_img.relative_to(ROOT)).replace("\\", "/"),
                    "dist_front_cm": t["dist_front_cm"],
                    "dist_left_cm": t["dist_left_cm"],
                    "dist_right_cm": t["dist_right_cm"],
                    "mq2_smoke_pct": t["mq2_smoke_pct"],
                    "mq2_adc": t["mq2_adc"],
                    "flame_ir": t["flame_ir"],
                    "temp_c": t["temp_c"],
                    "scene_key": t["scene_key"],
                    "yolo_smoke_conf": t["yolo_smoke_conf"],
                    "yolo_fire_conf": t["yolo_fire_conf"],
                    "yolo_hits": f"{t['yolo_hits']}/{t['yolo_window']}",
                    "yolo_confirmed": t["yolo_confirmed"],
                    "tree_action": t["tree_action"],
                    "final_action": t["final_action"],
                    "alarm_active": t["alarm_active"],
                }
            )
            print(
                f"Scénario {sid} capturé ({self.tick_count} pas) -> {t['final_action']} | "
                f"MQ2={t['mq2_smoke_pct']}% IR={t['flame_ir']} YOLO=({t['yolo_smoke_conf']}/{t['yolo_fire_conf']}) | {filename}"
            )

        LOG_JSON.write_text(json.dumps(logs, indent=2, ensure_ascii=False), encoding="utf-8")
        pygame.quit()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulateur 2D Robot Depthinkers")
    parser.add_argument(
        "--record-scenarios",
        action="store_true",
        help="Exécute les 3 scénarios en mode headless et génère les captures + JSON.",
    )
    parser.add_argument(
        "--camera",
        default=None,
        help="URL caméra téléphone (ex: 192.168.1.25 pour DroidCam :4747/video) ou index webcam (0).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    sim = RobotSimulator(headless=args.record_scenarios)
    if args.camera is not None:
        sim.start_live_camera(args.camera)
    if args.record_scenarios:
        sim.record_scenarios()
    else:
        sim.run_interactive()


if __name__ == "__main__":
    main()
