"""Sentence vectors for the "Ask" box (language model all-MiniLM-L6-v2).

The model files live in assets/ai/ and are the very files the visitor's browser
uses, so papers (embedded here, at build time) and questions (embedded in the
browser) land in the same vector space. Everything here is optional: without
onnxruntime/tokenizers or the model files, the Ask box simply works with words.

Vectors are L2-normalised mean-pooled token states (384 numbers), stored as int8
with one scale per vector.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "assets" / "ai"
MODEL, VOCAB = AI / "model.bin", AI / "vocab.txt"
DIM = 384
MAX_TOKENS = 256      # what the model was trained with; longer texts are cut


def available() -> bool:
    return MODEL.exists() and VOCAB.exists()


_MODEL_ID = None


def model_id() -> str:
    """Short fingerprint of the model: a new model invalidates all stored vectors."""
    global _MODEL_ID
    if _MODEL_ID is None:
        _MODEL_ID = hashlib.sha256(MODEL.read_bytes()).hexdigest()[:12] if MODEL.exists() else "none"
    return _MODEL_ID


def text_key(text: str) -> str:
    """'<model>:<text hash>': a vector is reused only for the same model and text."""
    return model_id() + ":" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def current(key: str | None) -> bool:
    return bool(key) and key.split(":", 1)[0] == model_id()


def pack(vec) -> str:
    """unit vector -> 'scale|base64(int8)'"""
    import numpy as np
    v = np.asarray(vec, dtype=np.float32)
    s = float(np.abs(v).max()) or 1.0
    q = np.clip(np.rint(v / s * 127), -127, 127).astype(np.int8)
    return f"{s:.7g}|" + base64.b64encode(q.tobytes()).decode("ascii")


def unpack(packed: str):
    import numpy as np
    s, b = packed.split("|", 1)
    q = np.frombuffer(base64.b64decode(b), dtype=np.int8).astype(np.float32)
    return q * (float(s) / 127)


class Encoder:
    """One text at a time, exactly as in the browser (int8 activations are
    quantised per call, so batching would shift the numbers slightly)."""

    def __init__(self):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import BertWordPieceTokenizer
        raw = MODEL.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.np = np
        self.sess = ort.InferenceSession(raw, opts, providers=["CPUExecutionProvider"])
        self.tok = BertWordPieceTokenizer(str(VOCAB), lowercase=True)
        self.tok.enable_truncation(max_length=MAX_TOKENS)

    def ids(self, text: str) -> list[int]:
        return self.tok.encode(text).ids

    def encode(self, text: str):
        np = self.np
        ids = np.array([self.ids(text)], dtype=np.int64)
        mask = np.ones_like(ids)
        h = self.sess.run(None, {"input_ids": ids, "attention_mask": mask,
                                 "token_type_ids": np.zeros_like(ids)})[0][0]
        v = h.mean(axis=0)
        return v / (np.linalg.norm(v) or 1.0)
