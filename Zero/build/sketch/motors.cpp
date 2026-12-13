#line 1 "/Users/klausmichalsky/Proyectos Mac/ONYX-Pro_Workspace/ONYX-Pro/Zero/motors.cpp"
// =======================================================================
//                      🔹 O N Y X   -   P R O 🔹
// =======================================================================
//  Archivo    : motors.cpp
//  Autor      : Klaus Michalsky
//  Fecha      : Feb-2026
// -----------------------------------------------------------------------
//  ▫️ DESCRIPCIÓN
//      - Crear las instancias de los motores AccelStepper.
//      - Gestionar el estado interno de habilitación.
//      - Configurar velocidad y aceleración.
//      - Ejecutar movimientos coordinados en el plano XY y eje Z.
//      - Proveer parada segura y control de emergencia.
// =======================================================================

#include <Arduino.h>

#include <AccelStepper.h>
#include <math.h>

#include "config.h"
#include "core.h"
#include "motors.h"
#include "sensors.h"

// INSTANCIAS DE MOTORES
// -----------------------------------------------------------------------
AccelStepper motor1(AccelStepper::DRIVER, MOTOR1_STEP, MOTOR1_DIR);
AccelStepper motor2(AccelStepper::DRIVER, MOTOR2_STEP, MOTOR2_DIR);
AccelStepper motor3(AccelStepper::DRIVER, MOTOR3_STEP, MOTOR3_DIR);

// ESTADO INTERNO DE MOTORES
// -----------------------------------------------------------------------
static bool motorsEnabledXY = false;
static bool motorEnabledZ = false;

// API PÚBLICA DE MOTORES
// -----------------------------------------------------------------------
void motorsInit() {
    // ‼️ Adaptar también en config.h las señales ENABLE_ACTIVE/INACTIVE
    // (DIR, STEP, ENABLE) true = invertir señal. Aqui: LOW=ON HIGH=OFF
    motor1.setPinsInverted(false, false, false); // Change to true if your motor moves in the wrong direction
    motor2.setPinsInverted(false, false, false); // Change to true if your motor moves in the wrong direction
    motor3.setPinsInverted(false, false, false); // Change to true if your motor moves in the wrong direction

    pinMode(motor1Config.enablePin, OUTPUT);
    pinMode(motor2Config.enablePin, OUTPUT);
    pinMode(motor3Config.enablePin, OUTPUT);

    // ➡️ Esto evita movimientos inesperados al encender el sistema
    motorsDisableXY();
    motorDisableZ();

    motor1.setMaxSpeed(motor1Config.fastSpeed);
    motor2.setMaxSpeed(motor2Config.fastSpeed);
    motor3.setMaxSpeed(motor3Config.fastSpeed);

    motor1.setAcceleration(motor1Config.acceleration);
    motor2.setAcceleration(motor2Config.acceleration);
    motor3.setAcceleration(motor3Config.acceleration);
}

// GAME SPEED: solo afecta movimientos de juego. El homing conserva sus valores originales.
void setGameSpeed(bool lowSpeed) {
    // Compatibilidad: HIGH conserva exactamente los valores originales.
    if (!lowSpeed) {
        motor1.setMaxSpeed(motor1Config.fastSpeed);
        motor1.setAcceleration(motor1Config.acceleration);
        motor2.setMaxSpeed(motor2Config.fastSpeed);
        motor2.setAcceleration(motor2Config.acceleration);
        motor3.setMaxSpeed(Z_GAME_SPEED);
        motor3.setAcceleration(Z_GAME_ACCELERATION);
    } else {
        // Fallback compatible para el comando antiguo GAMESPEED LOW.
        setGameSpeedLow(motor1Config.fastSpeed * 0.5f, motor1Config.acceleration * 0.5f,
                        motor2Config.fastSpeed * 0.5f, motor2Config.acceleration * 0.5f,
                        Z_GAME_SPEED * 0.5f, Z_GAME_ACCELERATION * 0.5f);
        return;
    }
    COMM.println("GAME SPEED OK HIGH");
}

