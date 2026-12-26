"""Create a small commerce database for local testing and for the eval harness.

    python3 scripts/make_demo_db.py /tmp/demo.db
"""
import os
import random
import sqlite3
import sys

DDL = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    city TEXT,
    signup_date TEXT
);
CREATE TABLE categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id),
    price REAL NOT NULL,
    stock_quantity INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL,
    total_amount REAL NOT NULL
);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER REFERENCES orders(id),
    product_id INTEGER REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL
);
CREATE TABLE support_tickets (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    subject TEXT,
    body TEXT,
    status TEXT,
    created_at TEXT
);
"""

CUSTOMERS = [("Aarav Sharma", "aarav@example.com", "Mumbai"), ("Diya Patel", "diya@example.com", "Ahmedabad"),
             ("Kabir Singh", "kabir@example.com", "Delhi"), ("Meera Nair", "meera@example.com", "Kochi"),
             ("Rohan Das", "rohan@example.com", "Bhubaneswar"), ("Isha Verma", "isha@example.com", "Pune"),
             ("Vikram Rao", "vikram@example.com", "Hyderabad"), ("Ananya Bose", "ananya@example.com", "Kolkata")]
CATEGORIES = ["Audio", "Wearables", "Home", "Accessories"]
PRODUCTS = [("Aura Buds", 0, 2499.0, 40), ("Aura Buds Pro", 0, 4999.0, 12), ("Pulse Watch", 1, 6999.0, 7),
            ("Pulse Watch Lite", 1, 3499.0, 0), ("Lumen Lamp", 2, 1899.0, 25), ("Lumen Lamp Mini", 2, 999.0, 60),
            ("Braided Cable", 3, 399.0, 150), ("Travel Case", 3, 749.0, 33), ("Desk Mat", 3, 1299.0, 5)]
STATUSES = ["delivered", "shipped", "processing", "cancelled"]


def build(path):
    if os.path.exists(path):
        os.remove(path)
    conn = sqlite3.connect(path)
    conn.executescript(DDL)
    random.seed(7)
    for index, (name, email, city) in enumerate(CUSTOMERS, start=1):
        conn.execute("INSERT INTO customers VALUES (?,?,?,?,?)",
                     (index, name, email, city, "2026-0%d-1%d" % (index % 9 + 1, index % 9)))
    for index, name in enumerate(CATEGORIES, start=1):
        conn.execute("INSERT INTO categories VALUES (?,?)", (index, name))
    for index, (name, category, price, stock) in enumerate(PRODUCTS, start=1):
        conn.execute("INSERT INTO products VALUES (?,?,?,?,?,1)", (index, name, category + 1, price, stock))
    for order_id in range(1, 21):
        customer = random.randint(1, len(CUSTOMERS))
        status = random.choice(STATUSES)
        items = random.sample(range(1, len(PRODUCTS) + 1), k=random.randint(1, 3))
        total = 0.0
        for product_id in items:
            price = PRODUCTS[product_id - 1][2]
            quantity = random.randint(1, 3)
            total += price * quantity
            conn.execute("INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
                         (order_id, product_id, quantity, price))
        conn.execute("INSERT INTO orders VALUES (?,?,?,?,?)",
                     (order_id, customer, "2026-12-%02d" % random.randint(1, 24), status, round(total, 2)))
    for ticket_id in range(1, 11):
        conn.execute("INSERT INTO support_tickets VALUES (?,?,?,?,?,?)",
                     (ticket_id, random.randint(1, len(CUSTOMERS)),
                      random.choice(["Refund request", "Where is my order", "Warranty", "Wrong item"]),
                      "Customer wrote in about an order.", random.choice(["open", "closed"]),
                      "2026-12-%02d" % random.randint(1, 24)))
    conn.commit()
    conn.close()
    return path


def build_postgres(dsn):
    """Same schema and data in Postgres, for testing the non-SQLite code path."""
    import psycopg2

    conn = psycopg2.connect(dsn)
    conn.autocommit = False
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS order_items, orders, support_tickets, products, categories, customers CASCADE")
        # SQLite's INTEGER PRIMARY KEY auto-assigns rowids; Postgres needs SERIAL for the same behaviour.
        postgres_ddl = DDL.replace("INTEGER PRIMARY KEY", "SERIAL PRIMARY KEY")
        for statement in [s.strip() for s in postgres_ddl.split(";") if s.strip()]:
            cur.execute(statement)
        for index, (name, email, city) in enumerate(CUSTOMERS, start=1):
            cur.execute("INSERT INTO customers VALUES (%s,%s,%s,%s,%s)",
                        (index, name, email, city, "2026-0%d-1%d" % (index % 9 + 1, index % 9)))
        for index, name in enumerate(CATEGORIES, start=1):
            cur.execute("INSERT INTO categories VALUES (%s,%s)", (index, name))
        for index, (name, category, price, stock) in enumerate(PRODUCTS, start=1):
            cur.execute("INSERT INTO products VALUES (%s,%s,%s,%s,%s,1)", (index, name, category + 1, price, stock))
        random.seed(7)
        for order_id in range(1, 21):
            customer = random.randint(1, len(CUSTOMERS))
            status = random.choice(STATUSES)
            items = random.sample(range(1, len(PRODUCTS) + 1), k=random.randint(1, 3))
            lines, total = [], 0.0
            for product_id in items:
                price = PRODUCTS[product_id - 1][2]
                quantity = random.randint(1, 3)
                total += price * quantity
                lines.append((product_id, quantity, price))
            # Postgres enforces the foreign key, so the order row must exist before its items.
            cur.execute("INSERT INTO orders VALUES (%s,%s,%s,%s,%s)",
                        (order_id, customer, "2026-12-%02d" % random.randint(1, 24), status, round(total, 2)))
            for product_id, quantity, price in lines:
                cur.execute("INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (%s,%s,%s,%s)",
                            (order_id, product_id, quantity, price))
        for ticket_id in range(1, 11):
            cur.execute("INSERT INTO support_tickets VALUES (%s,%s,%s,%s,%s,%s)",
                        (ticket_id, random.randint(1, len(CUSTOMERS)),
                         random.choice(["Refund request", "Where is my order", "Warranty", "Wrong item"]),
                         "Customer wrote in about an order.", random.choice(["open", "closed"]),
                         "2026-12-%02d" % random.randint(1, 24)))
        conn.commit()
    finally:
        conn.close()
    return dsn


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--postgres":
        print("created", build_postgres(sys.argv[2]))
    else:
        target = sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo.db"
        print("created", build(target))
