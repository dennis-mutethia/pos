
from datetime import datetime

import pytz

from utils.db import Db


def load_stock(stock_date):
    """
    Create missing stock records for a given date.

    - Processes all products across all shops.
    - Carries forward stock from the latest available previous record.
    - Deducts quantities sold from the previous stock record.
    - New products start with zero opening stock.
    - Existing stock records are never overwritten.
    - Safe to execute multiple times.
    """

    db = Db()

    query = """
        WITH products AS (
            SELECT
                id,
                shop_id,
                name,
                category_id,
                purchase_price,
                selling_price
            FROM products
        )

        INSERT INTO stock (
            stock_date,
            product_id,
            name,
            category_id,
            purchase_price,
            selling_price,
            opening,
            additions,
            shop_id,
            created_at,
            created_by
        )

        SELECT
            %s::date,
            p.id,

            COALESCE(latest.name, p.name),

            COALESCE(
                latest.category_id,
                p.category_id
            ),

            COALESCE(
                latest.purchase_price,
                p.purchase_price
            ),

            COALESCE(
                latest.selling_price,
                p.selling_price
            ),

            COALESCE(latest.opening, 0)
            +
            COALESCE(latest.additions, 0)
            -
            COALESCE(latest.sold, 0),

            0,

            p.shop_id,

            CURRENT_TIMESTAMP AT TIME ZONE 'Africa/Nairobi',

            0

        FROM products p

        LEFT JOIN LATERAL (
            SELECT
                s.id,
                s.name,
                s.category_id,
                s.purchase_price,
                s.selling_price,
                s.opening,
                s.additions,
                COALESCE(sales.sold, 0) AS sold

            FROM stock s

            LEFT JOIN LATERAL (
                SELECT SUM(be.qty) AS sold
                FROM bill_entries be
                WHERE
                    be.stock_id = s.id
                    AND be.bill_id > 0
            ) sales ON TRUE

            WHERE
                s.product_id = p.id
                AND s.shop_id = p.shop_id
                AND s.stock_date < %s::date

            ORDER BY s.stock_date DESC

            LIMIT 1

        ) latest ON TRUE

        WHERE NOT EXISTS (
            SELECT 1
            FROM stock existing
            WHERE
                existing.stock_date = %s::date
                AND existing.product_id = p.id
                AND existing.shop_id = p.shop_id
        )

        ON CONFLICT (stock_date, product_id, shop_id)
        DO NOTHING
    """

    try:
        db.ensure_connection()

        # Ensure the current month's partition exists.
        # db.create_current_month_partition()

        with db.conn.cursor() as cursor:
            cursor.execute(
                query,
                (
                    stock_date,
                    stock_date,
                    stock_date
                )
            )

            inserted = cursor.rowcount

        db.conn.commit()

        return inserted

    except Exception:
        db.conn.rollback()
        raise


if __name__ == '__main__':

    current_date = datetime.now(
        pytz.timezone("Africa/Nairobi")
    ).strftime('%Y-%m-%d')

    inserted = load_stock(stock_date=current_date)

    print(
        f"Daily stock loader completed. "
        f"Date: {current_date}, "
        f"Records inserted: {inserted}"
    )
