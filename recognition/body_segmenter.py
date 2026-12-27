import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

from config import ASSETS_DIR, ONNX_INTRA_THREADS


BODY_SEG_MODEL_PATH = ASSETS_DIR / "models" / "human_segmentation_pphumanseg_2023mar.onnx"
BODY_SEG_SIZE = 192
BODY_SEG_MIN_INTERVAL_SEC = 0.07  # ~14 Hz background segmentation (zero GUI thread cost)


def _make_seg_session_options():
    import onnxruntime as ort

    so = ort.SessionOptions()
    cpu_count = os.cpu_count() or 4
    so.intra_op_num_threads = max(1, min(2, int(ONNX_INTRA_THREADS), cpu_count))
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.log_severity_level = 3
    return so


class AsyncBodySegmenter:
    """Real neural full-body person segmentation (OpenCV Zoo PP-HumanSeg ONNX)."""

    def __init__(self, model_path: Path = BODY_SEG_MODEL_PATH, min_interval_sec: float = BODY_SEG_MIN_INTERVAL_SEC):
        self.model_path = Path(model_path)
        self.min_interval_sec = float(min_interval_sec)

        self._lock = threading.Lock()
        self._event = threading.Event()
        self._latest_frame = None
        self._latest_frame_id = -1
        self._latest_mask: Optional[np.ndarray] = None  # 192x192 uint8 (0 or 255)

        self.running = False
        self.ready = False
        self.thread = None
        self._morph_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))

    def start(self):
        if not self.model_path.exists():
            print(f"[BodySegmenter] Model not found: {self.model_path}")
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def update_frame(self, frame: np.ndarray, frame_id: int = -1):
        if not self.running:
            return
        with self._lock:
            if frame_id != -1 and frame_id == self._latest_frame_id:
                return
            self._latest_frame = frame
            self._latest_frame_id = frame_id
        self._event.set()

    def get_mask(self) -> Optional[np.ndarray]:
        with self._lock:
            return self._latest_mask

    def _run_inference(self, sess, inp_name: str, frame_bgr: np.ndarray) -> np.ndarray:
        small = cv2.resize(frame_bgr, (BODY_SEG_SIZE, BODY_SEG_SIZE), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32)
        blob = ((rgb * (1.0 / 127.5)) - 1.0).transpose(2, 0, 1)[None, ...]
        out = sess.run(None, {inp_name: blob})[0]
        # Class 1 = human foreground probability
        fg_prob = out[0, 1]
        mask = (fg_prob > 0.48).astype(np.uint8) * 255
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self._morph_kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self._morph_kernel)
        return mask

    def _loop(self):
        try:
            import onnxruntime as ort

            sess = ort.InferenceSession(
                str(self.model_path),
                sess_options=_make_seg_session_options(),
                providers=["CPUExecutionProvider"],
            )
            inp_name = sess.get_inputs()[0].name
            self.ready = True
        except Exception as e:
            print(f"[BodySegmenter] Failed to load ONNX model: {e}")
            return

        last_run = 0.0
        while self.running:
            if not self._event.wait(timeout=0.15):
                continue
            self._event.clear()
            if not self.running:
                break

            now = time.perf_counter()
            wait_left = self.min_interval_sec - (now - last_run)
            if wait_left > 0.002:
                time.sleep(wait_left)

            with self._lock:
                frame = self._latest_frame
                self._latest_frame = None

            if frame is not None:
                last_run = time.perf_counter()
                try:
                    mask = self._run_inference(sess, inp_name, frame)
                    with self._lock:
                        self._latest_mask = mask
                except Exception:
                    pass

    def stop(self):
        self.running = False
        self._event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        self.thread = None


# Precomputed coordinate grids for ultra-fast 192x192 multi-person Voronoi partitioning
_GRID_Y, _GRID_X = np.mgrid[0:BODY_SEG_SIZE, 0:BODY_SEG_SIZE].astype(np.float32)


