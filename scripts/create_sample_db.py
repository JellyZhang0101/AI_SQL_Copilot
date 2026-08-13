from __future__ import annotations

import csv
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "demo_ecommerce.db"
ORDERS_CSV = DATA_DIR / "demo_orders.csv"
SEED = 20260803


REGIONS = ["华东", "华北", "华南", "西南"]
SEGMENTS = ["个人", "小微企业", "企业"]
STATUSES = ["completed", "completed", "completed", "shipped", "processing", "cancelled"]
PRODUCTS = [
    (1, "无线鼠标", "电脑配件", 129.0),
    (2, "机械键盘", "电脑配件", 399.0),
    (3, "USB-C 扩展坞", "电脑配件", 299.0),
    (4, "降噪耳机", "数码音频", 899.0),
    (5, "蓝牙音箱", "数码音频", 459.0),
    (6, "智能手环", "智能设备", 269.0),
    (7, "智能手表", "智能设备", 1099.0),
    (8, "便携显示器", "办公设备", 1399.0),
    (9, "人体工学支架", "办公设备", 349.0),
    (10, "高清摄像头", "办公设备", 529.0),
    (11, "移动固态硬盘", "存储设备", 699.0),
    (12, "高速存储卡", "存储设备", 189.0),
]


def create_database() -> None:
    rng = random.Random(SEED)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.unlink(missing_ok=True)

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(
            """
            CREATE TABLE customers (
                customer_id INTEGER PRIMARY KEY,
                customer_name TEXT NOT NULL,
                region TEXT NOT NULL,
                segment TEXT NOT NULL,
                signup_date TEXT NOT NULL
            );

            CREATE TABLE products (
                product_id INTEGER PRIMARY KEY,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                unit_price REAL NOT NULL CHECK(unit_price > 0)
            );

            CREATE TABLE orders (
                order_id INTEGER PRIMARY KEY,
                customer_id INTEGER NOT NULL,
                order_date TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
            );

            CREATE TABLE order_items (
                order_item_id INTEGER PRIMARY KEY,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                discount REAL NOT NULL DEFAULT 0 CHECK(discount >= 0 AND discount < 1),
                FOREIGN KEY(order_id) REFERENCES orders(order_id),
                FOREIGN KEY(product_id) REFERENCES products(product_id)
            );

            CREATE INDEX idx_customers_region ON customers(region);
            CREATE INDEX idx_orders_customer ON orders(customer_id);
            CREATE INDEX idx_orders_date ON orders(order_date);
            CREATE INDEX idx_order_items_order ON order_items(order_id);
            CREATE INDEX idx_order_items_product ON order_items(product_id);
            """
        )

        customers = []
        start_signup = date(2024, 1, 1)
        for customer_id in range(1, 61):
            customers.append(
                (
                    customer_id,
                    f"客户{customer_id:03d}",
                    REGIONS[(customer_id - 1) % len(REGIONS)],
                    SEGMENTS[(customer_id * 2) % len(SEGMENTS)],
                    (start_signup + timedelta(days=rng.randint(0, 640))).isoformat(),
                )
            )
        connection.executemany(
            "INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers
        )
        connection.executemany(
            "INSERT INTO products VALUES (?, ?, ?, ?)", PRODUCTS
        )

        orders = []
        order_items = []
        start_order = date(2025, 1, 1)
        item_id = 1
        for order_id in range(1, 301):
            customer_id = rng.randint(1, 60)
            order_date = start_order + timedelta(days=rng.randint(0, 544))
            status = rng.choice(STATUSES)
            orders.append((order_id, customer_id, order_date.isoformat(), status))

            product_ids = rng.sample(range(1, len(PRODUCTS) + 1), rng.randint(1, 4))
            for product_id in product_ids:
                quantity = rng.randint(1, 5)
                discount = rng.choice([0.0, 0.0, 0.05, 0.10, 0.15, 0.20])
                order_items.append((item_id, order_id, product_id, quantity, discount))
                item_id += 1

        connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", orders)
        connection.executemany(
            "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", order_items
        )

    with ORDERS_CSV.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["order_id", "customer_id", "order_date", "status"])
        writer.writerows(orders)

    print(f"Created {DB_PATH} with {len(customers)} customers, {len(PRODUCTS)} products, "
          f"{len(orders)} orders and {len(order_items)} order items.")


if __name__ == "__main__":
    create_database()
