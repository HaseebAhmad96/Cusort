"""Pinned offline MiniLM. One bounded CPU call per section or query."""

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .artifacts import DIRECTORY, prepare


class TooLong(ValueError):
    pass


class Encoder:
    def __init__(self) -> None:
        prepare()
        config_tokenizer = Tokenizer.from_file(str(DIRECTORY / "tokenizer.json"))
        config_tokenizer.truncation = None
        config_tokenizer.padding = None
        self.tokenizer = config_tokenizer.compile()
        config = ort.SessionOptions()
        config.intra_op_num_threads = 2
        config.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(DIRECTORY / "model.onnx"), config, providers=["CPUExecutionProvider"]
        )

    def encode(self, text: str) -> list[float]:
        tokens = self.tokenizer.encode(text)
        if len(tokens.ids) > 256:
            raise TooLong("MiniLM token budget exceeded")
        mask = np.array([tokens.attention_mask], dtype=np.int64)
        inputs = {
            "input_ids": np.array([tokens.ids], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(mask),
        }
        states = self.session.run(None, inputs)[0]
        pooled = np.average(states[0], axis=0, weights=mask[0])
        norm = np.linalg.norm(pooled)
        if pooled.shape != (384,) or not np.isfinite(norm) or norm == 0:
            raise ValueError("Invalid embedding")
        return (pooled / norm).tolist()
