"""Génération du jeu de données capteurs + vision pour l'Arbre de Décision (mouvement).

Produit 6 000 échantillons physiquement réalistes (6 classes équilibrées × 1 000)
combinant 6 grandeurs capteurs (3× HC-SR04, MQ-2, Flamme IR, DHT22) et 3 sorties
vision YOLOv8n (confiance smoke, confiance fire, décalage horizontal offset_x).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_CSV = ROOT / "data" / "robot_movement_dataset.csv"

FEATURE_COLUMNS = [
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

CLASS_ORDER = [
    "PATROL_FORWARD",
    "TURN_LEFT",
    "TURN_RIGHT",
    "APPROACH_SMOKE",
    "STOP_ALERT",
    "RETREAT_SAFE",
]


def classify_physical_state(row: dict[str, float]) -> str:
    """Règle physique de référence définissant l'action sûre du robot."""
    df = row["dist_front_cm"]
    dl = row["dist_left_cm"]
    dr = row["dist_right_cm"]
    mq2 = row["mq2_smoke_pct"]
    ir = row["flame_ir"]
    temp = row["temp_c"]
    ys = row["yolo_smoke_conf"]
    yf = row["yolo_fire_conf"]

    # 1. Danger critique proche -> recul immédiat
    if (
        (ir == 1 and df < 85.0)
        or temp >= 55.0
        or (mq2 >= 75.0 and yf >= 0.35)
        or (yf >= 0.50 and df < 90.0)
    ):
        return "RETREAT_SAFE"

    # 2. Danger confirmé à distance sûre -> arrêt & alerte
    if (
        (mq2 >= 54.0 and ys >= 0.30)
        or yf >= 0.35
        or (ir == 1 and df >= 85.0)
        or mq2 >= 72.0
    ):
        return "STOP_ALERT"

    # 3. Suspicion précoce -> approche prudente pour lever le doute
    if (25.0 <= mq2 < 54.0 or ys >= 0.30) and df >= 45.0:
        return "APPROACH_SMOKE"

    # 4. Évitement d'obstacle avant
    if df < 35.0:
        return "TURN_LEFT" if dl >= dr else "TURN_RIGHT"

    # 5. Voie libre -> patrouille normale
    return "PATROL_FORWARD"


def _sample_patrol(rng: np.random.Generator) -> dict[str, float]:
    return {
        "dist_front_cm": float(rng.uniform(38.0, 295.0)),
        "dist_left_cm": float(rng.uniform(20.0, 295.0)),
        "dist_right_cm": float(rng.uniform(20.0, 295.0)),
        "mq2_smoke_pct": float(rng.uniform(4.0, 23.5)),
        "flame_ir": 0.0,
        "temp_c": float(rng.uniform(19.0, 34.0)),
        "yolo_smoke_conf": float(rng.choice([0.0, rng.uniform(0.02, 0.24)], p=[0.65, 0.35])),
        "yolo_fire_conf": float(rng.choice([0.0, rng.uniform(0.01, 0.22)], p=[0.78, 0.22])),
        "yolo_offset_x": float(rng.uniform(-0.85, 0.85)),
    }


def _sample_turn(rng: np.random.Generator, prefer_left: bool) -> dict[str, float]:
    # Obstacles latéraux asymétriques réalistes (murs, coins, couloirs)
    if prefer_left:
        dl = float(rng.uniform(55.0, 280.0))
        dr = float(rng.uniform(8.0, min(dl - 12.0, 120.0)))
    else:
        dr = float(rng.uniform(55.0, 280.0))
        dl = float(rng.uniform(8.0, min(dr - 12.0, 120.0)))

    # 20% des évitements ont lieu alors qu'une fumée lointaine est visible à la caméra
    ys = (
        float(rng.uniform(0.30, 0.82))
        if rng.random() < 0.20
        else float(rng.uniform(0.0, 0.26))
    )
    return {
        "dist_front_cm": float(rng.uniform(6.0, 33.5)),
        "dist_left_cm": dl,
        "dist_right_cm": dr,
        "mq2_smoke_pct": float(rng.uniform(5.0, 42.0)),
        "flame_ir": 0.0,
        "temp_c": float(rng.uniform(19.0, 36.0)),
        "yolo_smoke_conf": ys,
        "yolo_fire_conf": float(rng.uniform(0.0, 0.20)),
        "yolo_offset_x": float(rng.uniform(-0.9, 0.9)),
    }


