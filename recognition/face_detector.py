import glob
import os
import time
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import cv2
import numpy as np

from config import (
    MODEL_NAME,
    DET_SIZE,
    ONNX_INTRA_THREADS,
    DETECTION_MIN_INTERVAL_SEC,
)


def _make_ort_session_options():
    import onnxruntime as ort

    so = ort.SessionOptions()
    cpu_count = os.cpu_count() or 4
    so.intra_op_num_threads = max(1, min(int(ONNX_INTRA_THREADS), cpu_count))
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    # Suppress per-frame VerifyOutputSizes warning spam in console
    so.log_severity_level = 3
    return so


def _find_local_det_onnx(model_name: str) -> Optional[str]:
    model_dir = Path.home() / ".insightface" / "models" / model_name
    if not model_dir.is_dir():
        return None
    for pattern in ("det_*.onnx", "*det*.onnx"):
        for path in sorted(glob.glob(str(model_dir / pattern))):
            fname = os.path.basename(path).lower()
            if "2d106" in fname or "1k3d" in fname:
                continue
            return path
    return None


class _FastSCRFDDetector:
    """Direct ONNX Runtime SCRFD face detector (loads only det_10g.onnx in ~65ms, zero insightface import)."""

    def __init__(self, onnx_path: str, input_size: Tuple[int, int] = DET_SIZE, det_thresh: float = 0.5):
        import onnxruntime as ort

        self.input_size = (int(input_size[0]), int(input_size[1]))
        self.det_thresh = float(det_thresh)
        self.nms_thresh = 0.4
        self.session = ort.InferenceSession(
            onnx_path,
            sess_options=_make_ort_session_options(),
            providers=["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [o.name for o in self.session.get_outputs()]
        out_len = len(self.output_names)
        if out_len in (6, 9):
            self.fmc = 3
            self.feat_stride_fpn = (8, 16, 32)
            self.num_anchors = 2
            self.use_kps = out_len == 9
        else:
            self.fmc = 5
            self.feat_stride_fpn = (8, 16, 32, 64, 128)
            self.num_anchors = 1
            self.use_kps = out_len == 15
        self._center_cache: Dict[Tuple[int, int, int], np.ndarray] = {}

    @staticmethod
    def _nms(dets: np.ndarray, thresh: float) -> List[int]:
        x1, y1, x2, y2, scores = dets[:, 0], dets[:, 1], dets[:, 2], dets[:, 3], dets[:, 4]
        areas = (x2 - x1 + 1.0) * (y2 - y1 + 1.0)
        order = scores.argsort()[::-1]
        keep: List[int] = []
        while order.size > 0:
            i = int(order[0])
            keep.append(i)
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            w = np.maximum(0.0, xx2 - xx1 + 1.0)
            h = np.maximum(0.0, yy2 - yy1 + 1.0)
            inter = w * h
            ovr = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
            inds = np.where(ovr <= thresh)[0]
            order = order[inds + 1]
        return keep

    def _get_anchor_centers(self, height: int, width: int, stride: int) -> np.ndarray:
        key = (height, width, stride)
        centers = self._center_cache.get(key)
        if centers is None:
            centers = np.stack(np.mgrid[:height, :width][::-1], axis=-1).astype(np.float32)
            centers = (centers * stride).reshape((-1, 2))
            if self.num_anchors > 1:
                centers = np.stack([centers] * self.num_anchors, axis=1).reshape((-1, 2))
            self._center_cache[key] = centers
        return centers

    def get(self, img: np.ndarray) -> List[dict]:
        iw, ih = self.input_size
        im_ratio = float(img.shape[0]) / float(img.shape[1])
        model_ratio = float(ih) / float(iw)
        if im_ratio > model_ratio:
            new_h = ih
            new_w = int(new_h / im_ratio)
        else:
            new_w = iw
            new_h = int(new_w * im_ratio)
        det_scale = float(new_h) / float(img.shape[0])

        resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        det_img = np.zeros((ih, iw, 3), dtype=np.uint8)
        det_img[:new_h, :new_w, :] = resized

        blob = cv2.dnn.blobFromImage(
            det_img,
            1.0 / 128.0,
            (iw, ih),
            (127.5, 127.5, 127.5),
            swapRB=True,
        )
        net_outs = self.session.run(self.output_names, {self.input_name: blob})

        scores_list = []
        bboxes_list = []
        kpss_list = []
        for idx, stride in enumerate(self.feat_stride_fpn):
            scores = net_outs[idx].reshape(-1)
            pos_inds = np.where(scores >= self.det_thresh)[0]
            if pos_inds.size == 0:
                continue

            bbox_preds = net_outs[idx + self.fmc].reshape(-1, 4)[pos_inds] * stride
            centers = self._get_anchor_centers(ih // stride, iw // stride, stride)[pos_inds]

            x1 = centers[:, 0] - bbox_preds[:, 0]
            y1 = centers[:, 1] - bbox_preds[:, 1]
            x2 = centers[:, 0] + bbox_preds[:, 2]
            y2 = centers[:, 1] + bbox_preds[:, 3]
            bboxes = np.stack([x1, y1, x2, y2], axis=-1)

            scores_list.append(scores[pos_inds])
            bboxes_list.append(bboxes)

            if self.use_kps:
                kps_preds = net_outs[idx + self.fmc * 2].reshape(-1, 10)[pos_inds] * stride
                kps = np.empty((pos_inds.size, 5, 2), dtype=np.float32)
                for p in range(5):
                    kps[:, p, 0] = centers[:, 0] + kps_preds[:, p * 2]
                    kps[:, p, 1] = centers[:, 1] + kps_preds[:, p * 2 + 1]
                kpss_list.append(kps)

        if not scores_list:
            return []

        scores_all = np.concatenate(scores_list)
        bboxes_all = np.vstack(bboxes_list) / det_scale
        kpss_all = (np.vstack(kpss_list) / det_scale) if (self.use_kps and kpss_list) else None

        order = scores_all.argsort()[::-1]
        pre_det = np.hstack((bboxes_all, scores_all[:, None])).astype(np.float32, copy=False)[order]
        keep = self._nms(pre_det, self.nms_thresh)
        det = pre_det[keep]
        kpss_keep = kpss_all[order][keep] if kpss_all is not None else None

        faces: List[dict] = []
        for i in range(det.shape[0]):
            faces.append({
                "bbox": det[i, :4].copy(),
                "det_score": float(det[i, 4]),
                "kps": kpss_keep[i].copy() if kpss_keep is not None else None,
            })
        return faces


class AsyncFaceDetector:
    """Detektor wajah asinkron berbasis event dengan throttling agar UI tetap mulus."""

    def __init__(self, min_interval_sec: float = DETECTION_MIN_INTERVAL_SEC):
        self.latest_frame = None
        self.latest_frame_id = -1
        self.latest_faces = []
        self.min_interval_sec = float(min_interval_sec)

        self.lock = threading.Lock()
        self._frame_event = threading.Event()

        self.running = False
        self.thread = None

    def start(self):
        self.running = True
        self.thread = threading.Thread(
            target=self._loop,
            daemon=True,
        )
        self.thread.start()

    def update_frame(self, frame, frame_id: int = -1):
        with self.lock:
            if frame_id != -1 and frame_id == self.latest_frame_id:
                return
            self.latest_frame = frame
            self.latest_frame_id = frame_id
        self._frame_event.set()

    def get_faces(self):
        with self.lock:
            return self.latest_faces

    def _create_detector(self):
        det_onnx = _find_local_det_onnx(MODEL_NAME)
        if det_onnx is not None:
            try:
                return _FastSCRFDDetector(det_onnx, input_size=DET_SIZE)
            except Exception as e:
                print(f"[AsyncFaceDetector] Fast SCRFD init fallback: {e}")

        # Fallback (first-time model download if local buffalo_l ONNX does not exist yet)
        from insightface.app import FaceAnalysis

        app = FaceAnalysis(
            name=MODEL_NAME,
            allowed_modules=["detection"],
            providers=["CPUExecutionProvider"],
            sess_options=_make_ort_session_options(),
        )
        app.prepare(ctx_id=-1, det_size=DET_SIZE)
        return app

    def _loop(self):
        app = self._create_detector()
        last_run = 0.0

        while self.running:
            if not self._frame_event.wait(timeout=0.1):
                continue
            self._frame_event.clear()

            if not self.running:
                break

            now = time.perf_counter()
            wait_left = self.min_interval_sec - (now - last_run)
            if wait_left > 0.002:
                time.sleep(wait_left)

            with self.lock:
                frame = self.latest_frame
                self.latest_frame = None

            if frame is not None:
                last_run = time.perf_counter()
                faces = app.get(frame)
                with self.lock:
                    self.latest_faces = faces

    def stop(self):
        self.running = False
        self._frame_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        self.thread = None
