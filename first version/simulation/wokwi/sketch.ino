/*
 * Depthinkers - Circuit de validation capteurs & alarme locale (Wokwi / Arduino Uno)
 *
 * Brochage :
 *   - A0 : MQ-2 sortie analogique (fumée / gaz)
 *   - D3 : MQ-2 sortie numérique (comparateur LM393)
 *   - D2 : Capteur flamme IR (actif LOW ; simulé sous Wokwi par slide-switch)
 *   - D9 / D10 : HC-SR04 Trig / Echo (distance obstacle avant)
 *   - D8 : LED rouge d'alerte (avec résistance 220 Ohm)
 *   - D7 : LED verte système sain (avec résistance 220 Ohm)
 *   - D6 : Buzzer piézo d'alarme
 */

const int PIN_MQ2_AO   = A0;
const int PIN_MQ2_DO   = 3;
const int PIN_FLAME_DO = 2;   // Actif LOW
const int PIN_TRIG     = 9;
const int PIN_ECHO     = 10;
const int PIN_LED_ALERT = 8;
const int PIN_LED_OK    = 7;
const int PIN_BUZZER    = 6;

const int SMOKE_THRESHOLD_ADC = 550; // Cohérent avec esp8266_smoke_flame.ino (~54%)
const float OBSTACLE_MIN_CM   = 35.0;

float readDistanceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  long durationUs = pulseIn(PIN_ECHO, HIGH, 25000UL);
  if (durationUs == 0) {
    return 300.0;
  }
  return (durationUs * 0.0343f) / 2.0f;
}

const char* decideSafeState(float distCm, int smokePct, bool flameDetected) {
  if (flameDetected && distCm < 85.0f) {
    return "RETREAT_SAFE";
  }
  if (flameDetected || smokePct >= 54) {
    return "STOP_ALERT";
  }
  if (smokePct >= 25 && distCm >= 45.0f) {
    return "APPROACH_SMOKE";
  }
  if (distCm < OBSTACLE_MIN_CM) {
    return "TURN_AVOID";
  }
  return "PATROL_FORWARD";
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_MQ2_DO, INPUT);
  pinMode(PIN_FLAME_DO, INPUT_PULLUP);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_LED_ALERT, OUTPUT);
  pinMode(PIN_LED_OK, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);

  digitalWrite(PIN_LED_ALERT, LOW);
  digitalWrite(PIN_LED_OK, HIGH);
  noTone(PIN_BUZZER);
  Serial.println("{\"status\":\"Depthinkers Wokwi node ready\"}");
}

void loop() {
  int mq2Raw = analogRead(PIN_MQ2_AO);
  int smokePct = constrain((int)round((mq2Raw / 1023.0f) * 100.0f), 0, 100);
  bool smokeAlert = (mq2Raw >= SMOKE_THRESHOLD_ADC);
  bool flameDetected = (digitalRead(PIN_FLAME_DO) == LOW);
  float distCm = readDistanceCm();

  const char* action = decideSafeState(distCm, smokePct, flameDetected);
  bool alarmOn = (smokeAlert || flameDetected);

  digitalWrite(PIN_LED_ALERT, alarmOn ? HIGH : LOW);
  digitalWrite(PIN_LED_OK, alarmOn ? LOW : HIGH);
  if (alarmOn) {
    tone(PIN_BUZZER, flameDetected ? 2400 : 1600, 180);
  } else {
    noTone(PIN_BUZZER);
  }

  // Trame JSON vers Raspberry Pi (UART 115200 bauds)
  Serial.print("{\"mq2_raw\":");
  Serial.print(mq2Raw);
  Serial.print(",\"mq2_smoke_pct\":");
  Serial.print(smokePct);
  Serial.print(",\"flame_ir\":");
  Serial.print(flameDetected ? 1 : 0);
  Serial.print(",\"dist_front_cm\":");
  Serial.print(distCm, 1);
  Serial.print(",\"alarm\":");
  Serial.print(alarmOn ? "true" : "false");
  Serial.print(",\"local_action\":\"");
  Serial.print(action);
  Serial.println("\"}");

  delay(350);
}
