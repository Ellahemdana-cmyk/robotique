# Simulation Électronique Wokwi — Acquisition Capteurs & Alarme

Ce montage complète le simulateur robotique 2D Pygame (`simulation/robot_sim.py`) pour valider en conditions électriques réelles le câblage et la chaîne d'acquisition bas niveau.

## Composants simulés dans `diagram.json`
- **Arduino Uno** (interface UART `115200` bauds vers la Raspberry Pi)
- **Capteur gaz/fumée MQ-2** (`wokwi-gas-sensor` sur `A0` et `D3`)
- **Capteur ultrason HC-SR04** (`D9` Trig, `D10` Echo)
- **Simulateur capteur flamme IR** (`wokwi-slide-switch` sur `D2`, actif à `LOW` vers `GND`)
- **Alarme locale** : LED rouge (`D8`), LED verte (`D7`), Buzzer piézo (`D6`)

## Lancer la simulation devant l'encadrant
1. Ouvrir [wokwi.com/projects/new/arduino-uno](https://wokwi.com/projects/new/arduino-uno).
2. Remplacer `sketch.ino` par le contenu de `simulation/wokwi/sketch.ino`.
3. Cliquer sur l'onglet **`diagram.json`** et coller `simulation/wokwi/diagram.json`.
4. Cliquer sur **Start Simulation**, puis :
   - Cliquer sur le capteur **MQ-2** pour augmenter la concentration de fumée (> 54 % → alerte).
   - Cliquer sur le capteur **HC-SR04** pour réduire la distance sous 35 cm → action `TURN_AVOID`.
   - Basculer l'interrupteur **Flamme IR** vers la gauche (`GND`) → action `RETREAT_SAFE` / alarme immédiate.
5. Observer les trames JSON en direct dans le **Serial Monitor**.
