"""A small AI model that turns text into numbers, so that texts with a similar
meaning get similar numbers. "IoT" lands near "embedded systems".

The model is all-minilm (about 45 MB, Apache 2.0 license). Ollama runs it on this
computer, so nothing a student types is sent anywhere.

    ollama pull all-minilm
"""

import json
import urllib.request

MODEL = "all-minilm"
ADDRESS = "http://localhost:11434/api/embed"
AT_ONCE = 64


class ModelNotReady(Exception):
    """Ollama is not running, or the model is not downloaded."""


def embed(texts: list[str]) -> list[list[float]]:
    """A list of 384 numbers for each text. Every list has length 1, as an arrow."""
    vectors = []
    for start in range(0, len(texts), AT_ONCE):
        body = {"model": MODEL, "input": texts[start : start + AT_ONCE], "truncate": True}
        request = urllib.request.Request(
            ADDRESS, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                vectors += json.load(answer)["embeddings"]
        except (OSError, ValueError, KeyError) as error:
            raise ModelNotReady(f"No answer from the {MODEL} model: {error}") from error
    return vectors


def similarity(one: list[float], two: list[float]) -> float:
    """1 for the same meaning, about 0 for unrelated. Both arrows have length 1."""
    return sum(a * b for a, b in zip(one, two, strict=True))
