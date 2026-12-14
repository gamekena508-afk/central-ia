"""One resident model per worker. State is independent of the synthesis lock."""
import threading
import time
import uuid

VERSION = "V04.3"

class OmniLifecycle:
    def __init__(self):
        self._lock = threading.RLock()
        self._state = "STOPPED"
        self.model = None
        self._startup_id = uuid.uuid4().hex
        self._timing = {}
        self._error = None
        self._attempts = None
        self._load_count = 0

    def snapshot(self):
        with self._lock:
            return {"lifecycle_version": VERSION, "startup_id": self._startup_id,
                    "worker_state": self._state, "ready": self._state in {"READY","BUSY"},
                    "engine_loaded": self.model is not None,
                    "load_count":self._load_count, "warmup_attempts":self._attempts,
                    "startup_timing_ms":dict(self._timing), "startup_error":self._error}

    def initialize(self, loader, warm):
        with self._lock:
            if self._state != "STOPPED":
                return self.snapshot()
            self._state = "LOADING"
            self._load_count += 1
        start = time.perf_counter()
        try:
            model = loader()
            loaded = time.perf_counter()
            with self._lock:
                self.model = model
                self._timing["load_ms"] = round((loaded-start)*1000,3)
                self._state = "WARMING"
            result = warm(model)
            if result.get("status") != "WARMED":
                raise RuntimeError("silent_warmup_not_approved")
            with self._lock:
                self._attempts = result.get("attempts")
                self._timing["warm_ms"] = round((time.perf_counter()-loaded)*1000,3)
                self._timing["total_ms"] = round((time.perf_counter()-start)*1000,3)
                self._state = "READY"
        except Exception as exc:
            with self._lock:
                self._state = "ERROR"
                self._error = type(exc).__name__
                self._timing["total_ms"] = round((time.perf_counter()-start)*1000,3)
                self.model = None
        return self.snapshot()

    def begin_job(self):
        with self._lock:
            if self._state != "READY" or self.model is None:
                return False
            self._state = "BUSY"
            return True

    def end_job(self):
        with self._lock:
            if self._state == "BUSY":
                self._state = "READY"

    def stop(self):
        with self._lock:
            self.model = None
            self._state = "STOPPED"
