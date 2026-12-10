"""Modèles de lois physiques appliqués au robot détecteur de fumée & feu (v2).

Cinq lois physiques intégrées avec effet positif mesurable :
1. Diffusion-Advection 2D de Fick (Neumann sur murs) & Chimiotaxie (gradient ∇C).
2. Rayonnement thermique de Stefan-Boltzmann & Loi de refroidissement de Newton.
3. Acoustique des ultrasons HC-SR04 (Loi de Laplace : c(T) = 331.3 + 0.606 * T).
4. Dynamique de Newton (m * dv/dt = F - b*v) & Champs de potentiels artificiels (1/d²).
5. Modèle électromécanique moteur DC (Loi d'Ohm) & autonomie batterie LiPo (SoC).
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pygame

SIGMA_SB = 5.670374419e-8  # Constante de Stefan-Boltzmann [W / (m^2 * K^4)]


class FickAdvectionDiffusion2D:
    """Résout ∂C/∂t = D ∇²C - v·∇C - k*C + S sur grille 2D avec murs étanches (Neumann)."""

    def __init__(
        self,
        arena_rect: pygame.Rect,
        obstacles: Iterable[pygame.Rect],
        cell_px: int = 12,
        cm_per_px: float = 0.65,
        D: float = 0.012,
        wind: tuple[float, float] = (0.06, 0.015),
        decay: float = 0.018,
    ) -> None:
        self.arena_rect = pygame.Rect(arena_rect)
        self.obstacles = [pygame.Rect(o) for o in obstacles]
        self.cell_px = int(cell_px)
        self.cm_per_px = float(cm_per_px)
        self.dx_m = self.cell_px * self.cm_per_px / 100.0  # ~0.078 m/cellule
        self.D = float(D)
        self.wind = (float(wind[0]), float(wind[1]))
        self.decay = float(decay)

        self.nx = max(8, int(math.ceil(self.arena_rect.width / self.cell_px)))
        self.ny = max(8, int(math.ceil(self.arena_rect.height / self.cell_px)))

        # Masque fluide : False à l'intérieur des obstacles fixes -> flux nul (Neumann ∂C/∂n = 0)
        self.fluid = np.ones((self.nx, self.ny), dtype=bool)
        for ix in range(self.nx):
            cx = self.arena_rect.left + (ix + 0.5) * self.cell_px
            for iy in range(self.ny):
                cy = self.arena_rect.top + (iy + 0.5) * self.cell_px
                for obs in self.obstacles:
                    if obs.collidepoint(cx, cy):
                        self.fluid[ix, iy] = False
                        break

        self.fx_open = self.fluid[:-1, :] & self.fluid[1:, :]
        self.fy_open = self.fluid[:, :-1] & self.fluid[:, 1:]

        self.conc = np.zeros((self.nx, self.ny), dtype=np.float64)
        self.source_cell: tuple[int, int] | None = None
        self.source_strength = 0.0
        self.ambient_pct = 12.0
        self.wind_enabled = True

    def _px_to_grid(self, x_px: float, y_px: float) -> tuple[float, float]:
        gx = (x_px - self.arena_rect.left) / self.cell_px - 0.5
        gy = (y_px - self.arena_rect.top) / self.cell_px - 0.5
        return (
            float(np.clip(gx, 0.0, self.nx - 1.001)),
            float(np.clip(gy, 0.0, self.ny - 1.001)),
        )

    def reset(self) -> None:
        self.conc.fill(0.0)

    def set_wind(self, vx: float, vy: float, enabled: bool = True) -> None:
        self.wind = (float(vx), float(vy))
        self.wind_enabled = bool(enabled)

    def set_source(self, pos_px: tuple[float, float] | None, strength: float = 1.0) -> None:
        if pos_px is None or strength <= 0.0:
            self.source_cell = None
            self.source_strength = 0.0
            return
        gxf, gyf = self._px_to_grid(pos_px[0], pos_px[1])
        ix = int(np.clip(round(gxf), 0, self.nx - 1))
        iy = int(np.clip(round(gyf), 0, self.ny - 1))
        # Si la cellule exacte tombe dans un obstacle, prend la cellule fluide la plus proche
        if not self.fluid[ix, iy]:
            best = (ix, iy)
            best_d = 1e9
            for jx in range(max(0, ix - 3), min(self.nx, ix + 4)):
                for jy in range(max(0, iy - 3), min(self.ny, iy + 4)):
                    if self.fluid[jx, jy]:
                        d = (jx - ix) ** 2 + (jy - iy) ** 2
                        if d < best_d:
                            best_d = d
                            best = (jx, jy)
            ix, iy = best
        self.source_cell = (ix, iy)
        self.source_strength = float(strength)

    def step(self, dt_s: float = 0.12, n_sub: int = 2) -> None:
        """Intégration explicite stable CFL avec conditions de Neumann sur murs et cloisons."""
        if self.source_cell is None and float(np.max(self.conc)) < 1e-4:
            self.conc.fill(0.0)
            return

        # Échelle de diffusion physique accélérée pour propagation réaliste à l'échelle d'une pièce (~15-30 s)
        d_eff = max(self.D * 4.2, 1e-6)
        vx = (self.wind[0] * 0.85) if self.wind_enabled else 0.0
        vy = (self.wind[1] * 0.85) if self.wind_enabled else 0.0

        # Sous-pas adaptatif garantissant r <= 0.16 < 0.25 et CFL_adv <= 0.25 < 1.0
        max_dt_diff = 0.16 * (self.dx_m ** 2) / d_eff
        v_max = max(abs(vx), abs(vy), 1e-6)
        max_dt_adv = 0.25 * self.dx_m / v_max
        req_sub = int(math.ceil(max(dt_s, 1e-4) / min(max_dt_diff, max_dt_adv)))
        steps = max(int(n_sub), req_sub)
        sub_dt = dt_s / steps
        inv_dx = 1.0 / self.dx_m
        k_loss = max(0.014, self.decay * 0.75)

        c = self.conc
        for _ in range(steps):
            # 1. Injection source gaussienne locale (rayon ~1 cellule)
            if self.source_cell is not None:
                sx, sy = self.source_cell
                for ox in (-1, 0, 1):
                    for oy in (-1, 0, 1):
                        jx, jy = sx + ox, sy + oy
                        if 0 <= jx < self.nx and 0 <= jy < self.ny and self.fluid[jx, jy]:
                            w = 1.0 if (ox == 0 and oy == 0) else 0.35
                            c[jx, jy] = min(1.0, c[jx, jy] + 0.18 * self.source_strength * w * sub_dt * 12.0)

            # 2. Flux diffusifs de Fick (-D * dC/dx) uniquement entre cellules fluides ouvertes
            flux_diff_x = np.zeros((self.nx - 1, self.ny), dtype=np.float64)
            flux_diff_x[self.fx_open] = -d_eff * (c[1:, :] - c[:-1, :])[self.fx_open] * inv_dx

            flux_diff_y = np.zeros((self.nx, self.ny - 1), dtype=np.float64)
            flux_diff_y[self.fy_open] = -d_eff * (c[:, 1:] - c[:, :-1])[self.fy_open] * inv_dx

            # 3. Flux advectifs Upwind (v * C) nuls aux parois
            flux_adv_x = np.zeros((self.nx - 1, self.ny), dtype=np.float64)
            if vx >= 0.0:
                flux_adv_x[self.fx_open] = vx * c[:-1, :][self.fx_open]
            else:
                flux_adv_x[self.fx_open] = vx * c[1:, :][self.fx_open]

            flux_adv_y = np.zeros((self.nx, self.ny - 1), dtype=np.float64)
            if vy >= 0.0:
                flux_adv_y[self.fy_open] = vy * c[:, :-1][self.fy_open]
            else:
                flux_adv_y[self.fy_open] = vy * c[:, 1:][self.fy_open]

            tot_x = flux_diff_x + flux_adv_x
            tot_y = flux_diff_y + flux_adv_y

            div = np.zeros_like(c)
            div[:-1, :] += tot_x * inv_dx
            div[1:, :] -= tot_x * inv_dx
            div[:, :-1] += tot_y * inv_dx
            div[:, 1:] -= tot_y * inv_dx

            # Bilan conservatif + dissipation douce + ventilation légère aux bords extérieurs de la pièce
            c = c - sub_dt * (div + k_loss * c)
            c[0, :] *= math.exp(-0.4 * sub_dt)
            c[-1, :] *= math.exp(-0.4 * sub_dt)
            c[:, 0] *= math.exp(-0.4 * sub_dt)
            c[:, -1] *= math.exp(-0.4 * sub_dt)
            c = np.where(self.fluid, np.clip(c, 0.0, 1.0), 0.0)
            if self.source_cell is not None:
                sx, sy = self.source_cell
                c[sx, sy] = max(c[sx, sy], min(1.0, 0.96 * self.source_strength))

        self.conc = c

    def prewarm(self, steps: int = 110, dt_s: float = 0.25) -> None:
        """Pré-établit le panache de fumée autour des cloisons dès le chargement du scénario."""
        for _ in range(steps):
            self.step(dt_s=dt_s, n_sub=2)

    def _interp_conc(self, x_px: float, y_px: float) -> float:
        gxf, gyf = self._px_to_grid(x_px, y_px)
        ix0 = int(math.floor(gxf))
        iy0 = int(math.floor(gyf))
        ix1 = min(self.nx - 1, ix0 + 1)
        iy1 = min(self.ny - 1, iy0 + 1)
        fx = gxf - ix0
        fy = gyf - iy0

        pts = [(ix0, iy0, (1 - fx) * (1 - fy)), (ix1, iy0, fx * (1 - fy)), (ix0, iy1, (1 - fx) * fy), (ix1, iy1, fx * fy)]
        val = 0.0
        w_sum = 0.0
        for px, py, w in pts:
            if self.fluid[px, py]:
                val += w * self.conc[px, py]
                w_sum += w
        return float(val / w_sum) if w_sum > 1e-6 else 0.0

    def sample_concentration(self, x_px: float, y_px: float, tick_count: int = 0) -> float:
        """Retourne la lecture MQ-2 (%) dans [12.0, 99.0] avec léger bruit naturel de fond."""
        c_norm = self._interp_conc(x_px, y_px)
        base = self.ambient_pct + 1.2 * math.sin(tick_count * 0.08)
        mq2 = base + 86.0 * (c_norm ** 0.55 if c_norm > 0.0 else 0.0)
        return float(np.clip(mq2, 10.0, 99.0))

    def sample_gradient(self, x_px: float, y_px: float) -> tuple[float, float, float]:
        """Calcule le gradient local ∇C = (dC/dx, dC/dy, ||∇C||) en [%/m] en évitant les murs."""
        step_px = max(float(self.cell_px), 8.0)
        step_m = 2.0 * step_px * self.cm_per_px / 100.0
        c0 = self.sample_concentration(x_px, y_px, 0)

        def _dir_grad(dx_p: float, dy_p: float, axis_step_m: float) -> float:
            # Sonde à droite/gauche en prenant un demi-pas si un mur bloque un côté
            gxf_p, gyf_p = self._px_to_grid(x_px + dx_p, y_px + dy_p)
            gxf_m, gyf_m = self._px_to_grid(x_px - dx_p, y_px - dy_p)
            ok_p = self.fluid[int(round(gxf_p)), int(round(gyf_p))]
            ok_m = self.fluid[int(round(gxf_m)), int(round(gyf_m))]
            if ok_p and ok_m:
                cp = self.sample_concentration(x_px + dx_p, y_px + dy_p, 0)
                cm = self.sample_concentration(x_px - dx_p, y_px - dy_p, 0)
                return (cp - cm) / axis_step_m
            if ok_p:
                cp = self.sample_concentration(x_px + dx_p, y_px + dy_p, 0)
                return (cp - c0) / (0.5 * axis_step_m)
            if ok_m:
                cm = self.sample_concentration(x_px - dx_p, y_px - dy_p, 0)
                return (c0 - cm) / (0.5 * axis_step_m)
            return 0.0

        gx = _dir_grad(step_px, 0.0, step_m)
        gy = _dir_grad(0.0, step_px, step_m)
        mag = math.hypot(gx, gy)
        return float(gx), float(gy), float(mag)

    def render_surface(self) -> pygame.Surface:
        """Rend le champ 2D de concentration Fick en Surface RGBA semi-transparente."""
        w, h = self.arena_rect.width, self.arena_rect.height
        # Tableau (ny, nx) -> RGBA léger pour ne pas freiner les FPS
        alpha_grid = np.clip((self.conc.T ** 0.55) * 195.0, 0.0, 195.0).astype(np.uint8)
        rgb_grid = np.zeros((self.ny, self.nx, 4), dtype=np.uint8)
        # Dégradé gris bleuté -> ambre léger aux fortes concentrations
        ratio = np.clip(self.conc.T, 0.0, 1.0)
        rgb_grid[..., 0] = (148 + 75 * ratio).astype(np.uint8)
        rgb_grid[..., 1] = (163 - 30 * ratio).astype(np.uint8)
        rgb_grid[..., 2] = (184 - 90 * ratio).astype(np.uint8)
        rgb_grid[..., 3] = np.where(self.fluid.T & (alpha_grid > 4), alpha_grid, 0)

        small = pygame.image.frombuffer(rgb_grid.tobytes(), (self.nx, self.ny), "RGBA")
        return pygame.transform.smoothscale(small, (w, h))


class ThermalRadiationModel:
    """Loi de Stefan-Boltzmann (flux radiatif) + Loi de refroidissement de Newton."""

    def __init__(
        self,
        t_amb_c: float = 23.5,
        t_fire_k: float = 950.0,
        emissivity: float = 0.85,
        fire_area_m2: float = 0.22,
        tau_thermal_s: float = 4.5,
        q_crit_kw_m2: float = 1.2,
    ) -> None:
        self.t_amb_c = float(t_amb_c)
        self.t_fire_k = float(t_fire_k)
        self.emissivity = float(emissivity)
        self.fire_area_m2 = float(fire_area_m2)
        self.tau_thermal_s = float(tau_thermal_s)
        self.q_crit_kw_m2 = float(q_crit_kw_m2)

    @property
    def radiated_power_w(self) -> float:
        t_amb_k = self.t_amb_c + 273.15
        return self.emissivity * SIGMA_SB * self.fire_area_m2 * (self.t_fire_k ** 4 - t_amb_k ** 4)

    def radiative_flux_kw_m2(self, dist_m: float | None, line_of_sight_clear: bool = True) -> float:
        """Flux radiatif reçu q_rad [kW/m²] = ε·σ·A·(Tf⁴ - Tamb⁴) / (4π r²)."""
        if dist_m is None or not math.isfinite(dist_m):
            return 0.0
        r = max(float(dist_m), 0.18)
        atten = 1.0 if line_of_sight_clear else 0.04
        q_w_m2 = (self.radiated_power_w / (4.0 * math.pi * (r ** 2))) * atten
        return float(q_w_m2 / 1000.0)

    def critical_distance_m(self, q_limit_kw_m2: float | None = None) -> float:
        """Distance critique analytique où q_rad = q_crit."""
        q_lim_w = max((q_limit_kw_m2 or self.q_crit_kw_m2) * 1000.0, 1.0)
        return float(math.sqrt(self.radiated_power_w / (4.0 * math.pi * q_lim_w)))

    def equilibrium_temp_c(self, smoke_pct: float, q_rad_kw_m2: float) -> float:
        t_smoke = max(0.0, float(smoke_pct) - 15.0) * 0.14
        t_rad = float(q_rad_kw_m2) * 24.0
        return float(np.clip(self.t_amb_c + t_smoke + t_rad, 16.0, 130.0))

    def step_chassis_temp(
        self,
        t_current_c: float,
        smoke_pct: float,
        q_rad_kw_m2: float,
        dt_s: float = 0.03,
    ) -> float:
        """Intégration analytique exacte de dT/dt = -(T - T_eq) / tau (Loi de Newton)."""
        t_eq = self.equilibrium_temp_c(smoke_pct, q_rad_kw_m2)
        alpha = math.exp(-max(dt_s, 0.0) / max(self.tau_thermal_s, 1e-3))
        t_next = t_eq + (float(t_current_c) - t_eq) * alpha
        return float(np.clip(t_next, 16.0, 110.0))

    def time_to_overheat_s(
        self, t_current_c: float, t_eq_c: float, t_limit_c: float = 55.0
    ) -> float:
        """Temps restant estimé avant d'atteindre t_limit_c (inf si sûr)."""
        if t_current_c >= t_limit_c:
            return 0.0
        if t_eq_c <= t_limit_c + 1e-6:
            return float("inf")
        ratio = (t_eq_c - t_limit_c) / max(t_eq_c - t_current_c, 1e-6)
        return float(max(0.0, -self.tau_thermal_s * math.log(ratio)))


