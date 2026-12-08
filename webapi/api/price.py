import json
import os
from pathlib import Path

import numpy as np
from google import genai
from google.genai import types
from pydantic import BaseModel

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
params = dict(np.load(DATA_DIR / "price_model.npz"))
with open(DATA_DIR / "price_vocab.json") as f:
    vocab = json.load(f)

# ===== gemini_price.py と必ず同じにする =====
PRICE_MODEL = os.environ.get("GEMINI_PRICE_MODEL", "gemini-3.5-flash-lite")
SYSTEM_INSTRUCTION = (
    "You estimate prices for second-hand items listed on Mercari US in 2023. "
    "For each item, give the typical selling price in US dollars as a number. "
    "Use only the given information. Answer for every item, using its index i."
)

# アプリの状態 → MerRec の状態の番号と名前
CONDITIONS = {
    "new": (1, "New"),
    "like_new": (2, "Like new"),
    "good": (3, "Good"),
    "fair": (4, "Fair"),
    "poor": (5, "Poor"),
}

client = genai.Client()


class Guess(BaseModel):
    i: int
    price: float


def describe(name: str, cat_path: str, condition: str) -> str:
    return f"{name} | category: {cat_path} | condition: {condition}"


async def gemini_guess(text: str) -> float | None:
    """Gemini に1件の価格（ドル）を予想させる。失敗したら None。"""
    try:
        res = await client.aio.models.generate_content(
            model=PRICE_MODEL,
            contents=f"0: {text}",
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0,
                response_mime_type="application/json",
                response_schema=list[Guess],
            ),
        )
        for g in res.parsed or []:
            if g.i == 0 and g.price > 0:
                return g.price
    except Exception as e:
        print("gemini_guess failed:", e)
    return None


def code(col: str, value: int | None) -> int:
    """id を、学習のときの番号に変える。知らない値は 0。"""
    if value is None:
        return 0
    return vocab[col].get(str(value), 0)


def predict_usd(name_vec: np.ndarray, cond_id: int, c0: int | None, c1: int | None, c2: int | None,
                gemini_usd: float | None) -> float:
    """train_price.py の numpy_forward と同じ計算で、価格（ドル）を出す。"""
    p = params
    if gemini_usd is None:
        g = 0.0  # 予想がなければ、学習データの平均の位置にする
    else:
        g = (np.log1p(gemini_usd) - float(p["gemini_mean"])) / float(p["gemini_std"])

    h = np.concatenate([
        name_vec,
        p["e_cond_weight"][code("item_condition_id", cond_id)],
        p["e_c0_weight"][code("c0_id", c0)],
        p["e_c1_weight"][code("c1_id", c1)],
        p["e_c2_weight"][code("c2_id", c2)],
        np.array([g], dtype=np.float32),
    ])
    h = np.maximum(p["mlp_0_weight"] @ h + p["mlp_0_bias"], 0)
    h = np.maximum(p["mlp_3_weight"] @ h + p["mlp_3_bias"], 0)
    log_price = float((p["mlp_5_weight"] @ h + p["mlp_5_bias"])[0])
    return float(np.expm1(log_price))