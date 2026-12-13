import argparse
import os
import sys
import time
from collections import Counter

import cv2
from dotenv import load_dotenv
from ultralytics import YOLO

from camera_handler import CameraHandler
from serial_bridge import MockSerialBridge, SerialBridge


def normalize_label(raw_label: str) -> str:
    """
    Petakan label mentah dari model YOLO ke kelas yang dikenali ESP32:
    'organic' atau 'inorganic'.
    Semua label selain organik (termasuk 'unknown') masuk ke 'inorganic'.
    """
    label = raw_label.strip().lower()

    organic_keywords = {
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
    }

    for kw in organic_keywords:
        if kw in label:
            return "organic"

    # Termasuk 'unknown', 'inorganic', 'anorganik', plastik, kertas, dll.
    return "inorganic"


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Pemilah Sampah Pintar - YOLO Vision")
    parser.add_argument(
        "--mock-serial",
        action="store_true",
        help="Jalankan tanpa ESP32 (tekan 't' di jendela kamera untuk simulasi q2).",
    )
    args = parser.parse_args()

    # Konfigurasi dari .env dengan nilai default yang aman
    model_path = os.getenv("MODEL_PATH", "yolo11n-cls.pt")
    serial_port = os.getenv("SERIAL_PORT", "AUTO")
    baud_rate = int(os.getenv("BAUD_RATE", "115200"))
    camera_index = int(os.getenv("CAMERA_INDEX", "0"))
    conf_threshold = float(os.getenv("CONF_THRESHOLD", "0.60"))
    cls_window_sec = float(os.getenv("CLS_WINDOW_SEC", "1.5"))

    print(f"[INFO] Memuat model YOLO: {model_path}")
    try:
        model = YOLO(model_path)
    except Exception as e:
        print(f"[ERROR] Gagal memuat model '{model_path}': {e}")
        sys.exit(1)

    # Inisialisasi koneksi serial (ESP32 asli atau Mock)
    if args.mock_serial:
        print("[INFO] Mode --mock-serial aktif. Tekan 't' di jendela kamera untuk tes q2.")
        bridge = MockSerialBridge()
    else:
        print(f"[INFO] Menghubungkan ke ESP32 di port: {serial_port} ({baud_rate} bps)")
        bridge = SerialBridge(port=serial_port, baudrate=baud_rate)

    # Inisialisasi kamera
    cam = CameraHandler(camera_index=camera_index)
    if not cam.open():
        print(f"[ERROR] Gagal membuka kamera index {camera_index}.")
        bridge.close()
        sys.exit(1)

    window_name = "Pemilah Sampah Pintar - YOLO Preview"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    in_q2 = False
    q2_start_time = 0.0
    predictions = []
    last_status = "Standby (Menunggu q2...)"

    print("[INFO] Sistem siap. Tekan 'q' di jendela kamera untuk keluar.")

    try:
        while True:
            ret, frame = cam.read()
            if not ret or frame is None:
                time.sleep(0.02)
                continue

            # Baca pesan masuk dari ESP32 / Mock
            incoming = bridge.read_state()
            if incoming == "q2" and not in_q2:
                in_q2 = True
                q2_start_time = time.time()
                predictions.clear()
                last_status = "Menganalisis sampah (q2)..."
                print("[INFO] ESP32 masuk q2 -> memulai window klasifikasi...")

            # Proses YOLO hanya saat berada di state q2
            if in_q2:
                elapsed = time.time() - q2_start_time

                results = model(frame, verbose=False)
                if results and results[0].probs is not None:
                    probs = results[0].probs
                    top_idx = int(probs.top1)
                    top_conf = float(probs.top1conf)
                    raw_name = model.names[top_idx]

                    if top_conf >= conf_threshold:
                        mapped_label = normalize_label(raw_name)
                        predictions.append(mapped_label)
                        last_status = f"Deteksi: {mapped_label} ({top_conf:.2f})"
                    else:
                        # Di bawah threshold -> dianggap unknown -> dipetakan ke inorganic
                        predictions.append("inorganic")
                        last_status = f"Unknown ({top_conf:.2f}) -> inorganic"
                else:
                    # Jika tidak ada output probabilitas -> fallback ke inorganic
                    predictions.append("inorganic")
                    last_status = "Tidak terbaca -> inorganic"

                # Jika durasi window klasifikasi selesai, tentukan hasil mayoritas
                if elapsed >= cls_window_sec:
                    if predictions:
                        final_label = Counter(predictions).most_common(1)[0][0]
                    else:
                        final_label = "inorganic"

                    # Pengaman akhir: pastikan tidak pernah mengirim 'unknown'
                    if final_label not in ("organic", "inorganic"):
                        final_label = "inorganic"

                    print(f"[RESULT] Mengirim ke ESP32 -> CLS:{final_label}")
                    bridge.send_classification(final_label)

                    last_status = f"Terkirim: {final_label.upper()}"
                    in_q2 = False
                    predictions.clear()

            # Tampilkan teks status di jendela kamera
            display_frame = frame.copy()
            cv2.putText(
                display_frame,
                last_status,
                (15, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0) if not in_q2 else (0, 200, 255),
                2,
                cv2.LINE_AA,
            )
            if args.mock_serial:
                cv2.putText(
                    display_frame,
                    "Mock Mode: klik layar, tekan 't' untuk tes | 'q' keluar",
                    (15, display_frame.shape[0] - 15),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    1,
                    cv2.LINE_AA,
                )

            cv2.imshow(window_name, display_frame)
            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                print("[INFO] Keluar dari program.")
                break
            elif key == ord("t") and isinstance(bridge, MockSerialBridge):
                bridge.trigger_mock_q2()

    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan oleh pengguna.")
    finally:
        cam.release()
        bridge.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()