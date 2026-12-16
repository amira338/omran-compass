"""Text embeddings on the CPU with ONNX Runtime (no PyTorch): small enough for a laptop with little free RAM.

Default model: intfloat/multilingual-e5-small (MIT), int8 ONNX file from its own Hugging Face repo.
e5 expects the prefixes "query: " and "passage: " and mean pooling; all of this is configurable
(app/core/config.py) so a stronger machine can use BAAI/bge-m3 instead.
"""
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.core.config import settings


class Embedder(Protocol):
    name: str

    def embed_queries(self, texts: list[str]) -> np.ndarray: ...
    def embed_passages(self, texts: list[str]) -> np.ndarray: ...


class XlmrSentencePiece:
    """XLM-RoBERTa tokenization (e5 / bge-m3) from the 5 MB SentencePiece file instead of the 17 MB
    tokenizer.json, which costs ~270 MB of RAM to load. Fairseq ids: piece id + 1, <s>=0, <pad>=1, </s>=2, <unk>=3."""
    BOS, PAD, EOS, UNK = 0, 1, 2, 3

    def __init__(self, path: str, max_tokens: int):
        import sentencepiece as spm
        self.sp = spm.SentencePieceProcessor(model_file=path)
        self.max = max_tokens

    def batch(self, texts: list[str]) -> tuple[np.ndarray, np.ndarray]:
        rows = [[self.BOS] + [i + 1 if i else self.UNK for i in self.sp.encode(t.strip())][:self.max - 2] + [self.EOS]
                for t in texts]
        width = max(len(r) for r in rows)
        ids = np.full((len(rows), width), self.PAD, dtype=np.int64)
        mask = np.zeros((len(rows), width), dtype=np.int64)
        for n, r in enumerate(rows):
            ids[n, :len(r)], mask[n, :len(r)] = r, 1
        return ids, mask


class HfTokenizer:
    def __init__(self, path: str, max_tokens: int):
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(path)
        self.tok.enable_truncation(max_tokens)
        self.tok.enable_padding()

    def batch(self, texts: list[str]) -> tuple[np.ndarray, np.ndarray]:
        enc = self.tok.encode_batch([t.strip() for t in texts])
        return (np.array([e.ids for e in enc], dtype=np.int64), np.array([e.attention_mask for e in enc], dtype=np.int64))


class OnnxEmbedder:
    def __init__(self, model_id: str, onnx_file: str, tokenizer_file: str, *, query_prefix: str = "",
                 passage_prefix: str = "", pooling: str = "mean", batch_size: int = 16, max_tokens: int = 512):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download

        self.name = model_id
        from app.core.config import settings
        local = settings.offline  # air-gapped: the local cache only, never a request to Hugging Face
        model_path = hf_hub_download(model_id, onnx_file, local_files_only=local)  # cached after the first run
        tok_path = hf_hub_download(model_id, tokenizer_file, local_files_only=local)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2  # leave the laptop usable while indexing
        opts.enable_cpu_mem_arena = False  # return activation memory after each batch (low-RAM laptops)
        self.session = ort.InferenceSession(model_path, opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self.tok = (XlmrSentencePiece(tok_path, max_tokens) if tokenizer_file.endswith(".model")
                    else HfTokenizer(tok_path, max_tokens))
        self.qp, self.pp, self.pooling, self.batch = query_prefix, passage_prefix, pooling, batch_size

    def _embed(self, texts: list[str]) -> np.ndarray:
        out = []
        for i in range(0, len(texts), self.batch):
            ids, mask = self.tok.batch(texts[i:i + self.batch])
            feeds = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.inputs:
                feeds["token_type_ids"] = np.zeros_like(ids)
            hidden = self.session.run(None, feeds)[0]
            if self.pooling == "cls":
                v = hidden[:, 0]
            else:
                v = (hidden * mask[..., None]).sum(1) / np.maximum(mask.sum(1, keepdims=True), 1)
            out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        return np.vstack(out).astype(np.float32) if out else np.zeros((0, 0), np.float32)

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._embed([self.qp + t for t in texts])

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed([self.pp + t for t in texts])


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    s = settings
    return OnnxEmbedder(s.embedding_model, s.embedding_onnx_file, s.embedding_tokenizer_file,
                        query_prefix=s.embedding_query_prefix, passage_prefix=s.embedding_passage_prefix,
                        pooling=s.embedding_pooling, batch_size=s.embedding_batch_size,
                        max_tokens=s.embedding_max_tokens)
