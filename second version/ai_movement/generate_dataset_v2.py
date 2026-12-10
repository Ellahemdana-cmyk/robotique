"""Génération du dataset Physics-Informed v2 (6 000 échantillons, 12 variables).

Enrichit les 9 variables de la v1 (3× HC-SR04 compensées Laplace, MQ-2, Flamme IR,
DHT22, 3 sorties YOLOv8n) avec 3 grandeurs issues directement des lois physiques :
- `smoke_grad_mag` : norme du gradient de Fick ||∇C|| [%/m] (chimiotaxie panache caché)
- `smoke_rate_dt`  : variation temporelle dC/dt [%/s] (détection précoce montée gaz)
- `thermal_flux_kw_m2` : flux radiatif de Stefan-Boltzmann q_rad [kW/m²] (anticipation)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_CSV = ROOT / "data" / "robot_movement_dataset_v2.csv"

FEATURE_COLUMNS_V2 = [
    "dist_front_cm",
    "dist_left_cm",
    "dist_right_cm",
    "mq2_smoke_pct",
    "flame_ir",
    "temp_c",
    "yolo_smoke_conf",
    "yolo_fire_conf",
    "yolo_offset_x",
    "smoke_grad_mag",
    "smoke_rate_dt",
    "thermal_flux_kw_m2",
]

CLASS_ORDER = [
    "PATROL_FORWARD",
    "TURN_LEFT",
    "TURN_RIGHT",
    "APPROACH_SMOKE",
    "STOP_ALERT",
    "RETREAT_SAFE",
]


def classify_physical_state_v2(row: dict[str, float]) -> str:
    """Règle physique Physics-Informed (Stefan-Boltzmann + Fick + capteurs/vision)."""
    df = row["dist_front_cm"]
    dl = row["dist_left_cm"]
    dr = row["dist_right_cm"]
    mq2 = row["mq2_smoke_pct"]
    ir = row["flame_ir"]
    temp = row["temp_c"]
    ys = row["yolo_smoke_conf"]
    yf = row["yolo_fire_conf"]
    grad = row["smoke_grad_mag"]
    dcdt = row["smoke_rate_dt"]
    qrad = row["thermal_flux_kw_m2"]

    # 1. Danger critique ou flux radiatif Stefan-Boltzmann >= 1.20 kW/m² -> Recul anticipé
    if (
        (ir == 1 and df < 85.0)
        or temp >= 55.0
        or qrad >= 1.20
        or (mq2 >= 75.0 and yf >= 0.35)
        or (yf >= 0.50 and df < 90.0)
    ):
        return "RETREAT_SAFE"

    # 2. Danger confirmé à distance sûre -> Arrêt & Alerte
    if (
        (mq2 >= 54.0 and ys >= 0.30)
        or yf >= 0.35
        or (ir == 1 and df >= 85.0)
        or mq2 >= 72.0
    ):
        return "STOP_ALERT"

    # 3. Évitement prioritaire obstacle très proche avant approche lointaine
    if df < 35.0:
        return "TURN_LEFT" if dl >= dr else "TURN_RIGHT"

    # 4. Suspicion précoce ou gradient de Fick / montée dC/dt -> Approche guidée ∇C
    if (25.0 <= mq2 < 54.0 or ys >= 0.30 or grad >= 12.0 or dcdt >= 3.5) and df >= 42.0:
        return "APPROACH_SMOKE"

    # 5. Voie libre -> Patrouille
    return "PATROL_FORWARD"


def _sample_patrol(rng: np.random.Generator) -> dict[str, float]:
    return {
        "dist_front_cm": float(rng.uniform(42.0, 295.0)),
        "dist_left_cm": float(rng.uniform(22.0, 295.0)),
        "dist_right_cm": float(rng.uniform(22.0, 295.0)),
        "mq2_smoke_pct": float(rng.uniform(5.0, 23.0)),
        "flame_ir": 0.0,
        "temp_c": float(rng.uniform(19.0, 33.0)),
        "yolo_smoke_conf": float(rng.choice([0.0, rng.uniform(0.02, 0.24)], p=[0.65, 0.35])),
        "yolo_fire_conf": float(rng.choice([0.0, rng.uniform(0.01, 0.20)], p=[0.78, 0.22])),
        "yolo_offset_x": float(rng.uniform(-0.85, 0.85)),
        "smoke_grad_mag": float(rng.uniform(0.0, 7.5)),
        "smoke_rate_dt": float(rng.uniform(-1.5, 2.2)),
        "thermal_flux_kw_m2": float(rng.uniform(0.0, 0.12)),
    }


def _sample_turn(rng: np.random.Generator, prefer_left: bool) -> dict[str, float]:
    if prefer_left:
        dl = float(rng.uniform(55.0, 280.0))
        dr = float(rng.uniform(8.0, min(dl - 12.0, 120.0)))
    else:
        dr = float(rng.uniform(55.0, 280.0))
        dl = float(rng.uniform(8.0, min(dr - 12.0, 120.0)))

    ys = float(rng.uniform(0.30, 0.78)) if rng.random() < 0.18 else float(rng.uniform(0.0, 0.25))
    return {
        "dist_front_cm": float(rng.uniform(6.0, 33.5)),
        "dist_left_cm": dl,
        "dist_right_cm": dr,
        "mq2_smoke_pct": float(rng.uniform(6.0, 44.0)),
        "flame_ir": 0.0,
        "temp_c": float(rng.uniform(19.0, 36.0)),
        "yolo_smoke_conf": ys,
        "yolo_fire_conf": float(rng.uniform(0.0, 0.20)),
        "yolo_offset_x": float(rng.uniform(-0.9, 0.9)),
        "smoke_grad_mag": float(rng.uniform(0.5, 18.0)),
        "smoke_rate_dt": float(rng.uniform(-1.0, 4.0)),
        "thermal_flux_kw_m2": float(rng.uniform(0.0, 0.65)),
    }


def _sample_approach(rng: np.random.Generator) -> dict[str, float]:
    mode = int(rng.integers(0, 4))
    if mode == 0:
        mq2 = float(rng.uniform(27.0, 52.0))
        ys = float(rng.uniform(0.04, 0.26))
        grad = float(rng.uniform(8.0, 28.0))
        dcdt = float(rng.uniform(0.5, 7.0))
    elif mode == 1:
        mq2 = float(rng.uniform(14.0, 48.0))
        ys = float(rng.uniform(0.32, 0.78))
        grad = float(rng.uniform(5.0, 25.0))
        dcdt = float(rng.uniform(0.0, 6.0))
    elif mode == 2:
        mq2 = float(rng.uniform(27.0, 52.0))
        ys = float(rng.uniform(0.32, 0.72))
        grad = float(rng.uniform(10.0, 34.0))
        dcdt = float(rng.uniform(1.5, 9.0))
    else:
        # Mode pure chimiotaxie Fick : MQ-2 encore faible (< 24%) mais fort gradient ∇C ou montée rapide dC/dt
        mq2 = float(rng.uniform(15.5, 23.5))
        ys = float(rng.uniform(0.0, 0.22))
        if rng.random() < 0.6:
            grad = float(rng.uniform(14.0, 38.0))
            dcdt = float(rng.uniform(1.0, 8.0))
        else:
            grad = float(rng.uniform(6.0, 20.0))
            dcdt = float(rng.uniform(4.2, 11.5))

    return {
        "dist_front_cm": float(rng.uniform(46.0, 270.0)),
        "dist_left_cm": float(rng.uniform(35.0, 260.0)),
        "dist_right_cm": float(rng.uniform(35.0, 260.0)),
        "mq2_smoke_pct": mq2,
        "flame_ir": 0.0,
        "temp_c": float(rng.uniform(23.0, 40.0)),
        "yolo_smoke_conf": ys,
        "yolo_fire_conf": float(rng.uniform(0.0, 0.24)),
        "yolo_offset_x": float(rng.uniform(-0.85, 0.85)),
        "smoke_grad_mag": grad,
        "smoke_rate_dt": dcdt,
        "thermal_flux_kw_m2": float(rng.uniform(0.0, 0.90)),
    }


def _sample_stop_alert(rng: np.random.Generator) -> dict[str, float]:
    mode = int(rng.integers(0, 4))
    df = float(rng.uniform(92.0, 260.0))
    mq2 = float(rng.uniform(25.0, 68.0))
    ir = 0.0
    ys = float(rng.uniform(0.15, 0.85))
    yf = float(rng.uniform(0.0, 0.30))
    qrad = float(rng.uniform(0.05, 0.88))

    if mode == 0:
        mq2 = float(rng.uniform(55.5, 70.5))
        ys = float(rng.uniform(0.33, 0.94))
        df = float(rng.uniform(48.0, 220.0))
        qrad = float(rng.uniform(0.05, 0.45))
    elif mode == 1:
        yf = float(rng.uniform(0.37, 0.88))
        df = float(rng.uniform(96.0, 250.0))
        mq2 = float(rng.uniform(22.0, 70.0))
        qrad = float(rng.uniform(0.35, 1.02))
    elif mode == 2:
        ir = 1.0
        df = float(rng.uniform(92.0, 210.0))
        yf = float(rng.uniform(0.25, 0.48))
        qrad = float(rng.uniform(0.45, 1.05))
    else:
        mq2 = float(rng.uniform(73.5, 95.0))
        yf = float(rng.uniform(0.0, 0.28))
        df = float(rng.uniform(45.0, 200.0))
        qrad = float(rng.uniform(0.05, 0.60))

    return {
        "dist_front_cm": df,
        "dist_left_cm": float(rng.uniform(35.0, 250.0)),
        "dist_right_cm": float(rng.uniform(35.0, 250.0)),
        "mq2_smoke_pct": mq2,
        "flame_ir": ir,
        "temp_c": float(rng.uniform(28.0, 50.0)),
        "yolo_smoke_conf": ys,
        "yolo_fire_conf": yf,
        "yolo_offset_x": float(rng.uniform(-0.75, 0.75)),
        "smoke_grad_mag": float(rng.uniform(8.0, 42.0)),
        "smoke_rate_dt": float(rng.uniform(0.2, 12.0)),
        "thermal_flux_kw_m2": qrad,
    }


def _sample_retreat(rng: np.random.Generator) -> dict[str, float]:
    mode = int(rng.integers(0, 5))
    df = float(rng.uniform(22.0, 82.0))
    mq2 = float(rng.uniform(40.0, 94.0))
    ir = 0.0
    temp = float(rng.uniform(34.0, 51.0))
    yf = float(rng.uniform(0.10, 0.90))
    qrad = float(rng.uniform(1.30, 4.20))

    if mode == 0:
        ir = 1.0
        df = float(rng.uniform(18.0, 80.0))
        temp = float(rng.uniform(38.0, 84.0))
        qrad = float(rng.uniform(1.40, 4.50))
    elif mode == 1:
        temp = float(rng.uniform(57.0, 93.0))
        mq2 = float(rng.uniform(45.0, 95.0))
        df = float(rng.uniform(24.0, 150.0))
        qrad = float(rng.uniform(1.25, 3.80))
    elif mode == 2:
        mq2 = float(rng.uniform(76.5, 97.0))
        yf = float(rng.uniform(0.37, 0.95))
        df = float(rng.uniform(28.0, 140.0))
        qrad = float(rng.uniform(1.10, 3.40))
    elif mode == 3:
        yf = float(rng.uniform(0.53, 0.96))
        df = float(rng.uniform(22.0, 86.0))
        qrad = float(rng.uniform(1.35, 3.90))
    else:
        # Anticipation thermique Stefan-Boltzmann (q_rad >= 1.30 kW/m² avant que T n'atteigne 55 °C ou que l'IR déclenche)
        temp = float(rng.uniform(34.0, 51.5))
        ir = 0.0
        mq2 = float(rng.uniform(35.0, 66.0))
        yf = float(rng.uniform(0.15, 0.34))
        df = float(rng.uniform(45.0, 120.0))
        qrad = float(rng.uniform(1.32, 3.60))

    return {
        "dist_front_cm": df,
        "dist_left_cm": float(rng.uniform(28.0, 230.0)),
        "dist_right_cm": float(rng.uniform(28.0, 230.0)),
        "mq2_smoke_pct": mq2,
        "flame_ir": ir,
        "temp_c": temp,
        "yolo_smoke_conf": float(rng.uniform(0.25, 0.94)),
        "yolo_fire_conf": yf,
        "yolo_offset_x": float(rng.uniform(-0.7, 0.7)),
        "smoke_grad_mag": float(rng.uniform(12.0, 52.0)),
        "smoke_rate_dt": float(rng.uniform(1.0, 16.0)),
        "thermal_flux_kw_m2": qrad,
    }


def add_sensor_noise_v2(row: dict[str, float], rng: np.random.Generator) -> dict[str, float]:
    noisy = dict(row)
    noisy["dist_front_cm"] = float(np.clip(row["dist_front_cm"] + rng.normal(0, 1.3), 4.0, 300.0))
    noisy["dist_left_cm"] = float(np.clip(row["dist_left_cm"] + rng.normal(0, 1.3), 4.0, 300.0))
    noisy["dist_right_cm"] = float(np.clip(row["dist_right_cm"] + rng.normal(0, 1.3), 4.0, 300.0))
    noisy["mq2_smoke_pct"] = float(np.clip(row["mq2_smoke_pct"] + rng.normal(0, 1.6), 0.0, 100.0))
    noisy["temp_c"] = float(np.clip(row["temp_c"] + rng.normal(0, 0.55), 16.0, 98.0))
    noisy["yolo_smoke_conf"] = float(np.clip(row["yolo_smoke_conf"] + rng.normal(0, 0.024), 0.0, 1.0))
    noisy["yolo_fire_conf"] = float(np.clip(row["yolo_fire_conf"] + rng.normal(0, 0.024), 0.0, 1.0))
    noisy["yolo_offset_x"] = float(np.clip(row["yolo_offset_x"] + rng.normal(0, 0.03), -1.0, 1.0))
    noisy["flame_ir"] = int(round(row["flame_ir"]))
    noisy["smoke_grad_mag"] = float(np.clip(row["smoke_grad_mag"] + rng.normal(0, 0.7), 0.0, 65.0))
    noisy["smoke_rate_dt"] = float(np.clip(row["smoke_rate_dt"] + rng.normal(0, 0.35), -8.0, 25.0))
    noisy["thermal_flux_kw_m2"] = float(np.clip(row["thermal_flux_kw_m2"] + rng.normal(0, 0.04), 0.0, 6.0))
    return noisy


def generate_dataset_v2(samples_per_class: int = 1000, seed: int = 42) -> pd.DataFrame:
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
        while collected < samples_per_class and attempts < samples_per_class * 25:
            attempts += 1
            latent = sampler()
            if classify_physical_state_v2(latent) != target_cls:
                continue
            noisy = add_sensor_noise_v2(latent, rng)
            noisy["action"] = target_cls
            rows.append(noisy)
            collected += 1

        if collected < samples_per_class:
            raise RuntimeError(f"Génération insuffisante pour {target_cls}: {collected}/{samples_per_class}")

    df = pd.DataFrame(rows)
    for col in ["dist_front_cm", "dist_left_cm", "dist_right_cm", "mq2_smoke_pct", "temp_c", "smoke_grad_mag", "smoke_rate_dt"]:
        df[col] = df[col].round(2)
    for col in ["yolo_smoke_conf", "yolo_fire_conf", "yolo_offset_x", "thermal_flux_kw_m2"]:
        df[col] = df[col].round(4)

    return df.sample(frac=1.0, random_state=seed).reset_index(drop=True)


def main() -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df = generate_dataset_v2(samples_per_class=1000, seed=42)
    df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    print(f"Dataset v2 Physics-Informed généré : {OUTPUT_CSV} ({len(df)} lignes, {df.shape[1]} colonnes)")
    print(df["action"].value_counts().reindex(CLASS_ORDER))


if __name__ == "__main__":
    main()
