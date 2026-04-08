"""Pandera schemas for raw CSV layers (used in ETL and later by the agent)."""

from __future__ import annotations

import pandera.pandas as pa
from pandera.pandas import Column, DataFrameSchema

ORDER_STATUSES = ("pending", "paid", "shipped", "cancelled")
CURRENCIES = ("INR", "USD")

products_schema = DataFrameSchema(
    {
        "product_id": Column(str, unique=True),
        "name": Column(str),
        "category": Column(str),
        "list_price": Column(float, pa.Check.ge(0)),
    },
    strict=True,
    coerce=True,
)

orders_schema = DataFrameSchema(
    {
        "order_id": Column(str, unique=True),
        "customer_id": Column(str),
        "order_ts": Column(pa.DateTime),
        "status": Column(str, pa.Check.isin(ORDER_STATUSES)),
        "total_amount": Column(float, pa.Check.ge(0)),
        "currency": Column(str, pa.Check.isin(CURRENCIES)),
    },
    strict=True,
    coerce=True,
)

order_items_schema = DataFrameSchema(
    {
        "order_id": Column(str),
        "product_id": Column(str),
        "qty": Column(int, pa.Check.gt(0)),
        "unit_price": Column(float, pa.Check.ge(0)),
    },
    strict=True,
    coerce=True,
)