def _sample_approach(rng: np.random.Generator) -> dict[str, float]:
    mode = int(rng.integers(0, 3))
    if mode == 0:
        # MQ-2 monte légèrement (fumée diffuse) sans confirmation YOLO forte
        mq2 = float(rng.uniform(26.5, 52.5))
        ys = float(rng.uniform(0.05, 0.28))
    elif mode == 1:
        # Vision détecte un début de panache loin devant avant saturation MQ-2
        mq2 = float(rng.uniform(14.0, 48.0))
        ys = float(rng.uniform(0.32, 0.78))
    else:
        # Les deux montent modérément sous le seuil critique
        mq2 = float(rng.uniform(27.0, 52.0))
        ys = float(rng.uniform(0.32, 0.72))

    return {
        "dist_front_cm": float(rng.uniform(48.0, 270.0)),
        "dist_left_cm": float(rng.uniform(35.0, 260.0)),
        "dist_right_cm": float(rng.uniform(35.0, 260.0)),
        "mq2_smoke_pct": mq2,
        "flame_ir": 0.0,
        "temp_c": float(rng.uniform(23.0, 42.0)),
        "yolo_smoke_conf": ys,
        "yolo_fire_conf": float(rng.uniform(0.0, 0.26)),
        "yolo_offset_x": float(rng.uniform(-0.85, 0.85)),
    }


def _sample_stop_alert(rng: np.random.Generator) -> dict[str, float]:
    mode = int(rng.integers(0, 4))
    df = float(rng.uniform(92.0, 260.0))
    mq2 = float(rng.uniform(25.0, 68.0))
    ir = 0.0
    ys = float(rng.uniform(0.15, 0.85))
    yf = float(rng.uniform(0.0, 0.30))

    if mode == 0:
        # Confirmation croisée MQ-2 >= 54% et YOLOv8n smoke >= 0.30
        mq2 = float(rng.uniform(55.0, 71.0))
        ys = float(rng.uniform(0.33, 0.94))
        df = float(rng.uniform(45.0, 220.0))
    elif mode == 1:
        # Feu visible par caméra à distance sûre (>= 92 cm)
        yf = float(rng.uniform(0.37, 0.88))
        df = float(rng.uniform(93.0, 250.0))
        mq2 = float(rng.uniform(20.0, 70.0))
    elif mode == 2:
        # Flamme IR détectée à distance sûre (>= 88 cm)
        ir = 1.0
        df = float(rng.uniform(88.0, 210.0))
        yf = float(rng.uniform(0.25, 0.48))
    else:
        # Fumée dense seule au-dessus de 72% (sans feu critique simultané)
        mq2 = float(rng.uniform(73.5, 96.0))
        yf = float(rng.uniform(0.0, 0.30))
        df = float(rng.uniform(40.0, 200.0))

    return {
        "dist_front_cm": df,
        "dist_left_cm": float(rng.uniform(30.0, 250.0)),
        "dist_right_cm": float(rng.uniform(30.0, 250.0)),
        "mq2_smoke_pct": mq2,
        "flame_ir": ir,
        "temp_c": float(rng.uniform(28.0, 52.0)),
        "yolo_smoke_conf": ys,
        "yolo_fire_conf": yf,
        "yolo_offset_x": float(rng.uniform(-0.75, 0.75)),
    }


def _sample_retreat(rng: np.random.Generator) -> dict[str, float]:
    mode = int(rng.integers(0, 4))
    df = float(rng.uniform(18.0, 82.0))
    mq2 = float(rng.uniform(40.0, 95.0))
    ir = 0.0
    temp = float(rng.uniform(32.0, 52.0))
    yf = float(rng.uniform(0.10, 0.90))

    if mode == 0:
        ir = 1.0
        df = float(rng.uniform(15.0, 82.0))
        temp = float(rng.uniform(36.0, 85.0))
    elif mode == 1:
        temp = float(rng.uniform(56.5, 94.0))
        mq2 = float(rng.uniform(45.0, 96.0))
        df = float(rng.uniform(20.0, 150.0))
    elif mode == 2:
        mq2 = float(rng.uniform(76.5, 98.0))
        yf = float(rng.uniform(0.37, 0.95))
        df = float(rng.uniform(25.0, 140.0))
    else:
        yf = float(rng.uniform(0.53, 0.96))
        df = float(rng.uniform(20.0, 87.0))

    return {
        "dist_front_cm": df,
        "dist_left_cm": float(rng.uniform(25.0, 230.0)),
        "dist_right_cm": float(rng.uniform(25.0, 230.0)),
        "mq2_smoke_pct": mq2,
        "flame_ir": ir,
        "temp_c": temp,
        "yolo_smoke_conf": float(rng.uniform(0.25, 0.95)),
        "yolo_fire_conf": yf,
        "yolo_offset_x": float(rng.uniform(-0.7, 0.7)),
    }