void setGameSpeedLow(float j1Speed, float j1Acceleration,
                     float j2Speed, float j2Acceleration,
                     float zSpeed, float zAcceleration) {
    // Límites duplicados en el RP2040: no aceptar parámetros inseguros.
    if (!isfinite(j1Speed) || !isfinite(j1Acceleration) ||
        !isfinite(j2Speed) || !isfinite(j2Acceleration) ||
        !isfinite(zSpeed) || !isfinite(zAcceleration) ||
        j1Speed < 1000 || j1Speed > 55000 ||
        j1Acceleration < 1000 || j1Acceleration > 20000 ||
        j2Speed < 1000 || j2Speed > 55000 ||
        j2Acceleration < 1000 || j2Acceleration > 20000 ||
        zSpeed < 1000 || zSpeed > 55000 ||
        zAcceleration < 2000 || zAcceleration > 100000) {
        COMM.println("ERROR GAMESPEED RANGE");
        return;
    }

    motor1.setMaxSpeed(j1Speed);
    motor1.setAcceleration(j1Acceleration);
    motor2.setMaxSpeed(j2Speed);
    motor2.setAcceleration(j2Acceleration);
    motor3.setMaxSpeed(zSpeed);
    motor3.setAcceleration(zAcceleration);
    COMM.println("GAME SPEED OK LOW");
}

void motorsEnableXY() {
    digitalWrite(motor1Config.enablePin, ENABLE_ACTIVE);
    digitalWrite(motor2Config.enablePin, ENABLE_ACTIVE);
    motorsEnabledXY = true;
}

void motorEnableZ() {
    digitalWrite(motor3Config.enablePin, ENABLE_ACTIVE);
    motorEnabledZ = true;
}

void motorsDisableXY() {
    digitalWrite(motor1Config.enablePin, ENABLE_INACTIVE);
    digitalWrite(motor2Config.enablePin, ENABLE_INACTIVE);
    motorsEnabledXY = false;
}

void motorDisableZ() {
    digitalWrite(motor3Config.enablePin, ENABLE_INACTIVE);
    motorEnabledZ = false;
}

// MAPEO DE NOMBRE PARA LOS MOTORES
// -----------------------------------------------------------------------
const char *motorName(MotorID id) {
    switch (id) {
        case MotorID::J1:
            return "J1";
        case MotorID::J2:
            return "J2";
        case MotorID::Z:
            return "Z";
        default:
            return "?"; // devuelve ? si no coincide ningun valor
    }
}

// STATUS DE MOTORES
// -----------------------------------------------------------------------
String motorStatus(MotorID id) {
    String status = "";
    float angle = 0.0;

    switch (id) {
        case MotorID::J1:
            angle = sensorCorrectedAngle(Wire, sensorHomingOffset(Wire));
            switch (motor1Homing.state) {
                case HomingStateXY::OK:
                    status += "MOTOR1 OK (" + String(angle, 1) + "°); ";
                    break;
                case HomingStateXY::ERROR:
                    status += "MOTOR1 ERROR; ";
                    break;
                case HomingStateXY::INACTIVE:
                    status += "MOTOR1 INACTIVE ";
                    break;
                default:
                    status += "MOTOR1 RUNNING (" + String(angle, 1) + "°); ";
                    break;
            }
            break;

        case MotorID::J2:
            angle = sensorCorrectedAngle(Wire1, sensorHomingOffset(Wire1));
            switch (motor2Homing.state) {
                case HomingStateXY::OK:
                    status += "MOTOR2 OK (" + String(angle, 1) + "°); ";
                    break;
                case HomingStateXY::ERROR:
                    status += "MOTOR2 ERROR; ";
                    break;
                case HomingStateXY::INACTIVE:
                    status += "MOTOR2 INACTIVE ";
                    break;
                default:
                    status += "MOTOR2 RUNNING (" + String(angle, 1) + "°); ";
                    break;
            }
            break;

        case MotorID::Z:
            // Para Z usamos reference porque no hay sensor angular
            switch (motor3Homing.state) {
                case HomingStateZ::OK:
                    status += "MOTOR3 OK (" + String(motor3Homing.reference) + "); ";
                    break;
                case HomingStateZ::ERROR:
                    status += "MOTOR3 ERROR; ";
                    break;
                case HomingStateZ::INACTIVE:
                    status += "MOTOR3 INACTIVE ";
                    break;
                default:
                    status += "MOTOR3 RUNNING (" + String(motor3Homing.reference) + "); ";
                    break;
            }
            break;
    }

    if (status == "")
        status = "IDLE";

    return status;
}

void stopAllMotors() {
    motor1.stop();
    motor2.stop();
    motor3.stop();

    motor1.setCurrentPosition(motor1.currentPosition());
    motor2.setCurrentPosition(motor2.currentPosition());
    motor3.setCurrentPosition(motor3.currentPosition());

    motor1.disableOutputs();
    motor2.disableOutputs();
    motor3.disableOutputs();
}

void setCurrentPositionHome() {
    motor1.setCurrentPosition(0);
    motor2.setCurrentPosition(0);
    motor3.setCurrentPosition(0);

    currentShoulderAngle = 0.0f;
    currentElbowAngle = 0.0f;

    COMM.println("STEPPERS HOMED (SOFTWARE ZERO SET)");
}