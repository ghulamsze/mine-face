"""
Modul Profiling Kinerja Pipeline (utils/perf.py).
Diaktifkan hanya jika environment variable MINEFACE_PERF == "1".
Nol overhead jika dinonaktifkan (no-op context manager & fungsi instan).
"""

import os
import time
from collections import defaultdict
from contextlib import contextmanager

PERF_ENABLED = os.environ.get("MINEFACE_PERF", "0") == "1"


class PerfTracker:
    """Melacak durasi setiap tahapan pipeline dan menghitung statistik agregat."""
    def __init__(self):
        self.timings = defaultdict(list)
        self.frame_count = 0
        self.start_time = time.perf_counter()

    def record(self, stage: str, duration_ms: float):
        if not PERF_ENABLED:
            return
        self.timings[stage].append(duration_ms)

    def tick_frame(self):
        if not PERF_ENABLED:
            return
        self.frame_count += 1

    def get_summary(self) -> dict:
        """Mengembalikan ringkasan statistik per tahapan pipeline."""
        summary = {}
        for stage, times in self.timings.items():
            if not times:
                continue
            summary[stage] = {
                "count": len(times),
                "avg_ms": sum(times) / len(times),
                "min_ms": min(times),
                "max_ms": max(times),
                "last_ms": times[-1],
            }
        elapsed = time.perf_counter() - self.start_time
        fps = self.frame_count / elapsed if elapsed > 0 else 0.0
        return {
            "fps": fps,
            "total_frames": self.frame_count,
            "elapsed_sec": elapsed,
            "stages": summary,
        }

    def print_summary(self):
        """Mencetak laporan ringkasan profil pipeline ke konsol."""
        stats = self.get_summary()
        print("\n" + "=" * 65)
        print("MINEFACE PIPELINE PERFORMANCE REPORT")
        print("=" * 65)
        print(f"Total Frames : {stats['total_frames']}")
        print(f"Total Time   : {stats['elapsed_sec']:.2f} s")
        print(f"Average FPS  : {stats['fps']:.2f} FPS")
        print("-" * 65)
        print(f"{'STAGE':<26} | {'AVG (ms)':<10} | {'MIN (ms)':<10} | {'MAX (ms)':<10}")
        print("-" * 65)
        for stage, data in sorted(stats["stages"].items()):
            print(f"{stage:<26} | {data['avg_ms']:<10.3f} | {data['min_ms']:<10.3f} | {data['max_ms']:<10.3f}")
        print("=" * 65 + "\n")


# Global singleton instance
_tracker = PerfTracker()


@contextmanager
def measure_stage(stage_name: str):
    """Context manager untuk mengukur durasi tahapan pipeline."""
    if not PERF_ENABLED:
        yield
        return
    t0 = time.perf_counter()
    try:
        yield
    finally:
        t1 = time.perf_counter()
        _tracker.record(stage_name, (t1 - t0) * 1000.0)


def tick_frame():
    _tracker.tick_frame()


def get_perf_summary():
    return _tracker.get_summary()


def print_perf_summary():
    _tracker.print_summary()


def reset_perf():
    global _tracker
    _tracker = PerfTracker()
