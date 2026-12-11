import numpy as np
from google.genai import types
from pydantic import BaseModel
from sqlalchemy import select

from api.database import get_db
from api.embedding import client
from api.models import Category, Item, Notification, Wish
import asyncio
import os

from api.mailer import send_mail

FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")

THRESHOLD = 0.5
RANK = {"new": 0, "like_new": 1, "good": 2, "fair": 3, "poor": 4}


class MatchResult(BaseModel):
    match: bool
    reason: str


async def judge(wish, item):
    res = await client.aio.models.generate_content(
        model="gemini-3.5-flash-lite",
                contents=(
            f"欲しいもの: {wish.description}\n"
            f"出品された商品: {item.name}\n"
            f"価格: {item.price}円\n"
            f"状態: {item.condition}\n"
            f"説明: {item.description[:500]}"
        ),
        config=types.GenerateContentConfig(
            system_instruction="欲しいものと出品された商品が合っているか判定する。確信が持てなければ false。理由は日本語で1文。",
            temperature=0,
            response_mime_type="application/json",
            response_schema=MatchResult,
        ),
    )
    return res.parsed


async def match_wishes(item_id: int):
    gen = get_db()
    db = await gen.__anext__()
    try:
        item = await db.get(Item, item_id)

        # 商品のカテゴリと、その親・祖父母の id
        ancestors = []
        cat = await db.get(Category, item.category_id)
        while cat is not None:
            ancestors.append(cat.id)
            cat = await db.get(Category, cat.parent_id) if cat.parent_id else None

        wishes = (await db.execute(select(Wish).where(Wish.user_id != item.seller_id))).scalars().all()
        wishes = [
            w for w in wishes
            if (w.max_price is None or item.price <= w.max_price)
            and (w.category_id is None or w.category_id in ancestors)
            and (w.condition is None or RANK[item.condition] <= RANK[w.condition])
        ]

        vec = np.array(item.embedding, dtype=np.float32)
        # 元のコード：1件でも Gemini やメールで失敗すると、全部の通知が保存されずに終わっていた
        # for w in wishes:
        #     sim = float(np.array(w.embedding, dtype=np.float32) @ vec)
        #     print(f"[match] wish={w.id} sim={sim:.3f}")
        #     if sim < THRESHOLD:
        #         continue
        #     result = await judge(w, item)
        #     if result.match:
        #         db.add(Notification(user_id=w.user_id, wish_id=w.id, item_id=item.id, reason=result.reason))
        #         if w.email:
        #             await asyncio.to_thread(
        #                 send_mail,
        #                 w.email,
        #                 f"ほしいものに合う商品が出品されました：{item.name}",
        #                 f"登録したほしいもの：{w.description}\n\n"
        #                 f"出品された商品：{item.name}（{item.price:,}円）\n"
        #                 f"理由：{result.reason}\n\n"
        #                 f"{FRONTEND_URL}/items/{item.id}",
        #             )
        # await db.commit()

        # 1件ずつ判定して、通知を保存してからメールを送る。失敗した1件はとばして次へ進む。
        for w in wishes:
            sim = float(np.array(w.embedding, dtype=np.float32) @ vec)
            print(f"[match] wish={w.id} sim={sim:.3f}")
            if sim < THRESHOLD:
                continue
            try:
                result = await judge(w, item)
            except Exception as e:
                print(f"[match] wish={w.id} 判定に失敗: {e}")
                continue
            if result is None or not result.match:
                continue
            db.add(Notification(user_id=w.user_id, wish_id=w.id, item_id=item.id, reason=result.reason))
            await db.commit()
            if w.email:
                try:
                    await asyncio.to_thread(
                        send_mail,
                        w.email,
                        # 件名に改行が入らないようにする（商品名は出品者が自由に決められるため）
                        f"ほしいものに合う商品が出品されました：{' '.join(item.name.split())}",
                        f"登録したほしいもの：{w.description}\n\n"
                        f"出品された商品：{item.name}（{item.price:,}円）\n"
                        f"理由：{result.reason}\n\n"
                        f"{FRONTEND_URL}/items/{item.id}",
                    )
                except Exception as e:
                    print(f"[match] wish={w.id} メール送信に失敗: {e}")
    except Exception as e:
        print(f"[match] 失敗: {e}")
    finally:
        await gen.aclose()