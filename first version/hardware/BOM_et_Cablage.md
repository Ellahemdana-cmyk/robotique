# Nomenclature Matérielle (BOM) & Câblage — Groupe Depthinkers

## 1. Liste des composants (BOM indicative)

| Sous-système | Composant / Référence | Qté | Rôle dans le robot | Coût est. (TND) |
|---|---|---:|---|---:|
| Calcul IA (Vision + Décision) | **Raspberry Pi 4 (4 Go) ou Pi 5** + carte microSD 32 Go | 1 | Exécute YOLOv8n (NCNN/ONNX), lissage 5/10 frames et Arbre de Décision | ~320 – 420 |
| Vision | **Caméra Pi Camera v2 / Webcam USB HD** | 1 | Capture flux vidéo temps réel 640×480 | ~45 – 75 |
| Acquisition & Wi-Fi | **Arduino Uno** (ou **ESP8266 NodeMCU** avec AP `ESP8266-FireGuard`) | 1 | Lecture temps réel des capteurs + PWM moteurs + endpoint JSON `/data` | ~25 – 35 |
| Détection fumée/gaz | **Capteur MQ-2** (module analogique + comparateur LM393) | 1 | Mesure analogique fumée/GPL/CO (`0–1023`, seuil alerte `550` ≈ 54 %) | ~12 |
| Détection flamme | **Capteur Flamme IR KY-026** (760–1100 nm) | 1 | Détection optique rapide de flamme (`DO` actif à `LOW`) | ~10 |
| Température | **Capteur DHT22** (ou DS18B20) | 1 | Surveillance élévation thermique critique (`>= 55 °C` → recul) | ~18 |
| Navigation & obstacles | **Capteurs ultrasons HC-SR04** (Avant, Gauche -42°, Droite +42°) | 3 | Mesure distances obstacles (`2 cm – 300 cm`, évitement `< 35 cm`) | ~3 × 10 = 30 |
| Motorisation | **Châssis 2WD/4WD + Moteurs DC réductés + Driver L298N** | 1 | Déplacement différentiel (`PATROL`, `TURN_L/R`, `APPROACH`, `STOP`, `RETREAT`) | ~65 |
| Alarme locale | **Buzzer piézo 5 V + LED Rouge + LED Verte + 2× R 220 Ω** | 1 lot | Signal sonore et visuel immédiat hors réseau | ~10 |
| Alimentation séparée | **Powerbank 5V/3A (Logique)** + **Batterie LiPo 7.4V/11.1V (Moteurs)** + interrupteur | 1 lot | Isolation électrique entre RPi/capteurs et pics de courant moteurs | ~120 |

> **Coût total indicatif** : ~655 – 785 TND (prototype complet avec Raspberry Pi) ; les capteurs et le châssis seul représentent ~165 TND.

---

## 2. Plan de câblage détaillé

### A. Câblage Acquisition & Capteurs — Option NodeMCU ESP8266 (Firmware `esp8266_smoke_flame.ino` validé)

| Capteur / Actionneur | Broche module | Broche ESP8266 | Notes électriques |
|---|---|---|---|
| **MQ-2 (Fumée/Gaz)** | `AO` / `DO` / `VCC` / `GND` | `A0` / `D1 (GPIO5)` / `5V (VIN)` / `GND` | Seuil analogique calibré à `550/1023` (air pur ~305–485) ; `DO` en `INPUT_PULLUP` |
| **Flamme IR (KY-026)** | `DO` / `VCC` / `GND` | `D2 (GPIO4)` / `3.3V` / `GND` | Actif à `LOW` ; latch logiciel `3500 ms` dans le firmware pour ne rater aucune impulsion |
| **Buzzer d'alarme** | `+` / `-` | `D6 (GPIO12)` / `GND` | Piloté sur alerte fumée ou flamme (`USE_BUZZER = true`) |
| **Passerelle Wi-Fi** | Wi-Fi intégré | AP `ESP8266-FireGuard` | Expose JSON sur `http://192.168.4.1/data` vers Raspberry Pi & APK Android |

### B. Câblage Complet Robot — Arduino Uno ↔ Raspberry Pi (Simulation Wokwi & Châssis)

| Module | Broche module | Broche Arduino Uno | Rôle / Protocole |
|---|---|---|---|
| **MQ-2 Fumée** | `AO` / `DO` | `A0` / `D3` | Lecture analogique `0..1023` + comparateur |
| **Flamme IR KY-026** | `DO` | `D2` | Entrée `INPUT_PULLUP` (actif `LOW`) |
| **HC-SR04 Avant** | `TRIG` / `ECHO` | `D9` / `D10` | Distance frontale (`cm`) — câblé dans Wokwi |
| **HC-SR04 Gauche & Droite** | `TRIG` / `ECHO` | `D4/D5` et `D11/D12` (ou multiplexés GPIO) | Distances latérales pour `TURN_LEFT` / `TURN_RIGHT` |
| **DHT22 Température** | `DATA` | `A1` (broche digitale) | Mesure °C (seuil sécurité `55 °C`) |
| **LED Alerte / OK** | Anode (+ R 220 Ω) | `D8` (Rouge) / `D7` (Verte) | Voyants d'état immédiats |
| **Buzzer Piézo** | Signal `+` | `D6` | Tonalité `1600 Hz` (fumée) / `2400 Hz` (feu) |
| **L298N Pont en H** | `ENA, IN1, IN2, IN3, IN4, ENB` | `PWM D5/D11` + sorties digitales (ou GPIO RPi) | Commande différentielle gauche/droite |
| **Liaison Raspberry Pi** | `TX / RX` | `USB Serial` (`115200 bauds`) | Envoi JSON capteurs -> RPi ; réception action motrice |

---

## 3. Justification de l'architecture d'alimentation séparée

1. **Problème classique sur robot mobile** : au démarrage des moteurs DC (courant d'appel 1–2 A sous L298N), la tension d'une batterie unique chute brutalement (*brown-out*), provoquant un redémarrage intempestif de la Raspberry Pi ou une corruption de carte microSD.
2. **Solution retenue** :
   - **Rail Logique 5 V / 3 A dédié** (Powerbank USB-C) pour Raspberry Pi, caméra et logique capteurs.
   - **Rail Puissance 7.4 V – 11.1 V** (LiPo 2S/3S) uniquement pour le module L298N et les moteurs, avec **masse (`GND`) commune** indispensable pour les références de signaux PWM/UART et un **interrupteur d'arrêt d'urgence physique** accessible sur le châssis.
