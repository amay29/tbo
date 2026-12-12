#ifndef CONFIG_H
#define CONFIG_H

// ============================================================================
// KONFIGURASI PERANGKAT KERAS & PARAMETER FST ESP32
// ============================================================================

#define SIMULATION_MODE false

// Serial & timing utama
constexpr unsigned long SERIAL_BAUD = 115200;
constexpr unsigned long SENSOR_POLL_INTERVAL_MS = 200;
constexpr unsigned long LID_OPEN_DURATION_MS = 5000;
constexpr unsigned long DROP_HOLD_DURATION_MS = 1500;
constexpr unsigned long SERVO_SETTLE_MS = 350;
constexpr unsigned long CLASSIFY_TIMEOUT_MS = 6000;
constexpr unsigned long SUPABASE_POLL_INTERVAL_MS = 2000;
constexpr unsigned long WIFI_RECONNECT_INTERVAL_MS = 10000;

// Pin Sensor Ultrasonik (HC-SR04) - Sudah disesuaikan dengan kabel di D5 & D18
constexpr int PIN_US_USER_TRIG = 16;    // D5 (Kabel 5 kamu)
constexpr int PIN_US_USER_ECHO = 17;   // D18 (Kabel 6 kamu)

constexpr int PIN_US_ORG_TRIG = 14;    // D14 (Untuk sensor kapasitas organik nanti)
constexpr int PIN_US_ORG_ECHO = 27;    // D27

constexpr int PIN_US_INORG_TRIG = 26;  // D26 (Untuk sensor kapasitas anorganik nanti)
constexpr int PIN_US_INORG_ECHO = 25;  // D25

// Pin Aktuator & Indikator (Bebas dari GPIO 12 & GPIO 2 agar upload mulus)
constexpr int PIN_SERVO_LID = 19;      // D19 - Servo 1: tutup utama
constexpr int PIN_SERVO_SORT = 21;     // D21 - Servo 2: papan pengarah (digeser dari 18 karena 18 dipakai Echo)
constexpr int PIN_LED_FULL = 23;       // D23 - LED merah indikator penuh (digeser dari 2 agar upload aman)

// Parameter Kalibrasi Ultrasonik
constexpr float BIN_HEIGHT_CM = 40.0f;
constexpr float FULL_THRESHOLD_CM = 5.0f;
constexpr float USER_DETECT_CM = 30.0f;
constexpr int ULTRASONIC_SAMPLES = 5;
constexpr unsigned long ULTRASONIC_TIMEOUT_US = 30000UL;

// Parameter Sudut Servo (derajat 0 - 180)
constexpr int SERVO_LID_CLOSE_DEG = 0;
constexpr int SERVO_LID_OPEN_DEG = 90;

constexpr int SERVO_SORT_NEUTRAL_DEG = 90;
constexpr int SERVO_SORT_ORGANIC_DEG = 30;
constexpr int SERVO_SORT_INORGANIC_DEG = 150;

#endif