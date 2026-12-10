# Dossier Technique v2 — Intégration de Modèles de Lois Physiques (`Depthinkers`)

> **ESPRIT — 4e année Ingénierie IA (`G2 - 4IA4`) | Module : Robotique et IA | Encadrant : M. Bilel Charfi**
> **Architecture autonome :** dossier `second version/` (réutilisant le `.venv` commun sans modifier `first version/`).

---

## 1. Philosophie Physics-Informed & Axes Retenus vs Écartés

Chaque phénomène critique du problème de détection d'incendie obéit à une loi physique réelle. Au lieu d'accumuler des règles empiriques fragiles ou de surcharger le simulateur avec des modèles inutiles en boucle fermée, nous avons retenu **5 axes physiques à impact positif direct et mesurable** :

| Axe Physique | Modèle retenu (SI) | Effet positif concret |
|---|---|---|
| **1. Transport de fumée & Chimiotaxie** | **Loi de Fick 2D** ($\partial C/\partial t = D\nabla^2 C - \vec{v}\cdot\nabla C - kC$) + Neumann sur cloisons + gradient $\nabla C$ | La fumée contourne les murs ; le robot localise un **foyer caché derrière une cloison (S4)** en **46 pas** (vs échec v1) |
| **2. Transfert thermique radiatif** | **Stefan–Boltzmann** ($q_{\text{rad}} = \varepsilon\sigma A_f (T_f^4 - T_{\text{amb}}^4)/(4\pi r^2)$) + **Refroidissement de Newton** | Calcule $r_{\text{crit}} = 0.75\;\text{m}$ ; déclenche `RETREAT_SAFE` **avant** surchauffe (`Tmax = 53,24 °C` vs `60,32 °C`, **-7,08 °C**) |
| **3. Acoustique des ultrasons HC-SR04** | **Loi de Laplace** ($c(T) = 331.3 + 0.606\,T$) et compensation $d_{\text{corr}} = d_{\text{brut}}\cdot c(T)/c(20\,^\circ\text{C})$ | Élimine le biais systématique dans l'air chaud d'incendie (`9,73 cm / 8,11 %` à `70 °C` → **`0,0 cm / 0,0 %`**) |
| **4. Mécanique & Évitement** | **2e loi de Newton** ($m\dot{v} = F - bv$, $d_{\text{frein}} = v^2/(2a_{\max})$) + **Champs de potentiels** ($1/d^2$) | Trajectoires lisses sans blocages ni chocs (`6` chocs v1 → **`0` choc** sur 450 pas) et marge de freinage adaptative |
| **5. Énergie moteurs & LiPo** | **Loi d'Ohm moteur DC** ($P_{\text{elec}} = P_{\text{log}} + P_{\text{méca}} + I^2 R_{\text{arm}}$) & suivi SoC | Suppression des pics d'inversion brutale → **`-20,1 %`** de courant crête (`5.67 A` → `4.53 A`) et **`-20,7 %`** d'énergie |

### Axes volontairement hors périmètre (justifiés)
- **CFD Navier–Stokes 3D complète** : coût CPU prohibitif qui casserait le temps réel (`35 FPS` sur PC / Raspberry Pi) sans bénéfice décisionnel sur un plancher 2D.
- **Mécanique pneu/sol glissement complexe** : inutile sur robot différentiel lent indoor (`v_max = 0.45 m/s`) où l'inertie + amortissement visqueux de Newton capture déjà l'essentiel de la dynamique.
- **Cinétique chimique de combustion multi-espèces** : hors du périmètre capteurs (`MQ-2`, `IR`, `DHT22`).

- **Schéma global d'architecture v2 :** [figures/physics_laws_architecture.png](figures/physics_laws_architecture.png)

---

## 2. Résultats IA #2 Physics-Informed (`12 variables` vs `v1 9 variables`)

L'ajout de **3 variables directement issues des lois physiques** (`smoke_grad_mag`, `smoke_rate_dt`, `thermal_flux_kw_m2`) aux 9 variables capteurs+YOLOv8n (avec distances HC-SR04 compensées Laplace) a été évalué sur `robot_movement_dataset_v2.csv` (**6 000 échantillons**, `1 000`/classe, split stratifié `80/20` + CV 5-fold) :

| Modèle évalué (`n_test = 1 200`) | Accuracy Test | CV 5-fold | Recall Sécurité (`Retreat/Stop`) | Recall Approche (`∇C`) | Latence | Taille |
|---|---:|---:|---:|---:|---:|---:|
| Baseline Arbre v1 (9 var. sans physique) | `94,25 %` | `94,03 %` | `94,25 %` | `90,50 %` | `252,8 µs` | `20,0 Ko` |
| **Arbre v2 Physics-Informed (`12` var., `24` feuilles)** | **`98,75 %`** (**+4,50 pts**) | **`99,12 %`** | **`99,50 %`** (**+5,25 pts**) | **`97,00 %`** (**+6,50 pts**) | **`211,8 µs`** | **`8,5 Ko`** |
| MLP Physics-Informed (`MinMaxScaler` + 64-32) | `99,75 %` | `99,72 %` | `99,50 %` | `99,50 %` | `401,7 µs` | `112,7 Ko` |
| Random Forest v2 (50 arbres, `depth=8`) | `99,42 %` | `99,57 %` | `100,00 %` | `98,00 %` | `3 749,9 µs` | `941,3 Ko` |
| KNN v2 (`k=5`, `MinMaxScaler`) | `97,08 %` | `97,02 %` | `97,25 %` | `92,50 %` | `1 501,8 µs` | `1 033,4 Ko` |

