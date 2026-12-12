"""全商品の埋め込みとクラスタを、今の商品名で作り直す。

元々の商品は英語名で埋め込みを作ったあと名前だけ日本語にしたので、
日本語の検索語と比べると、日本語名で作られた新しい出品ばかり近く見えていた。

使い方（api コンテナの中で）:
    docker exec -it webapi-api-1 python reembed_items.py           # 件数を数えるだけ
    docker exec -it webapi-api-1 python reembed_items.py --apply   # 書き換える
"""
import asyncio
import sys

import numpy as np
from google.genai import types
from sqlalchemy import select

from api.database import AsyncSessionLocal
from api.embedding import DIM, MODEL, TASK_TYPE, assign_cluster, client
from api.models import Item

BATCH = 100  # 1回の API 呼び出しで埋め込む件数


async def embed_batch(texts: list[str]) -> np.ndarray:
    res = await client.aio.models.embed_content(
        model=MODEL,
        contents=texts,
        config=types.EmbedContentConfig(task_type=TASK_TYPE, output_dimensionality=DIM),
    )
    vecs = np.array([e.values for e in res.embeddings], dtype=np.float32)
    # embed_text と同じく長さを1にそろえる
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


async def main(apply: bool) -> None:
    async with AsyncSessionLocal() as db:
        items = (await db.execute(select(Item).order_by(Item.id))).scalars().all()
        print(f"商品: {len(items)} 件")
        if not apply:
            print("--apply を付けると書き換えます")
            return

        changed = 0
        for start in range(0, len(items), BATCH):
            chunk = items[start:start + BATCH]
            vecs = await embed_batch([i.name for i in chunk])
            for item, vec in zip(chunk, vecs):
                cluster = assign_cluster(vec)
                if item.cluster_id != cluster:
                    changed += 1
                item.embedding = vec.tolist()
                item.cluster_id = cluster
            await db.commit()
            print(f"{start + len(chunk)} / {len(items)} 件 完了")
        print(f"クラスタが変わった商品: {changed} 件")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
