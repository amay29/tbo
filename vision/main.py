from __future__ import annotations

import argparse
import os
import sys
import time
from collections import Counter

from dotenv import load_dotenv
from ultralytics import YOLO

from camera_handler import PreviewOverlayInfo, WebcamStream
from serial_bridge import Esp32SerialBridge, MockSerialBridge


def normalize_label(raw_label: str) -> str:
    """
    Petakan label mentah model YOLO ke kelas yang dikenali ESP32:
    'organic' atau 'inorganic'.
    Label 'O' (dari dataset Roboflow) dan variasi organik masuk ke 'organic'.
    Semua sisanya (termasuk 'R', 'unknown', dll.) masuk ke 'inorganic'.
    """
    label = raw_label.strip().lower()

    if label == "o":
        return "organic"

    organic_keywords = (
        "organic",
        "organik",
        "food",
        "fruit",
        "vegetable",
        "leaf",
        "leaves",
        "banana",
        "apple",
        "bio",
    )
    if any(kw in label for kw in organic_keywords):
        return "organic"

    return "inorganic"


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Pemilah Sampah Pintar - YOLO Vision")
    parser.add_argument(
        "--mock-serial",
        action="store_true",
        help="Jalankan tanpa ESP32 (tekan 't' di jendela kamera untuk simulasi STATE:q2).",
    )
    args = parser.parse_args()

    model_path = os.getenv("MODEL_PATH", "best.pt")
    serial_port = os.getenv("SERIAL_PORT", "AUTO")
    baud_rate = int(os.getenv("BAUD_RATE", "115200"))
    webcam_index = int(os.getenv("WEBCAM_INDEX", os.getenv("CAMERA_INDEX", "0")))
    conf_threshold = float(os.getenv("CONF_THRESHOLD", "0.65"))
    cls_window_sec = float(os.getenv("CLS_WINDOW_SEC", "1.5"))

    print(f"[INFO] Memuat model YOLO: {model_path}")
    try:
        model = YOLO(model_path)
    except Exception as e:
        print(f"[ERROR] Gagal memuat model '{model_path}': {e}")
        sys.exit(1)

    if args.mock_serial:
        print("[INFO] Mode --mock-serial aktif. Klik jendela kamera lalu tekan 't' untuk simulasi q2.")
        bridge: Esp32SerialBridge | MockSerialBridge = MockSerialBridge()
        bridge.connect()
    else:
        print(f"[INFO] Menghubungkan ke ESP32 di port: {serial_port} ({baud_rate} bps)")
        bridge = Esp32SerialBridge(port=serial_port, baudrate=baud_rate)
        if bridge.connect():
            print(f"[INFO] Terhubung ke ESP32 pada {bridge.active_port}")
        else:
            print("[WARN] ESP32 belum terdeteksi, akan mencoba auto-reconnect...")

    cam = WebcamStream(camera_index=webcam_index, width=640, height=480)
    try:
        cam.open()
    except RuntimeError as e:
        print(f"[ERROR] {e}")
        bridge.close()
        sys.exit(1)

    window_name = "Pemilah Sampah Pintar - YOLO Preview"
    esp_state = "q0"
    in_q2 = False
    q2_start_time = 0.0
    predictions: list[str] = []

    current_mapped = "standby"
    current_raw = "-"
    current_conf = 0.0
    status_note = "Menunggu STATE:q2"

    print("[INFO] Sistem siap. Tekan 'q' di jendela kamera untuk keluar.")

    try:
        while True:
            frame = cam.read_frame()

            if not args.mock_serial:
                bridge.ensure_connected()

            for line in bridge.read_lines():
                if line.startswith("STATE:"):
                    new_state = line.split(":", 1)[1].strip()
                    esp_state = new_state
                    if new_state == "q2" and not in_q2:
                        in_q2 = True
                        q2_start_time = time.monotonic()
                        predictions.clear()
                        status_note = "Menganalisis sampah..."
                        print("[INFO] ESP32 masuk STATE:q2 -> memulai klasifikasi...")
                    elif new_state != "q2":
                        in_q2 = False
                        status_note = f"Menunggu STATE:q2 (sekarang {esp_state})"

            if in_q2:
                elapsed = time.monotonic() - q2_start_time
                results = model(frame, verbose=False)

                if results and results[0].probs is not None:
                    probs = results[0].probs
                    top_idx = int(probs.top1)
                    top_conf = float(probs.top1conf)
                    raw_name = str(model.names[top_idx])

                    current_raw = raw_name
                    current_conf = top_conf

                    if top_conf >= conf_threshold:
                        mapped_label = normalize_label(raw_name)
                        predictions.append(mapped_label)
                        current_mapped = mapped_label
                        status_note = f"Deteksi: {mapped_label} ({top_conf:.2f})"
                    else:
                        # Confidence rendah (unknown) -> otomatis masuk ke inorganic
                        predictions.append("inorganic")
                        current_mapped = "inorganic"
                        status_note = f"Low conf ({top_conf:.2f}) -> inorganic"
                else:
                    predictions.append("inorganic")
                    current_mapped = "inorganic"
                    current_raw = "unknown"
                    current_conf = 0.0
                    status_note = "Tidak terbaca -> inorganic"

                if elapsed >= cls_window_sec:
                    final_label = (
                        Counter(predictions).most_common(1)[0][0]
                        if predictions
                        else "inorganic"
                    )
                    if final_label not in ("organic", "inorganic"):
                        final_label = "inorganic"

                    cmd = f"CLS:{final_label}"
                    print(f"[RESULT] Mengirim ke ESP32 -> {cmd}")
                    bridge.send_command(cmd)

                    current_mapped = final_label
                    status_note = f"Terkirim: {cmd}"
                    in_q2 = False
                    predictions.clear()

            overlay_info = PreviewOverlayInfo(
                esp_state=esp_state,
                mapped_class=current_mapped,
                raw_label=current_raw,
                confidence=current_conf,
                status_note=status_note,
            )
            display_frame = cam.draw_overlay(frame, overlay_info)
            key = cam.show_frame(window_name, display_frame)

            if key == ord("q"):
                print("[INFO] Keluar dari program.")
                break
            elif key == ord("t") and isinstance(bridge, MockSerialBridge):
                bridge.trigger_mock_q2()

    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan oleh pengguna.")
    except RuntimeError as e:
        print(f"[ERROR] {e}")
    finally:
        cam.release()
        bridge.close()


if __name__ == "__main__":
    main()