"""
Seed script for billing products.

Usage (from backend directory):
    python -m scripts.seed_products

Or via docker-compose:
    docker-compose exec backend python -m scripts.seed_products
"""

import uuid
from datetime import datetime, timezone

from app.core.database import AsyncSessionLocal
from app.modules.billing.models import Product
from app.modules.feature_credit_config import FeatureCreditConfigService


PRODUCTS = [
    # ── Credit packs (web platform) ─────────────────────────────────────────
    {
        "platform": "web",
        "product_id": "credits_50",
        "name": "50 Credits",
        "product_type": "credit_pack",
        "credits": 50,
        "monthly_quota": 0,
        "price_cents": 499,
        "currency": "USD",
    },
    {
        "platform": "web",
        "product_id": "credits_100",
        "name": "100 Credits",
        "product_type": "credit_pack",
        "credits": 100,
        "monthly_quota": 0,
        "price_cents": 999,
        "currency": "USD",
    },
    {
        "platform": "web",
        "product_id": "credits_500",
        "name": "500 Credits",
        "product_type": "credit_pack",
        "credits": 500,
        "monthly_quota": 0,
        "price_cents": 3999,
        "currency": "USD",
    },
    # ── Subscription plans (web platform) ───────────────────────────────────
    {
        "platform": "web",
        "product_id": "pro_monthly",
        "name": "Pro Monthly",
        "product_type": "subscription",
        "credits": 0,
        "monthly_quota": 300,
        "price_cents": 1999,
        "currency": "USD",
    },
    {
        "platform": "web",
        "product_id": "pro_yearly",
        "name": "Pro Yearly",
        "product_type": "subscription",
        "credits": 0,
        "monthly_quota": 300,
        "price_cents": 15999,  # ~$160/year, saves $8 vs monthly
        "currency": "USD",
    },
    # ── iOS (mirrors of web products) ───────────────────────────────────────
    {
        "platform": "ios",
        "product_id": "ios_credits_50",
        "name": "50 Credits",
        "product_type": "credit_pack",
        "credits": 50,
        "monthly_quota": 0,
        "price_cents": 499,
        "currency": "USD",
    },
    {
        "platform": "ios",
        "product_id": "ios_credits_100",
        "name": "100 Credits",
        "product_type": "credit_pack",
        "credits": 100,
        "monthly_quota": 0,
        "price_cents": 999,
        "currency": "USD",
    },
    {
        "platform": "ios",
        "product_id": "ios_pro_monthly",
        "name": "Pro Monthly",
        "product_type": "subscription",
        "credits": 0,
        "monthly_quota": 300,
        "price_cents": 1999,
        "currency": "USD",
    },
    # ── Android ──────────────────────────────────────────────────────────────
    {
        "platform": "android",
        "product_id": "android_credits_50",
        "name": "50 Credits",
        "product_type": "credit_pack",
        "credits": 50,
        "monthly_quota": 0,
        "price_cents": 499,
        "currency": "USD",
    },
    {
        "platform": "android",
        "product_id": "android_credits_100",
        "name": "100 Credits",
        "product_type": "credit_pack",
        "credits": 100,
        "monthly_quota": 0,
        "price_cents": 999,
        "currency": "USD",
    },
    {
        "platform": "android",
        "product_id": "android_pro_monthly",
        "name": "Pro Monthly",
        "product_type": "subscription",
        "credits": 0,
        "monthly_quota": 300,
        "price_cents": 1999,
        "currency": "USD",
    },
]


async def seed_products() -> None:
    async with AsyncSessionLocal() as session:
        from sqlalchemy import select

        for spec in PRODUCTS:
            stmt = select(Product).where(
                Product.platform == spec["platform"],
                Product.product_id == spec["product_id"],
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                for key, value in spec.items():
                    setattr(existing, key, value)
                print(f"  updated  {spec['platform']}/{spec['product_id']}")
            else:
                session.add(Product(**spec))
                print(f"  inserted {spec['platform']}/{spec['product_id']}")

        feature_configs = await FeatureCreditConfigService(session).list_configs()
        print(f"  ensured {len(feature_configs)} feature credit configs")

        await session.commit()

    print(f"\nDone — {len(PRODUCTS)} products seeded.")


if __name__ == "__main__":
    import asyncio
    import sys
    from pathlib import Path

    # Make app package importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

    asyncio.run(seed_products())
