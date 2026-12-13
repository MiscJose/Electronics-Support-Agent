import os
import psycopg2

from datetime import datetime, timedelta

from config import RETURN_WINDOW_DAYS

def check_window(order_date, now=None):
    now = now or datetime.now()
    return now <= order_date + timedelta(days=RETURN_WINDOW_DAYS)

def find_order(order_id):
    conn, cur = None, None 
    try:
        conn = psycopg2.connect(os.getenv("DATABASE_URL"))
        cur = conn.cursor()

        query = "select order_id, order_date from orders where order_id = %s"

        cur.execute(query, (order_id,))

        result = cur.fetchone()

        if not result:
            return None 
        else:
            order_id, order_date = result
            return {"order_id": order_id, "order_date": order_date}
    except psycopg2.DataError:
        # The text is not a usable order id (for example a number too large for the column). That is "not found".
        # Other database errors, such as an outage, are not caught: they must not look like a missing order.
        return None

    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()    

def get_order_item(order_id):
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select i.item_id, i.product_id, i.item_price, p.name "
                "from order_items i join products p on p.product_id = i.product_id "
                "where i.order_id = %s order by i.item_id",
                (order_id,),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if row is None:
        raise ValueError(f"order {order_id} has no item")
    item_id, product_id, item_price, product_name = row
    return {"item_id": item_id, "product_id": product_id, "product_name": product_name, "item_price": item_price}


def get_section(section_id):
    """Heading and text of one manual section, or None if it no longer exists."""
    if section_id is None:
        return None
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    try:
        with conn.cursor() as cur:
            cur.execute("select heading, content from manual_sections where section_id = %s", (section_id,))
            row = cur.fetchone()
    finally:
        conn.close()
    return {"section_id": section_id, "heading": row[0], "content": row[1]} if row else None


def section_in_manual(section_id, product_id):
    """True if the section exists and is part of this product's manual."""
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select 1 from manual_sections where section_id = %s and product_id = %s",
                (section_id, product_id),
            )
            return cur.fetchone() is not None
    finally:
        conn.close()
