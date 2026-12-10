/* Généré automatiquement par ai_movement/train_decision_tree_v2.py (Physics-Informed 12 variables) */
#ifndef DEPTHINKERS_MOVEMENT_TREE_V2_H
#define DEPTHINKERS_MOVEMENT_TREE_V2_H

enum RobotActionV2 {
  ACTION_APPROACH_SMOKE = 0,
  ACTION_PATROL_FORWARD = 1,
  ACTION_RETREAT_SAFE = 2,
  ACTION_STOP_ALERT = 3,
  ACTION_TURN_LEFT = 4,
  ACTION_TURN_RIGHT = 5,
};

inline int predictMovementActionV2(
    float dist_front_cm, float dist_left_cm, float dist_right_cm,
    float mq2_smoke_pct, float flame_ir, float temp_c,
    float yolo_smoke_conf, float yolo_fire_conf, float yolo_offset_x,
    float smoke_grad_mag, float smoke_rate_dt, float thermal_flux_kw_m2) {
  if (thermal_flux_kw_m2 <= 1.0943f) {
    if (dist_front_cm <= 38.6850f) {
      if (dist_right_cm <= 119.1650f) {
        if (dist_left_cm <= 57.5100f) {
          if (dist_right_cm <= 54.4450f) {
            return ACTION_TURN_LEFT;
          } else {
            return ACTION_TURN_RIGHT;
          }
        } else {
          if (dist_left_cm <= 80.0900f) {
            if (dist_right_cm <= 69.9400f) {
              return ACTION_TURN_LEFT;
            } else {
              return ACTION_TURN_RIGHT;
            }
          } else {
            if (dist_left_cm <= 100.3950f) {
              if (dist_right_cm <= 89.4800f) {
                return ACTION_TURN_LEFT;
              } else {
                return ACTION_TURN_RIGHT;
              }
            } else {
              return ACTION_TURN_LEFT;
            }
          }
        }
      } else {
        if (dist_left_cm <= 118.8900f) {
          return ACTION_TURN_RIGHT;
        } else {
          return ACTION_TURN_RIGHT;
        }
      }
    } else {
      if (smoke_grad_mag <= 7.5750f) {
        if (thermal_flux_kw_m2 <= 0.1965f) {
          if (smoke_rate_dt <= 2.5250f) {
            return ACTION_PATROL_FORWARD;
          } else {
            return ACTION_PATROL_FORWARD;
          }
        } else {
          if (temp_c <= 35.5850f) {
            return ACTION_APPROACH_SMOKE;
          } else {
            return ACTION_APPROACH_SMOKE;
          }
        }
      } else {
        if (mq2_smoke_pct <= 51.4900f) {
          if (yolo_fire_conf <= 0.2793f) {
            if (flame_ir <= 0.5000f) {
              if (smoke_rate_dt <= -0.6850f) {
                return ACTION_PATROL_FORWARD;
              } else {
                if (smoke_grad_mag <= 9.2400f) {
                  return ACTION_APPROACH_SMOKE;
                } else {
                  return ACTION_APPROACH_SMOKE;
                }
              }
            } else {
              return ACTION_STOP_ALERT;
            }
          } else {
            return ACTION_STOP_ALERT;
          }
        } else {
          if (mq2_smoke_pct <= 53.7900f) {
            if (yolo_fire_conf <= 0.2466f) {
              return ACTION_APPROACH_SMOKE;
            } else {
              return ACTION_STOP_ALERT;
            }
          } else {
            if (dist_left_cm <= 247.3200f) {
              return ACTION_STOP_ALERT;
            } else {
              return ACTION_STOP_ALERT;
            }
          }
        }
      }
    }
  } else {
    if (dist_right_cm <= 228.1700f) {
      return ACTION_RETREAT_SAFE;
    } else {
      return ACTION_RETREAT_SAFE;
    }
  }
}

#endif  // DEPTHINKERS_MOVEMENT_TREE_V2_H