- **Doublement vertueux de la physique :** grâce au pouvoir discriminant de $q_{\text{rad}}$ (`21,4 %` d'importance) et de $\|\nabla C\|$ (`18,3 %`) + `dC/dt` (`0,5 %`) = **`40,27 %` de contribution totale**, l'Arbre v2 gagne **+4,50 pts d'Accuracy** et **+5,25 pts de Recall Sécurité**, tout en divisant sa complexité par presque 2 (`24` feuilles, `8,85 Ko` en bundle `.joblib` contre `46` feuilles en v1).
- Voir [figures/dt_v2_physics_impact.png](figures/dt_v2_physics_impact.png) et [figures/dt_v2_feature_importance.png](figures/dt_v2_feature_importance.png).

---

## 3. Benchmark A/B Quantitatif (`Physique OFF` vs `Physique ON`)

Script reproductible : `second version/simulation/benchmark_physics_ab.py` (`data/physics_ab_benchmark.json`, figure [figures/physics_ab_comparison.png](figures/physics_ab_comparison.png)) :

1. **Axe 1 — Fick 2D & Chimiotaxie (Scénario 4 Foyer Caché derrière cloison, 240 pas) :**
   - `v1 (OFF)` : Foyer **non découvert** (`discovered = False`, finit à `426,0 cm`, `MQ-2 = 14,0 %`).
   - `v2 (ON)` : Foyer **localisé et confirmé visuellement par YOLOv8n en `46` pas** (`80,2 cm`, `MQ-2 = 53,3 %`, `|grad C| = 38,5 %/m`).
2. **Axe 2 — Protection Thermique Stefan–Boltzmann (Exposition latérale hors lobe IR `±30°`, 180 pas) :**
   - `v1 (OFF)` : Recul tardif au pas `38` → châssis surchauffe jusqu'à **`60,32 °C`** (`>= 55 °C`).
   - `v2 (ON)` : Recul immédiat dès le pas `1` (`q_rad >= 1,2 kW/m²`) → **`Tmax = 53,24 °C`** (**`-7,08 °C`**, reste sous le seuil critique).
3. **Axe 3 — Correction Acoustique de Laplace (`@70 °C`, obstacle `120 cm`) :**
   - `v1 (OFF)` : Mesure sous-estimée de **`9,73 cm` (`8,11 %` d'erreur)**.
   - `v2 (ON)` : Erreur ramenée à **`0,0 cm` (`0,0 %`)**.
4. **Axe 4 — Stabilité de Navigation Newton + Champs de Potentiels (`S1`, 450 pas) :**
   - `v1 (OFF)` : **`6` chocs / contacts muraux** (`marge min = 12,9 cm`).
   - `v2 (ON)` : **`0` choc mur** (`marge min = 26,7 cm`).
5. **Axe 5 — Consommation Électrique Loi d'Ohm & LiPo (`S1`, 450 pas) :**
   - `v1 (OFF)` : `I_crête = 5,67 A`, `Énergie = 85,60 mWh`.
   - `v2 (ON)` : `I_crête = 4,53 A` (**`-20,1 %`**), `Énergie = 67,88 mWh` (**`-20,7 %`**).

---

## 4. Scénarios Validés dans le Simulateur v2 (`robot_sim_v2.py`)

| Scénario | Pas | Mesures finales | Décision finale | Capture |
|---|---:|---|---|---|
| **S1 : Patrouille (Newton + Potentiels)** | `125` | `MQ2=11,3 %`, `v=+0,36 m/s`, `0` choc | `PATROL_FORWARD` | [sim_v2_s1_patrol.png](figures/sim_v2_s1_patrol.png) |
| **S2 : Fumée (Fick 2D + YOLOv8n)** | `25` | `MQ2=54,7 %`, `gradC=44,6 %/m`, YOLO `10/10` | `STOP_ALERT` | [sim_v2_s2_fick_smoke.png](figures/sim_v2_s2_fick_smoke.png) |
| **S3 : Feu (Stefan-B. + Laplace)** | `6` | `q_rad=1,19 kW/m²`, `c(T)=364,2 m/s (biais 0 cm)`, `Tmax=29,7 °C` | `RETREAT_SAFE` | [sim_v2_s3_stefan_fire.png](figures/sim_v2_s3_stefan_fire.png) |
| **S4 : Foyer Caché (Fick `grad C`)** | `46` | `MQ2=53,3 %`, `gradC=38,5 %/m`, feu vu YOLO, `0` choc | `STOP_ALERT` | [sim_v2_s4_hidden_gradient.png](figures/sim_v2_s4_hidden_gradient.png) |

---

## 5. Document comparatif dédié V1 vs V2 (`Optimisations`)

Pour une matrice détaillée poste par poste entre `first version/` et `second version/` (gains IA #2, compacité embarquée, preuve A/B des 5 lois physiques, scénarios `S1`–`S4` et non-régression), consulter le document comparatif dédié :
- [Comparaison_V1_vs_V2_Optimisations_Depthinkers.md](Comparaison_V1_vs_V2_Optimisations_Depthinkers.md) | [Comparaison_V1_vs_V2_Optimisations_Depthinkers.pdf](Comparaison_V1_vs_V2_Optimisations_Depthinkers.pdf) | [Comparaison_V1_vs_V2_Optimisations_Depthinkers.docx](Comparaison_V1_vs_V2_Optimisations_Depthinkers.docx)
