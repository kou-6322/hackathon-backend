from pathlib import Path

import numpy as np
from google import genai
from google.genai import types

MODEL = "gemini-embedding-001"
DIM = 768
TASK_TYPE = "CLUSTERING"

CENTROIDS_PATH = Path(__file__).resolve().parent.parent / "data" / "kmeans_centroids.npy"

client = genai.Client()  
centroids = np.load(CENTROIDS_PATH)


async def embed_text(text: str) -> np.ndarray:
    res = await client.aio.models.embed_content(
        model=MODEL,
        contents=text,
        config=types.EmbedContentConfig(task_type=TASK_TYPE, output_dimensionality=DIM),
    )
    vec = np.array(res.embeddings[0].values, dtype=np.float32)
    return vec / np.linalg.norm(vec)


def assign_cluster(vec: np.ndarray) -> int:

    distances = np.linalg.norm(centroids - vec, axis=1)
    return int(np.argmin(distances))

