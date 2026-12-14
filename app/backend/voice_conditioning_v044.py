"""Opt-in single-entry conditioning cache, owned by one resident model.
Never caches generated utterances; invalidates on source identity/revision or transcript.
"""
from __future__ import annotations
import threading
import time
from pathlib import Path
import weakref

class ConditioningCache:
    def __init__(self):
        self.lock=threading.RLock()
        self.entry=None
    def get(self, model, reference, transcript, reference_sha256):
        started=time.perf_counter()
        path=Path(reference).resolve()
        def key():
            st=path.stat()
            return (str(path),st.st_size,st.st_mtime_ns,st.st_ctime_ns,reference_sha256,transcript,True)
        with self.lock:
            current=key()
            if self.entry and self.entry[0]() is model and self.entry[1]==current:
                return self.entry[2],True,(time.perf_counter()-started)*1000
            self.entry=None
            prompt=model.create_voice_clone_prompt(ref_audio=str(path),ref_text=transcript,preprocess_prompt=True)
            if key()==current:
                self.entry=(weakref.ref(model),current,prompt)
            return prompt,False,(time.perf_counter()-started)*1000
    def clear(self):
        with self.lock:self.entry=None