class UltrasonicAcousticsModel:
    """Correction thermique de la célérité du son (Laplace : c(T) = 331.3 + 0.606 * T)."""

    def __init__(self, t_ref_c: float = 20.0) -> None:
        self.t_ref_c = float(t_ref_c)

    @staticmethod
    def speed_of_sound(temp_c: float) -> float:
        return float(331.3 + 0.606 * float(temp_c))

    def simulate_naive_reading(self, true_dist_cm: float, air_temp_c: float) -> float:
        """Mesure brute d'un HC-SR04 calibré à 20 °C quand l'air ambiant est à air_temp_c."""
        c_ref = self.speed_of_sound(self.t_ref_c)
        c_air = self.speed_of_sound(air_temp_c)
        return float(np.clip(float(true_dist_cm) * (c_ref / c_air), 2.0, 300.0))

    def compensate_reading(self, naive_dist_cm: float, measured_temp_c: float) -> float:
        """Corrige la distance ultrasonore à partir de la température mesurée."""
        c_ref = self.speed_of_sound(self.t_ref_c)
        c_meas = self.speed_of_sound(measured_temp_c)
        return float(np.clip(float(naive_dist_cm) * (c_meas / c_ref), 2.0, 300.0))


class NewtonDynamicsAndPotentialField:
    """Dynamique inertielle (2e loi de Newton) + Champs de potentiels artificiels (1/d²)."""

    def __init__(
        self,
        mass_kg: float = 1.4,
        inertia: float = 0.025,
        b_v: float = 2.8,
        b_w: float = 0.08,
        f_max: float = 3.2,
        v_max_mps: float = 0.45,
        omega_max_rps: float = 2.8,
    ) -> None:
        self.mass_kg = float(mass_kg)
        self.inertia = float(inertia)
        self.b_v = float(b_v)
        self.b_w = float(b_w)
        self.f_max = float(f_max)
        self.v_max_mps = float(v_max_mps)
        self.omega_max_rps = float(omega_max_rps)

    @property
    def a_max_mps2(self) -> float:
        return self.f_max / max(self.mass_kg, 0.1)

    def braking_distance_cm(self, v_mps: float) -> float:
        """Distance physique minimale de freinage : d = v² / (2 * a_max)."""
        return float(((float(v_mps) ** 2) / (2.0 * self.a_max_mps2)) * 100.0)

    def potential_field_guidance(
        self,
        d_left_cm: float,
        d_front_cm: float,
        d_right_cm: float,
        robot_angle_rad: float,
        grad_xy: tuple[float, float],
        q_rad_kw_m2: float,
        fire_vec_xy: tuple[float, float] | None,
        action: str,
        tick_count: int = 0,
    ) -> tuple[float, float, tuple[float, float]]:
        """Calcule la commande cible (v_mps, omega_rps) et le vecteur force monde (fx, fy)."""
        if action == "STOP_ALERT":
            return 0.0, 0.0, (0.0, 0.0)

        ux, uy = math.cos(robot_angle_rad), math.sin(robot_angle_rad)
        # Base avant/attraction selon l'action décidée par l'Arbre v2
        if action in ("PATROL_FORWARD", "APPROACH_SMOKE"):
            base_v = 0.40 if action == "PATROL_FORWARD" else 0.34
            fx_att, fy_att = base_v * ux, base_v * uy
            gx, gy = grad_xy
            g_mag = math.hypot(gx, gy)
            if g_mag >= 4.0:
                # Chimiotaxie : suit ∇C (Fick) pondéré par sa norme
                w_chem = min(0.55, 0.20 + 0.025 * g_mag)
                fx_att += w_chem * (gx / g_mag)
                fy_att += w_chem * (gy / g_mag)
            elif action == "PATROL_FORWARD":
                # Légère composante sinusoïdale d'exploration
                turn_hint = 0.05 * math.sin(tick_count * 0.03)
                fx_att += -uy * turn_hint
                fy_att += ux * turn_hint
        elif action in ("TURN_LEFT", "TURN_RIGHT"):
            sign = -1.0 if action == "TURN_LEFT" else 1.0
            v_rot = -0.10 if d_front_cm < 24.0 else 0.06
            fx_att, fy_att = v_rot * ux + sign * 0.32 * (-uy), v_rot * uy + sign * 0.32 * ux
        elif action == "RETREAT_SAFE":
            if fire_vec_xy is not None and math.hypot(*fire_vec_xy) > 1e-3:
                dx_f, dy_f = fire_vec_xy
                d_f = math.hypot(dx_f, dy_f)
                # Répulsion directe loin de la flamme
                fx_att = -0.42 * (dx_f / d_f)
                fy_att = -0.42 * (dy_f / d_f)
            else:
                fx_att, fy_att = -0.35 * ux, -0.35 * uy
        else:
            fx_att, fy_att = 0.0, 0.0

        # Force répulsive Coulomb 1/d² sur les 3 cônes ultrasons (seuil d0 = 70 cm)
        d0_m = 0.70
        fx_rep, fy_rep = 0.0, 0.0
        for d_cm, rel_deg in ((d_left_cm, -42.0), (d_front_cm, 0.0), (d_right_cm, 42.0)):
            d_m = max(d_cm / 100.0, 0.08)
            if d_m < d0_m:
                ray_ang = robot_angle_rad + math.radians(rel_deg)
                mag = 0.022 * ((1.0 / (d_m ** 2)) - (1.0 / (d0_m ** 2)))
                mag = min(mag, 0.95)
                fx_rep -= mag * math.cos(ray_ang)
                fy_rep -= mag * math.sin(ray_ang)

        # Répulsion thermique supplémentaire si q_rad approche du seuil critique
        if fire_vec_xy is not None and q_rad_kw_m2 > 0.75:
            dx_f, dy_f = fire_vec_xy
            d_f = max(math.hypot(dx_f, dy_f), 1.0)
            f_th = min(0.65, 0.25 * q_rad_kw_m2)
            fx_rep -= f_th * (dx_f / d_f)
            fy_rep -= f_th * (dy_f / d_f)

        fx_tot = fx_att + fx_rep
        fy_tot = fy_att + fy_rep

        # Projection en repère robot (avance / rotation)
        v_proj = fx_tot * ux + fy_tot * uy
        lat_proj = -fx_tot * uy + fy_tot * ux

        if action in ("TURN_LEFT", "TURN_RIGHT"):
            sign = -1.0 if action == "TURN_LEFT" else 1.0
            omega_target = sign * 2.15 + 0.55 * lat_proj
            v_target = float(np.clip(v_proj, -0.16, 0.14))
        elif action == "RETREAT_SAFE":
            # En recul sécurité, tolère marche arrière directe sans demi-tour lent
            v_target = float(np.clip(v_proj, -0.38, 0.35))
            omega_target = float(np.clip(1.6 * lat_proj if v_proj >= 0.0 else -0.6 * lat_proj, -1.6, 1.6))
        else:
            desired_ang = math.atan2(fy_tot, fx_tot) if math.hypot(fx_tot, fy_tot) > 1e-4 else robot_angle_rad
            ang_err = (desired_ang - robot_angle_rad + math.pi) % (2 * math.pi) - math.pi
            omega_target = float(np.clip(2.4 * ang_err, -self.omega_max_rps, self.omega_max_rps))
            # Réduit la vitesse dans les virages serrés et selon d_front (freinage physique)
            turn_scale = max(0.18, math.cos(min(abs(ang_err), math.pi / 2)))
            brake_margin = min(1.0, max(0.0, (d_front_cm - (14.0 + self.braking_distance_cm(self.v_max_mps))) / 32.0))
            v_target = float(np.clip(math.hypot(fx_tot, fy_tot) * turn_scale * max(0.20, brake_margin), 0.0, self.v_max_mps))
            if d_front_cm < 18.0:
                v_target = -0.14

        return (
            float(np.clip(v_target, -self.v_max_mps, self.v_max_mps)),
            float(np.clip(omega_target, -self.omega_max_rps, self.omega_max_rps)),
            (float(fx_tot), float(fy_tot)),
        )

    def step_dynamics(
        self,
        v_mps: float,
        omega_rps: float,
        v_target: float,
        omega_target: float,
        dt_s: float = 0.03,
    ) -> tuple[float, float, float, float]:
        """Intègre m dv/dt = F_motor - b_v*v et I dω/dt = τ - b_w*ω."""
        f_req = self.b_v * v_target + 6.5 * (v_target - v_mps)
        f_motor = float(np.clip(f_req, -self.f_max, self.f_max))
        accel = (f_motor - self.b_v * v_mps) / self.mass_kg
        v_new = float(np.clip(v_mps + accel * dt_s, -self.v_max_mps, self.v_max_mps))

        tau_req = self.b_w * omega_target + 0.26 * (omega_target - omega_rps)
        tau_max = 0.35
        tau = float(np.clip(tau_req, -tau_max, tau_max))
        alpha_w = (tau - self.b_w * omega_rps) / self.inertia
        omega_new = float(np.clip(omega_rps + alpha_w * dt_s, -self.omega_max_rps, self.omega_max_rps))
        return v_new, omega_new, f_motor, float(accel)


