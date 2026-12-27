import glob
import os
import os.path as osp
import threading
from pathlib import Path
from typing import Optional
import cv2
import numpy as np

from config import MODEL_NAME, ONNX_INTRA_THREADS


# Standard ArcFace 112x112 5-point reference landmarks (matches insightface.utils.face_align)
_ARCFACE_DST = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


def _make_encoder_session_options():
    import onnxruntime as ort

    so = ort.SessionOptions()
    cpu_count = os.cpu_count() or 4
    so.intra_op_num_threads = max(1, min(int(ONNX_INTRA_THREADS), cpu_count))
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.log_severity_level = 3
    return so


def _find_local_rec_onnx(model_name: str) -> Optional[str]:
    model_dir = Path.home() / ".insightface" / "models" / model_name
    if not model_dir.is_dir():
        return None
    onnx_files = sorted(glob.glob(str(model_dir / "*.onnx")))
    for path in onnx_files:
        fname = osp.basename(path).lower()
        if "w600k" in fname or "glint" in fname or "rec" in fname or "arcface" in fname:
            return path
    for path in onnx_files:
        fname = osp.basename(path).lower()
        if "det_" in fname or "2d106" in fname or "1k3d" in fname or "genderage" in fname:
            continue
        return path
    return None


class _FastArcFaceSession:
    """Direct ONNX Runtime ArcFace embedder (zero insightface/skimage import, 0.999999 cosine parity)."""

    def __init__(self, onnx_path: str):
        import onnxruntime as ort

        self.session = ort.InferenceSession(
            onnx_path,
            sess_options=_make_encoder_session_options(),
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

    def encode_from_kps(self, frame_bgr: np.ndarray, kps: np.ndarray) -> Optional[np.ndarray]:
        lmk = np.asarray(kps, dtype=np.float32).reshape(5, 2)
        M, _ = cv2.estimateAffinePartial2D(lmk, _ARCFACE_DST, method=cv2.LMEDS)
        if M is None:
            return None
        aligned = cv2.warpAffine(frame_bgr, M, (112, 112), borderValue=0.0)
        blob = cv2.dnn.blobFromImage(
            aligned,
            1.0 / 127.5,
            (112, 112),
            (127.5, 127.5, 127.5),
            swapRB=True,
        )
        raw = self.session.run([self.output_name], {self.input_name: blob})[0]
        return np.asarray(raw, dtype=np.float32).flatten()


class FaceEncoder:
    """Kelas untuk menghasilkan embedding wajah menggunakan ArcFace."""

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        self.model = None
        self._fast_session: Optional[_FastArcFaceSession] = None
        self.lock = threading.Lock()

    def _load_model(self) -> None:
        """Memuat model pengenalan wajah (ArcFace) langsung lewat ONNX Runtime."""
        if self._fast_session is not None or self.model is not None:
            return

        rec_onnx = _find_local_rec_onnx(self.model_name)
        if rec_onnx is not None:
            try:
                self._fast_session = _FastArcFaceSession(rec_onnx)
                return
            except Exception as e:
                print(f"[FaceEncoder] Fast ONNX init fallback: {e}")

        # Fallback: first-time model download via insightface
        import insightface
        from insightface.utils.storage import ensure_available

        model_dir = ensure_available("models", self.model_name, root="~/.insightface")
        onnx_files = sorted(glob.glob(osp.join(model_dir, "*.onnx")))

        sess_opts = _make_encoder_session_options()
        rec_model = None
        for onnx_file in onnx_files:
            fname = osp.basename(onnx_file).lower()
            if "det_" in fname or "2d106" in fname or "1k3d" in fname or "genderage" in fname:
                continue
            model = insightface.model_zoo.get_model(
                onnx_file,
                providers=["CPUExecutionProvider"],
                sess_options=sess_opts,
            )
            if model is not None and getattr(model, "taskname", None) == "recognition":
                model.prepare(ctx_id=-1)
                rec_model = model
                break

        if rec_model is None:
            raise RuntimeError(
                f"Model recognition tidak ditemukan di dalam paket '{self.model_name}' pada direktori: {model_dir}"
            )

        self.model = rec_model

    def warmup(self) -> None:
        """Memuat model lebih awal di background thread agar deteksi pertama tidak lag."""
        with self.lock:
            self._load_model()

    def encode(self, frame_bgr: np.ndarray, face) -> Optional[np.ndarray]:
        """Menghasilkan representasi vektor (L2-normalized embedding) dari wajah."""
        if frame_bgr is None or face is None:
            return None

        if isinstance(face, dict):
            kps = face.get("kps")
        elif hasattr(face, "kps"):
            kps = face.kps
        else:
            return None

        if kps is None:
            return None

        with self.lock:
            if self._fast_session is None and self.model is None:
                self._load_model()

            try:
                if self._fast_session is not None:
                    raw_emb = self._fast_session.encode_from_kps(frame_bgr, kps)
                else:
                    if isinstance(face, dict):
                        from insightface.app.common import Face
                        face_obj = Face(kps=kps)
                    else:
                        face_obj = face
                    raw_emb = self.model.get(frame_bgr, face_obj)
            except Exception:
                return None

            if raw_emb is None:
                return None

            raw_emb = np.asarray(raw_emb, dtype=np.float32).flatten()
            norm = float(np.linalg.norm(raw_emb))
            if norm == 0.0 or not np.isfinite(norm):
                return None

            return (raw_emb / norm).astype(np.float32)