def assign_masks_to_tracks(
    mask_192: Optional[np.ndarray],
    tracks: list,
    frame_shape: Tuple[int, int],
) -> Dict[int, np.ndarray]:
    """Partitions a real 192x192 human segmentation mask across active tracked faces.

    - Separated people -> each face claims its own exact connected body component.
    - Touching/overlapping people -> shared component is split cleanly along torso axes
      while staying 100% bounded to the real neural foreground mask (zero templates).
    """
    if mask_192 is None or not tracks:
        return {}

    fh, fw = frame_shape[:2]
    if fw <= 0 or fh <= 0:
        return {}

    sx = BODY_SEG_SIZE / float(fw)
    sy = BODY_SEG_SIZE / float(fh)

    valid_tracks = []
    for t in tracks:
        bbox = getattr(t, "bbox", None)
        if bbox is None:
            continue
        x1 = float(bbox[0]) * sx
        y1 = float(bbox[1]) * sy
        x2 = float(bbox[2]) * sx
        y2 = float(bbox[3]) * sy
        cx = (x1 + x2) * 0.5
        cy = (y1 + y2) * 0.5
        valid_tracks.append((t.track_id, x1, y1, x2, y2, cx, cy))

    if not valid_tracks:
        return {}

    # Single tracked person: keep all connected human components overlapping or beneath the face
    if len(valid_tracks) == 1:
        tid = valid_tracks[0][0]
        return {tid: mask_192}

    # Multi-person: label connected foreground components first
    num_labels, labels = cv2.connectedComponents(mask_192, connectivity=8)
    result: Dict[int, np.ndarray] = {
        vt[0]: np.zeros((BODY_SEG_SIZE, BODY_SEG_SIZE), dtype=np.uint8)
        for vt in valid_tracks
    }

    if num_labels <= 1:
        return result

    # Map each face bbox to the component label(s) it overlaps
    comp_owners: Dict[int, List[int]] = {lbl: [] for lbl in range(1, num_labels)}
    for idx, (tid, x1, y1, x2, y2, cx, cy) in enumerate(valid_tracks):
        ix1 = max(0, min(BODY_SEG_SIZE - 1, int(x1)))
        iy1 = max(0, min(BODY_SEG_SIZE - 1, int(y1)))
        ix2 = max(ix1 + 1, min(BODY_SEG_SIZE, int(x2)))
        iy2 = max(iy1 + 1, min(BODY_SEG_SIZE, int(y2)))
        patch = labels[iy1:iy2, ix1:ix2]
        nz = patch[patch > 0]
        if nz.size > 0:
            vals, counts = np.unique(nz, return_counts=True)
            best_lbl = int(vals[int(np.argmax(counts))])
            comp_owners[best_lbl].append(idx)

    for lbl in range(1, num_labels):
        comp_mask = labels == lbl
        if int(np.count_nonzero(comp_mask)) < 25:
            continue
        owners = comp_owners.get(lbl, [])

        if len(owners) == 1:
            tid = valid_tracks[owners[0]][0]
            result[tid][comp_mask] = 255
            continue

        # Either 2+ touching people share this component, or a detached limb/arm belongs to nearest person
        candidates = owners if len(owners) >= 2 else list(range(len(valid_tracks)))
        ys = _GRID_Y[comp_mask]
        xs = _GRID_X[comp_mask]

        best_cost = np.full(xs.shape, np.inf, dtype=np.float32)
        best_owner = np.zeros(xs.shape, dtype=np.int32)

        for ci in candidates:
            _, x1, y1, x2, y2, cx, _ = valid_tracks[ci]
            # Weighted torso-axis distance: strongly prefers pixels aligned horizontally & below own face
            dx = np.abs(xs - cx) * 1.45
            dy_above = np.maximum(0.0, y1 - ys) * 2.2
            dy_below = np.maximum(0.0, ys - y2) * 0.22
            cost = dx + dy_above + dy_below
            better = cost < best_cost
            best_cost[better] = cost[better]
            best_owner[better] = ci

        for ci in candidates:
            tid = valid_tracks[ci][0]
            sub = best_owner == ci
            if np.any(sub):
                result[tid][ys[sub].astype(np.int32), xs[sub].astype(np.int32)] = 255

    return result