class ElectromechanicalPowerModel:
    """Loi d'Ohm moteur DC (pertes Joule I²R + puissance mécanique) & autonomie LiPo."""

    def __init__(
        self,
        v_bat: float = 7.4,
        cap_mah: float = 2200.0,
        p_logic_w: float = 5.5,
        r_arm_ohm: float = 1.15,
    ) -> None:
        self.v_bat = float(v_bat)
        self.cap_mah = float(cap_mah)
        self.total_wh = (self.v_bat * self.cap_mah) / 1000.0  # ~16.28 Wh
        self.p_logic_w = float(p_logic_w)  # RPi + ESP8266 + capteurs (sur rail séparé)
        self.r_arm_ohm = float(r_arm_ohm)
        self.reset()

    def reset(self) -> None:
        self.energy_wh = 0.0
        self.peak_current_a = 0.0
        self.last_force_n = 0.0
        self.elapsed_s = 0.0

    def step(self, f_motor_n: float, v_mps: float, accel_mps2: float, dt_s: float = 0.03) -> dict:
        df = abs(float(f_motor_n) - self.last_force_n)
        self.last_force_n = float(f_motor_n)

        # Courant moteur : couple proportionnel à F + appel de pointe sur inversion brutale
        i_load = 0.65 * abs(float(f_motor_n)) + 0.22 * abs(float(accel_mps2)) + 0.35 * min(df, 4.0)
        i_idle = 0.08 if abs(float(v_mps)) > 1e-3 else 0.02
        i_motor = float(np.clip(i_idle + i_load, 0.02, 5.5))

        p_mech = abs(float(f_motor_n) * float(v_mps))
        p_joule = (i_motor ** 2) * self.r_arm_ohm
        p_motor_elec = max(p_mech + p_joule, i_motor * 1.4)
        p_total_w = self.p_logic_w + p_motor_elec
        i_total_a = self.p_logic_w / self.v_bat + i_motor

        dt_h = max(dt_s, 0.0) / 3600.0
        self.energy_wh += p_total_w * dt_h
        self.elapsed_s += max(dt_s, 0.0)
        self.peak_current_a = max(self.peak_current_a, i_total_a)

        soc_pct = float(np.clip(100.0 * (1.0 - self.energy_wh / self.total_wh), 0.0, 100.0))
        rem_wh = max(0.0, self.total_wh - self.energy_wh)
        est_autonomy_min = (rem_wh / max(p_total_w, 0.5)) * 60.0

        return {
            "current_a": round(i_total_a, 2),
            "motor_current_a": round(i_motor, 2),
            "power_w": round(p_total_w, 2),
            "energy_mwh": round(self.energy_wh * 1000.0, 2),
            "soc_pct": round(soc_pct, 2),
            "peak_current_a": round(self.peak_current_a, 2),
            "est_autonomy_min": round(est_autonomy_min, 1),
        }
