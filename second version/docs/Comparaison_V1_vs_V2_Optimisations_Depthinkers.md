# Comparaison V1 vs V2 — Ce qui a été optimisé (`Depthinkers`)

> **ESPRIT — 4e année Ingénierie IA (`G2 - 4IA4`) | Module : Robotique et IA | Encadrant : M. Bilel Charfi**
> **Périmètre comparé :** `first version/` (**V1 — référence conservée intacte**) vs `second version/` (**V2 — approche *Physics-Informed***)
> **Environnement :** `.venv` Python commun à la racine | **Surcoût matériel :** **0 DT** (optimisation 100 % logicielle)

---

## Synthèse exécutive — Les 6 optimisations majeures

Le passage de la **V1** à la **V2** ne remplace ni le matériel ni le détecteur visuel `YOLOv8n` déjà validé : il injecte **5 lois physiques réelles** ([`physics/physical_laws.py`](../physics/physical_laws.py), `554` lignes) dans l'environnement simulé, la calibration des capteurs et l'arbre de décision. Résultat :

1. **Découverte d'un foyer caché derrière une cloison (Scénario 4) :** impossible en V1 (`240+` pas, `426,0 cm`, échec), localisé et confirmé visuellement par YOLOv8n en **`46` pas** en V2 (`80,2 cm`, `MQ-2 = 53,3 %`, `0` choc) grâce à la diffusion-advection de **Fick 2D** et à la chimiotaxie `grad(C)`.
2. **Protection thermique proactive (Stefan–Boltzmann) :** en exposition latérale hors lobe IR (`±30°`), `RETREAT_SAFE` est déclenché dès le **pas `1`** (contre le pas `38` en V1), abaissant le pic thermique châssis de **`60,32 °C` à `53,24 °C` (`-7,08 °C`)** et évitant le franchissement du seuil critique `55 °C`.
3. **Suppression du biais acoustique HC-SR04 dans l'air chaud (Laplace) :** erreur de distance à `70 °C` (cible `120 cm`) ramenée de **`9,73 cm` (`8,11 %`) à `0,0 cm` (`0,0 %`)**.
4. **Navigation sans collision & freinage dynamique (Newton + Potentiels) :** sur `450` pas en Scénario 1, les contacts muraux chutent de **`6` chocs (`12,9 cm` marge min) à `0` choc (`26,7 cm` marge min)**.
5. **Sobriété énergétique (Loi d'Ohm & LiPo) :** le lissage des commandes supprime les pointes d'inversion moteur → **`-20,1 %`** de courant crête (`5,67 A -> 4,53 A`) et **`-20,7 %`** d'énergie consommée (`85,60 -> 67,88 mWh` sur 450 pas).
6. **IA #2 plus précise ET ~2× plus compacte :** sur le jeu de test physique réaliste (`n = 1 200`), l'Accuracy passe de **`94,25 %` à `98,75 %` (`+4,50 pts`)** et le Recall Sécurité de **`94,25 %` à `99,50 %` (`+5,25 pts`)**, tout en réduisant l'arbre embarqué de **`46` à `24` feuilles (`-47,8 %`)** et le code C Arduino de **`206` à `114` lignes (`-44,7 %`)**.

![Synthèse V1 vs V2](figures/v1_vs_v2_optimization_summary.png)

---

## 1. Matrice comparative globale (`first version/` vs `second version/`)

| Axe d'ingénierie | V1 (`first version/`) | V2 (`second version/`) | Gain / Évolution mesurée |
|---|---|---|---|
| **Modèle de fumée** | Halo radial statique `1/d` sans obstacles ni gradient | **Loi de Fick 2D** + advection vent + conditions de **Neumann** aux murs | Contourne les murs ; guide via `grad(C)` (S4 trouvé en `46` pas) |
| **Risque thermique** | DHT22 passif + seuil tardif `>= 55 °C` / IR frontal `±30°` | **Stefan–Boltzmann** (`q_rad`, `r_crit = 0,75 m`) + refroidissement de **Newton** | Anticipation dès pas `1` ; **`-7,08 °C`** sur châssis (`60,32 -> 53,24 °C`) |
| **Ultrasons HC-SR04** | Distance géométrique idéale à `c = 343 m/s` fixe | **Loi de Laplace** `c(T) = 331,3 + 0,606·T` + compensation temps réel | Erreur `@70 °C` (`120 cm`) : **`9,73 cm` (`8,11 %`) → `0,0 cm`** |
| **Cinématique & évitement** | Pas cinématiques directs ; marge fixe `35 cm` | **2e loi de Newton** (`m·dv/dt = F - bv`), freinage `v²/(2a_max)`, potentiels `1/d²` | **`6` chocs -> `0` choc** (S1 `450` pas) ; marge `12,9 -> 26,7 cm` |
| **Énergie & autonomie** | Aucun suivi électrique / batterie | **Loi d'Ohm moteur DC** (`P_log + P_méca + I²R`) + état de charge LiPo **SoC (%)** | **`-20,1 %`** courant crête (`5,67 -> 4,53 A`) ; **`-20,7 %`** énergie |
| **Variables IA #2 (Arbre)** | `9` variables capteurs + YOLO (`robot_movement_dataset.csv`) | **`12` variables** (`+ ||grad C||`, `dC/dt`, `q_rad`) + ultrasons compensés | Part physique = **`40,27 %`** ; Accuracy **`+4,50 pts`** sur dataset v2 |
| **Empreinte IA embarquée** | `46` feuilles, `14.95 Ko` (`.joblib`), `206` l. C (`6.17 Ko`) | **`24` feuilles**, **`8.85 Ko`** (`.joblib`), **`114` l. C (`3.38 Ko`)** | **`-47,8 %`** feuilles, **`-40,8 %`** `.joblib`, **`-44,7 %`** lignes C (`-45,3 %` `.h`) |
| **Bouclier `SafetyOverride`** | Règle IR `< 85 cm` ou `T >= 55 °C` + évitement fixe `< 35 cm` | + seuil radiatif **`q_rad >= 1,20 kW/m²`** + distance d'arrêt **`d_frein(v) + 24 cm`** | Sûreté garantie même hors cône IR frontal |
| **Scénarios simulateur** | `3` scénarios (`S1`, `S2`, `S3`) dans `robot_sim.py` (`1470` l.) | **`4` scénarios** (`+ S4` foyer caché) dans `robot_sim_v2.py` (`1493` l. + `554` l. phys.) | **S2 `-49 %` pas**, **S3 `-50 %` pas**, **S4 débloqué** |
| **Outils démo & preuve A/B** | Upload `(U)`, DroidCam `(L)`, Cam 2D `(C)`, Manuel `8/2/4/6` | Tous modes V1 conservés **+ toggle live `[P] Phys ON/OFF`**, `[V] Vent`, `benchmark_physics_ab.py` | Comparaison directe en 1 touche devant le jury |
| **Notebooks & Livrables** | `3` notebooks + Dossier suivi + Wokwi + PPTX v1 | `+ movement_decision_tree_v2_physics.ipynb` (parité `100 %`) + Dossier v2 + PPTX v2 + **Ce comparatif** | Traçabilité complète V1 → V2 |
| **Matériel & `.venv`** | Arduino Uno / ESP8266 + RPi + MQ-2 + IR + DHT22 + 3× HC-SR04 + L298N | **Strictement identique**, même `.venv` racine, `first version/` intact | **`0 DT`** de surcoût matériel, **0 régression** |

---

## 2. Détail des optimisations apportées par les 5 lois physiques (`benchmark_physics_ab.py`)

| Axe physique | Limite constatée en V1 | Optimisation implémentée en V2 (`physical_laws.py`) | Impact quantifié (`v1_off` → `v2_on`) |
|---|---|---|---|
| **1. Fick 2D & Chimiotaxie** | Propagation isotrope : la fumée traverse virtuellement les murs ou disparaît sans gradient directionnel (`|grad C| = 0`). | Résolution numérique de `∂C/∂t = D∇²C - v·∇C - kC` avec flux nul aux cloisons (**Neumann**) et guidage chimiotactique `grad(C)`. | **S4 caché (240 pas) :** V1 échoue à `426,0 cm` (`MQ-2 = 14,0 %`) ; **V2 découvre le foyer en `46` pas** (`80,2 cm`, `MQ-2 = 53,3 %`, `|grad C| = 38,5 %/m`). |
| **2. Stefan–Boltzmann & Newton** | Le capteur IR ne couvre que `±30°` devant et le DHT22 réagit avec inertie thermique, exposant le châssis sur le côté. | Calcul du flux radiatif `q_rad = εσA(T_f⁴ - T_a⁴)/(4πr²)`, rayon critique `r_crit = 0,75 m`, bilan convectif `dT/dt = (T_eq - T)/τ`. | **Axe 2 (180 pas latéral) :** recul pas `38 -> pas 1` ; **`Tmax` chute de `60,32 °C` à `53,24 °C` (`-7,08 °C`)**, reste sous `55 °C`. |
| **3. Acoustique de Laplace** | Hypothèse vitesse du son constante (`343 m/s` à `20 °C`) : dans l'air chauffé par un feu, l'écho revient plus vite et fausse `d_brut`. | Loi `c(T) = 331,3 + 0,606·T` et correction `d_corr = d_brut · c(T)/c(20 °C)` avant entrée dans l'Arbre v2. | **Axe 3 (`@70 °C`, `120 cm`) :** biais `9,73 cm` (`8,11 %`) → **`0,0 cm` (`0,0 %`)** ; sur S3 (`58–64 °C`), biais moyen `20,09 cm` → `0,0 cm`. |
| **4. Newton & Potentiels `1/d²`** | Corrections angulaires par à-coups et distance d'arrêt constante quelle que soit la vitesse. | Inertie `m·dv/dt = F - bv`, répulsion coulombienne `1/d²`, attraction `grad(C)`, freinage adaptatif `v²/(2a_max)`. | **Axe 4 (S1, `450` pas) :** **`6` chocs muraux → `0` choc** ; marge minimale doublée (**`12,9 cm -> 26,7 cm`**). |
| **5. Loi d'Ohm & LiPo SoC** | Changements brusques de consigne créant des pics de courant `I = (V - k_e·ω)/R_arm` et pertes Joule `I²R`. | Profils de vitesse bornés en accélération + télémétrie électrique complète (`I`, `P [W]`, `E [mWh]`, `SoC %`, autonomie). | **Axe 5 (S1, `450` pas) :** `I_crête` **`5,67 A -> 4,53 A` (`-20,1 %`)**, énergie **`85,60 -> 67,88 mWh` (`-20,7 %`)**, SoC final `99,47 % -> 99,58 %`. |

---

## 3. Optimisation de l'IA #2 (`Arbre de Décision`) : Précision, Sécurité & Compacité

### 3.1 Deux lectures rigoureuses et complémentaires de la progression

Pour comparer honnêtement **V1** et **V2**, il faut distinguer :
1. **Évaluation à benchmark identique (dataset physique réaliste v2, `6 000` échantillons, `n_test = 1 200`) :**
   Sur des scénarios intégrant gradients de Fick et flux radiatifs latéraux, la **Baseline V1 (`9` variables)** plafonne à **`94,25 %`** d'Accuracy (`94,03 %` CV 5-fold), **`94,25 %`** de Recall Sécurité et **`90,50 %`** de Recall Approche. L'**Arbre V2 (`12` variables)** grimpe à **`98,75 %` (`+4,50 pts`)**, **`99,12 %` CV (`+5,09 pts`)**, **`99,50 %` Recall Sécurité (`+5,25 pts`)** et **`97,00 %` Recall Approche (`+6,50 pts`)**, avec une latence d'inférence abaissée de **`252,8 µs` à `211,8 µs` (`-16,2 %`)**.
2. **Compacité de l'artefact embarqué (`first version/` vs `second version/`) :**
   Bien qu'entraîné sur un problème plus riche (`12` variables), l'Arbre V2 utilise des frontières physiques linéairement plus séparables (`thermal_flux_kw_m2` = **`21,39 %`**, `smoke_grad_mag` = **`18,34 %`**, `smoke_rate_dt` = **`0,54 %`**, soit **`40,27 %` d'importance physique totale**) :
   - **Nombre de feuilles :** `46` (V1) → **`24` (V2)** (**`-47,8 %`**)
   - **Taille `.joblib` sur disque :** `14.95 Ko` → **`8.85 Ko`** (**`-40.8 %`**)
   - **Code C transpilé (`tree_rules_arduino*.h`) :** `206` lignes (`6.17 Ko`) → **`114` lignes (`3.38 Ko`)** (**`-44.7 %` lignes**)

*(Note : en V1 sur son propre jeu simplifié sans physique latérale, `movement_tree.joblib` atteignait `98,42 %` Accuracy et `96,50 %` Recall Sécurité avec `46` feuilles ; la V2 le dépasse même en sécurité absolue à `99,50 %` sur un jeu plus exigeant avec presque deux fois moins de règles.)*

### 3.2 Rapport par classe (`first version` vs `second version`, `n = 200`/classe)

| Action (classe) | V1 Préc. | V1 Recall | V1 F1 | V2 Préc. | V2 Recall (Δ vs V1) | V2 F1 (Δ vs V1) |
|---|---:|---:|---:|---:|---:|---:|
| `PATROL_FORWARD` | `99.50 %` | `100.00 %` | `99.75 %` | **`97.99 %`** | **`97.50 %`** (`-2.50 pts`) | **`97.74 %`** (`-2.01 pts`) |
| `TURN_LEFT` | `98.04 %` | `100.00 %` | `99.01 %` | **`100.00 %`** | **`99.00 %`** (`-1.00 pts`) | **`99.50 %`** (`+0.49 pts`) |
| `TURN_RIGHT` | `99.50 %` | `99.50 %` | `99.50 %` | **`99.01 %`** | **`100.00 %`** (`+0.50 pts`) | **`99.50 %`** (`+0.00 pts`) |
| `APPROACH_SMOKE` | `98.49 %` | `98.00 %` | `98.25 %` | **`97.49 %`** | **`97.00 %`** (`-1.00 pts`) | **`97.24 %`** (`-1.00 pts`) |
| `STOP_ALERT` | `97.45 %` | `95.50 %` | `96.46 %` | **`99.00 %`** | **`99.00 %`** (`+3.50 pts`) | **`99.00 %`** (`+2.54 pts`) |
| `RETREAT_SAFE` | `97.50 %` | `97.50 %` | `97.50 %` | **`99.01 %`** | **`100.00 %`** (`+2.50 pts`) | **`99.50 %`** (`+2.00 pts`) |

![Gain IA #2 V1 vs V2](figures/dt_v2_physics_impact.png)

---

## 4. Comparaison des Scénarios Simulés (`S1`–`S4`) & Preuve A/B

| Scénario | Comportement & Mesures V1 (`simulation_scenarios_log.json`) | Comportement & Mesures V2 (`simulation_v2_scenarios_log.json`) | Gain V2 |
|---|---|---|---|
| **S1 : Patrouille** | `125` pas, `MQ2 = 11,2 %`, `T = 23,5 °C`, `PATROL_FORWARD` (aucun suivi énergie ; `6` chocs sur `450` pas) | `125` pas, `MQ2 = 11,3 %`, **`0` choc**, suivi LiPo **`6,44 W` (`151,6 min`)**, biais sonar **`0,0 cm`** (`0` choc sur `450` pas) | Navigation sans contact + télémétrie batterie |
| **S2 : Fumée + YOLOv8n** | `49` pas jusqu'à `STOP_ALERT`, `MQ2 = 54,3 %`, YOLO `10/10` | **`25` pas** jusqu'à `STOP_ALERT`, `MQ2 = 54,7 %`, **`gradC = 44,62 %/m`**, YOLO `10/10` | **`-49,0 %` de pas** grâce au guidage `grad(C)` |
| **S3 : Feu critique** | `12` pas jusqu'à `RETREAT_SAFE`, `Tmax = 62,2 °C` (`> 55 °C`), `MQ2 = 56,6 %` | **`6` pas** jusqu'à `RETREAT_SAFE`, **`Tmax = 29,7 °C`**, `q_rad = 1,19 kW/m²`, `c(T) = 364,2 m/s` (**`0,0 cm` biais**) | **`-50,0 %` de pas**, **`-32,5 °C`**, sonar non biaisé |
| **S4 : Foyer caché (nouveau)** | *Absent en V1 ; en mode `Phys OFF`, échoue en `240` pas à `426,0 cm`* | **`46` pas** jusqu'à `STOP_ALERT`, contourne la cloison via Fick `gradC = 38,5 %/m`, **`FIRE` confirmé YOLOv8n**, `0` choc | **Capacité nouvelle** : localisation sans vue directe |

![Benchmark A/B 5 lois](figures/physics_ab_comparison.png)

---

## 5. Éléments conservés sans régression & Protocole de démo (60 s)

### Ce qui reste volontairement inchangé entre V1 et V2
- **IA #1 Vision (`YOLOv8n` Stage 1 D-Fire) :** `mAP@50 = 77.52 %` (`smoke` `83.07 %`, `fire` `71.96 %`), rappel danger **`94.61 %`**, exact-match **`92.10 %`**, fausses alarmes **`1.55 %`**, lissage temporel `5/10` frames, latence CPU locale **`67.1 ms` (`14.9 FPS`)**.
- **Modes interactifs temps réel :** `+ Upload Photo (U)`, glisser-déposer image, **`Cam Tel (L)`** (DroidCam `:4747/video` / IP Webcam), **`Cam 2D (C)`**, pilotage clavier **`8/2/4/6`** (`M` pour Auto/Manuel).
- **Matériel & Architecture Git :** carte Arduino Uno / ESP8266 + Raspberry Pi 4/5 + capteurs identiques (`0 DT` d'achat supplémentaire) ; `first version/` demeure intact comme référence de suivi ; `.venv` racine partagé.

### Protocole de démonstration en 60 secondes devant l'encadrant
1. Lancer `.\.venv\Scripts\python.exe "second version\simulation\robot_sim_v2.py"`.
2. Appuyer sur **`S4`** avec **`Phys: OFF` (`P`)** : montrer que le robot reste bloqué loin du foyer caché derrière la cloison.
3. Appuyer sur **`P` (`Phys: ON`)** puis **`R` (Réinitialiser)** : le gradient de Fick `grad(C)` contourne la cloison en `46` pas jusqu'à la confirmation visuelle **YOLOv8n** (`0` choc).
4. Passer sur **`S3` (Feu)** : montrer l'anneau critique **Stefan–Boltzmann (`0,75 m`)**, la vitesse du son **Laplace (`0,0 cm` de biais)** et le recul `RETREAT_SAFE` immédiat.
5. En ligne de commande, lancer `.\.venv\Scripts\python.exe "second version\simulation\benchmark_physics_ab.py"` pour afficher la preuve A/B chiffrée.
