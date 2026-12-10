/* Généré automatiquement par ai_movement/train_decision_tree.py */
#ifndef DEPTHINKERS_MOVEMENT_TREE_H
#define DEPTHINKERS_MOVEMENT_TREE_H

enum RobotAction {
  ACTION_APPROACH_SMOKE = 0,
  ACTION_PATROL_FORWARD = 1,
  ACTION_RETREAT_SAFE = 2,
  ACTION_STOP_ALERT = 3,
  ACTION_TURN_LEFT = 4,
  ACTION_TURN_RIGHT = 5,
};

inline const char* actionName(int idx) {
  static const char* NAMES[] = {"APPROACH_SMOKE", "PATROL_FORWARD", "RETREAT_SAFE", "STOP_ALERT", "TURN_LEFT", "TURN_RIGHT"};
  return (idx >= 0 && idx < 6) ? NAMES[idx] : "STOP_ALERT";
}

inline int predictMovementAction(
    float dist_front_cm, float dist_left_cm, float dist_right_cm,
    float mq2_smoke_pct, float flame_ir, float temp_c,
    float yolo_smoke_conf, float yolo_fire_conf, float yolo_offset_x) {
  if (dist_front_cm <= 35.1400f) {
    if (dist_right_cm <= 119.8950f) {
      if (dist_left_cm <= 55.4250f) {
        if (yolo_fire_conf <= 0.2435f) {
          if (dist_right_cm <= 55.8350f) {
            return ACTION_TURN_RIGHT;
          } else {
            if (yolo_fire_conf <= 0.2010f) {
              return ACTION_TURN_RIGHT;
            } else {
              return ACTION_TURN_RIGHT;
            }
          }
        } else {
          return ACTION_RETREAT_SAFE;
        }
      } else {
        if (mq2_smoke_pct <= 47.7400f) {
          if (dist_left_cm <= 78.0450f) {
            if (dist_right_cm <= 67.4650f) {
              return ACTION_TURN_LEFT;
            } else {
              return ACTION_TURN_RIGHT;
            }
          } else {
            if (dist_left_cm <= 97.9600f) {
              if (dist_right_cm <= 89.3200f) {
                return ACTION_TURN_LEFT;
              } else {
                return ACTION_TURN_RIGHT;
              }
            } else {
              if (temp_c <= 36.5400f) {
                return ACTION_TURN_LEFT;
              } else {
                return ACTION_TURN_LEFT;
              }
            }
          }
        } else {
          return ACTION_RETREAT_SAFE;
        }
      }
    } else {
      if (temp_c <= 36.4050f) {
        if (dist_right_cm <= 122.7450f) {
          return ACTION_TURN_RIGHT;
        } else {
          return ACTION_TURN_RIGHT;
        }
      } else {
        if (mq2_smoke_pct <= 48.3350f) {
          return ACTION_RETREAT_SAFE;
        } else {
          return ACTION_RETREAT_SAFE;
        }
      }
    }
  } else {
    if (mq2_smoke_pct <= 24.6900f) {
      if (yolo_smoke_conf <= 0.2646f) {
        if (yolo_fire_conf <= 0.2397f) {
          if (dist_front_cm <= 40.3800f) {
            return ACTION_PATROL_FORWARD;
          } else {
            return ACTION_PATROL_FORWARD;
          }
        } else {
          return ACTION_PATROL_FORWARD;
        }
      } else {
        if (yolo_fire_conf <= 0.3345f) {
          if (yolo_smoke_conf <= 0.3389f) {
            return ACTION_APPROACH_SMOKE;
          } else {
            if (yolo_smoke_conf <= 0.7382f) {
              return ACTION_APPROACH_SMOKE;
            } else {
              return ACTION_APPROACH_SMOKE;
            }
          }
        } else {
          return ACTION_STOP_ALERT;
        }
      }
    } else {
      if (mq2_smoke_pct <= 53.0450f) {
        if (yolo_fire_conf <= 0.2839f) {
          if (flame_ir <= 0.5000f) {
            if (temp_c <= 47.5400f) {
              if (yolo_smoke_conf <= 0.0203f) {
                return ACTION_PATROL_FORWARD;
              } else {
                if (mq2_smoke_pct <= 25.8850f) {
                  return ACTION_APPROACH_SMOKE;
                } else {
                  return ACTION_APPROACH_SMOKE;
                }
              }
            } else {
              return ACTION_RETREAT_SAFE;
            }
          } else {
            if (dist_front_cm <= 84.4200f) {
              return ACTION_RETREAT_SAFE;
            } else {
              return ACTION_STOP_ALERT;
            }
          }
        } else {
          if (dist_front_cm <= 86.0700f) {
            return ACTION_RETREAT_SAFE;
          } else {
            if (temp_c <= 56.4400f) {
              if (yolo_fire_conf <= 0.2983f) {
                return ACTION_STOP_ALERT;
              } else {
                return ACTION_STOP_ALERT;
              }
            } else {
              return ACTION_RETREAT_SAFE;
            }
          }
        }
      } else {
        if (yolo_fire_conf <= 0.3278f) {
          if (temp_c <= 52.9550f) {
            if (mq2_smoke_pct <= 54.1950f) {
              return ACTION_APPROACH_SMOKE;
            } else {
              if (flame_ir <= 0.5000f) {
                if (yolo_smoke_conf <= 0.1728f) {
                  return ACTION_STOP_ALERT;
                } else {
                  return ACTION_STOP_ALERT;
                }
              } else {
                if (dist_front_cm <= 87.3600f) {
                  return ACTION_RETREAT_SAFE;
                } else {
                  return ACTION_STOP_ALERT;
                }
              }
            }
          } else {
            return ACTION_RETREAT_SAFE;
          }
        } else {
          if (dist_front_cm <= 147.0750f) {
            if (mq2_smoke_pct <= 64.1900f) {
              if (dist_front_cm <= 90.3550f) {
                if (yolo_fire_conf <= 0.5019f) {
                  return ACTION_RETREAT_SAFE;
                } else {
                  return ACTION_RETREAT_SAFE;
                }
              } else {
                if (temp_c <= 54.3350f) {
                  return ACTION_STOP_ALERT;
                } else {
                  return ACTION_RETREAT_SAFE;
                }
              }
            } else {
              if (temp_c <= 32.1100f) {
                return ACTION_RETREAT_SAFE;
              } else {
                if (dist_front_cm <= 139.1900f) {
                  return ACTION_RETREAT_SAFE;
                } else {
                  return ACTION_RETREAT_SAFE;
                }
              }
            }
          } else {
            return ACTION_STOP_ALERT;
          }
        }
      }
    }
  }
}

#endif  // DEPTHINKERS_MOVEMENT_TREE_H
