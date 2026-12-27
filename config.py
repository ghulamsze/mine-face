from pathlib import Path

# ========================================================
# PATHS
# ========================================================
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
FONT_DIR = ASSETS_DIR / "fonts"
BACKGROUND_PATH = ASSETS_DIR / "background.png"
DATABASE_DIR = BASE_DIR / "database"  # PLACEHOLDER, needs calibration


# ========================================================
# APPLICATION & DISPLAY
# ========================================================
WINDOW_NAME = "MineFace"
BASE_WIDTH = 400
BASE_HEIGHT = 711

# ========================================================
# CAMERA CONFIGURATION (NATIVE CAMERA)
# ========================================================
NATIVE_CAMERA_INDEX = 0
CAMERA_SOURCE = NATIVE_CAMERA_INDEX
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FPS = 30
CAMERA_MIRROR = True
AUTO_FLASH_ENABLED = True        # Flash layar putih otomatis saat gelap (default ON)
FLASH_STRENGTH_DEFAULT = 100     # 0..100% ketinggian cahaya flash layar
FLASH_ON_LUMA = 75.0             # Aktifkan flash layar putih saat ruangan gelap (< 75)
FLASH_OFF_LUMA = 120.0           # Matikan kembali saat ruangan cukup terang (> 120, cegah kedip)
AUTO_BRIGHTNESS_ENABLED = False  # Angkat kecerahan gambar kamera (default OFF)
BRIGHTNESS_LEVEL_DEFAULT = 60    # 0..100% ketinggian cahaya auto brightness

# ========================================================
# RECOGNITION & TRACKING
# ========================================================
MODEL_NAME = "buffalo_l"
DET_SIZE = (256, 256)
ONNX_INTRA_THREADS = 4  # Balanced P-core thread cap (prevents startup/UI starvation across workers)
DETECTION_MIN_INTERVAL_SEC = 0.05  # Max ~20 Hz detection; tracker smooths at display FPS
RECOGNITION_PENDING_COOLDOWN_SEC = 0.18
RECOGNITION_UNKNOWN_COOLDOWN_SEC = 1.5
RECOGNITION_VERIFIED_COOLDOWN_SEC = 3.5
CONNECTION_TIMEOUT = 3.0
STIFFNESS = 0.25
MAX_MISSING_FRAMES = 15
RECOGNITION_THRESHOLD = 0.50  # PLACEHOLDER, needs calibration
DUPLICATE_FACE_THRESHOLD = 0.65  # PLACEHOLDER, needs calibration

# ========================================================
# REGISTRATION PARAMETERS
# ========================================================
TARGET_REGISTRATION_SAMPLES = 5  # Sampel wajah yang dibutuhkan
MIN_FACE_SIZE = 60
MIN_FACE_BRIGHTNESS = 20.0
MAX_FACE_BRIGHTNESS = 240.0
MIN_LAPLACIAN_VAR = 15.0
MIN_SAMPLE_INTERVAL_SEC = 0.15
MAX_INTRA_SAMPLE_SIMILARITY = 0.999
FRAME_MARGIN_RATIO = 0.01

# ========================================================
# TEMPORAL VERIFICATION PARAMETERS
# ========================================================
VERIFICATION_WINDOW_SIZE = 5  # PLACEHOLDER, needs calibration
VERIFICATION_MIN_MATCHES = 3  # PLACEHOLDER, needs calibration
VERIFICATION_MIN_SIMILARITY = 0.50  # PLACEHOLDER, needs calibration
VERIFICATION_SWITCH_STREAK = 4  # PLACEHOLDER, needs calibration




# ========================================================
# POSE ESTIMATION & GUIDED REGISTRATION
# ========================================================
POSE_MIRROR_YAW = CAMERA_MIRROR  # Selaras dengan orientasi mirror kamera
POSE_YAW_THRESHOLD = 0.18  # Rasio offset hidung horizontal, PLACEHOLDER, needs calibration
POSE_PITCH_UP_THRESHOLD = 0.35  # Rasio vertikal hidung ke atas, PLACEHOLDER, needs calibration
POSE_PITCH_DOWN_THRESHOLD = 0.65  # Rasio vertikal hidung ke bawah, PLACEHOLDER, needs calibration
POSE_HOLD_TIME_SEC = 0.0  # Detik minimal pose ditahan
REGISTRATION_STEPS = ["FRONT"]  # Urutan langkah registrasi
SAMPLES_PER_STEP = 5  # Sampel per langkah (total = 5)

# ========================================================
# HUD & XP CONFIGURATION
# ========================================================
XP_MAX_PEOPLE = 5  # Kapasitas maksimal pemain untuk bar XP penuh, PLACEHOLDER, needs calibration

# ========================================================
# TEMPORARY PLAYER DATA
# ========================================================
PLAYER_NAME = "Muh Ghulam Al Firdaus Ramadhan"
PLAYER_NIM = "60900125061"