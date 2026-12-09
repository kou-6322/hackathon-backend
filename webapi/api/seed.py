import csv
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from api.database import AsyncSessionLocal
from api.models import Category

CSV_PATH = Path(__file__).resolve().parent.parent / "data/categories.csv"


async def seed_categories() -> None:
    async with AsyncSessionLocal() as db:
        count = await db.scalar(select(func.count()).select_from(Category))
        if count > 0:
            return

        with open(CSV_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                db.add(Category(
                    id=int(row["id"]),
                    name_en=row["name_en"],
                    name_ja=row["name_ja"] or None,
                    level=int(row["level"]),
                    parent_id=int(row["parent_id"]) if row["parent_id"] else None,
                ))

        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()