def add_sensor_noise(row: dict[str, float], rng: np.random.Generator) -> dict[str, float]:
    """Ajoute un bruit réaliste de mesure capteur aux observations."""
    noisy = dict(row)
    noisy["dist_front_cm"] = float(np.clip(row["dist_front_cm"] + rng.normal(0, 1.4), 4.0, 300.0))
    noisy["dist_left_cm"] = float(np.clip(row["dist_left_cm"] + rng.normal(0, 1.4), 4.0, 300.0))
    noisy["dist_right_cm"] = float(np.clip(row["dist_right_cm"] + rng.normal(0, 1.4), 4.0, 300.0))
    noisy["mq2_smoke_pct"] = float(np.clip(row["mq2_smoke_pct"] + rng.normal(0, 1.8), 0.0, 100.0))
    noisy["temp_c"] = float(np.clip(row["temp_c"] + rng.normal(0, 0.6), 16.0, 98.0))
    noisy["yolo_smoke_conf"] = float(np.clip(row["yolo_smoke_conf"] + rng.normal(0, 0.025), 0.0, 1.0))
    noisy["yolo_fire_conf"] = float(np.clip(row["yolo_fire_conf"] + rng.normal(0, 0.025), 0.0, 1.0))
    noisy["yolo_offset_x"] = float(np.clip(row["yolo_offset_x"] + rng.normal(0, 0.03), -1.0, 1.0))
    noisy["flame_ir"] = int(round(row["flame_ir"]))
    return noisy


def generate_dataset(samples_per_class: int = 1000, seed: int = 42) -> pd.DataFrame:
    """Génère un dataset stratifié et bruité de 6 000 échantillons."""
    rng = np.random.default_rng(seed)
    samplers = {
        "PATROL_FORWARD": lambda: _sample_patrol(rng),
        "TURN_LEFT": lambda: _sample_turn(rng, prefer_left=True),
        "TURN_RIGHT": lambda: _sample_turn(rng, prefer_left=False),
        "APPROACH_SMOKE": lambda: _sample_approach(rng),
        "STOP_ALERT": lambda: _sample_stop_alert(rng),
        "RETREAT_SAFE": lambda: _sample_retreat(rng),
    }

    rows: list[dict] = []
    for target_cls in CLASS_ORDER:
        sampler = samplers[target_cls]
        collected = 0
        attempts = 0
        while collected < samples_per_class and attempts < samples_per_class * 20:
            attempts += 1
            latent = sampler()
            if classify_physical_state(latent) != target_cls:
                continue
            noisy = add_sensor_noise(latent, rng)
            noisy["action"] = target_cls
            rows.append(noisy)
            collected += 1

        if collected < samples_per_class:
            raise RuntimeError(f"Génération insuffisante pour {target_cls}: {collected}/{samples_per_class}")

    df = pd.DataFrame(rows)
    for col in ["dist_front_cm", "dist_left_cm", "dist_right_cm", "mq2_smoke_pct", "temp_c"]:
        df[col] = df[col].round(2)
    for col in ["yolo_smoke_conf", "yolo_fire_conf", "yolo_offset_x"]:
        df[col] = df[col].round(4)

    df = df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return df


def main() -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df = generate_dataset(samples_per_class=1000, seed=42)
    df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    print(f"Dataset généré : {OUTPUT_CSV} ({len(df)} lignes, {df.shape[1]} colonnes)")
    print(df["action"].value_counts().reindex(CLASS_ORDER))


if __name__ == "__main__":
    main()
