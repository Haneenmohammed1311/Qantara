"""Test doubles: a fake language model and a fake (hashing) embedding function for Chroma."""
import hashlib
import re

from chromadb import Documents, EmbeddingFunction, Embeddings


class FakeLLM:
    """Returns queued replies and records the prompts it was given."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts: list[str] = []

    def generate_json(self, system, prompt, json_schema):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class HashEmbedding(EmbeddingFunction):
    """Deterministic bag-of-words embedding. Needs no download, so Chroma tests run anywhere.
    It matches shared words only, so it is NOT a replacement for the real multilingual model."""

    def __init__(self) -> None:
        pass

    def __call__(self, input: Documents) -> Embeddings:
        out = []
        for text in input:
            vec = [0.0] * 256
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                if len(word) > 2:
                    vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1.0
            out.append(vec)
        return out

    @staticmethod
    def name() -> str:
        return "hash-test"

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config: dict) -> "HashEmbedding":
        return HashEmbedding()
