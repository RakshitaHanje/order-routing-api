
import sqlite3
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

import os

DATABASE_PATH = Path(
    os.environ.get(
        "ORDER_ROUTING_DB",
        str(BASE_DIR / "data" / "assignments.db")
    )
)

def get_connection():
    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(drivers):
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS assignments (
                order_id TEXT PRIMARY KEY,
                order_data TEXT NOT NULL,
                driver_id TEXT NOT NULL,
                truck_id TEXT NOT NULL,
                result TEXT NOT NULL,
                status TEXT NOT NULL
                    CHECK(status IN ('open', 'completed', 'cancelled'))
            )
        """)
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_open_driver
            ON assignments(driver_id)
            WHERE status = 'open'
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_open_truck
            ON assignments(truck_id)
            WHERE status = 'open'
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS driver_hours (
                driver_id TEXT PRIMARY KEY,
                hours_driven_today REAL NOT NULL
            )
        """)

        for driver in drivers:
            connection.execute(
                """
                INSERT OR IGNORE INTO driver_hours
                (driver_id, hours_driven_today)
                VALUES (?, ?)
                """,
                (
                    driver["driver_id"],
                    driver["hours_driven_today"]
                )
            )

        connection.commit()

    finally:
        connection.close()


def fetch_driver_hours():
    connection = get_connection()

    try:
        rows = connection.execute(
            "SELECT driver_id, hours_driven_today FROM driver_hours"
        ).fetchall()

        return {
            row["driver_id"]: row["hours_driven_today"]
            for row in rows
        }

    finally:
        connection.close()


def fetch_open_resource_ids():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT driver_id, truck_id
            FROM assignments
            WHERE status = 'open'
        """).fetchall()

        drivers = {row["driver_id"] for row in rows}
        trucks = {row["truck_id"] for row in rows}

        return drivers, trucks

    finally:
        connection.close()


def fetch_all_assignments():
    connection = get_connection()

    try:
        rows = connection.execute(
            "SELECT * FROM assignments"
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def fetch_assignment(order_id):
    connection = get_connection()

    try:
        row = connection.execute(
            "SELECT * FROM assignments WHERE order_id = ?",
            (order_id,)
        ).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


def reserve_assignment(order, result):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        existing = connection.execute(
            "SELECT * FROM assignments WHERE order_id = ?",
            (order.order_id,)
        ).fetchone()

        order_data = json.dumps(
            order.model_dump(),
            sort_keys=True
        )

        if existing:
            if existing["order_data"] != order_data:
                raise ValueError(
                    "Order ID already exists with different data"
                )

            if existing["status"] != "open":
                raise ValueError(
                    "This order already has a terminal assignment"
                )

            connection.commit()
            return json.loads(existing["result"])

        driver_id = result["driver"]["driver_id"]
        truck_id = result["truck"]["truck_id"]

        occupied = connection.execute(
            """
            SELECT order_id FROM assignments
            WHERE status = 'open'
            AND (driver_id = ? OR truck_id = ?)
            """,
            (driver_id, truck_id)
        ).fetchone()

        if occupied:
            raise ValueError(
                "Driver or truck has already been assigned"
            )

        connection.execute(
            """
            INSERT INTO assignments
            (order_id, order_data, driver_id, truck_id, result, status)
            VALUES (?, ?, ?, ?, ?, 'open')
            """,
            (
                order.order_id,
                order_data,
                driver_id,
                truck_id,
                json.dumps(result)
            )
        )

        connection.commit()
        return result

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def update_assignment_status(order_id, new_status):
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        row = connection.execute(
            """
            SELECT driver_id, status, result
            FROM assignments
            WHERE order_id = ?
            """,
            (order_id,)
        ).fetchone()

        if row is None or row["status"] != "open":
            connection.rollback()
            return None

        result = json.loads(row["result"])

        if new_status == "completed":
            driver_id = row["driver_id"]
            hours = result["estimated_hours"]

            connection.execute(
                """
                UPDATE driver_hours
                SET hours_driven_today = hours_driven_today + ?
                WHERE driver_id = ?
                """,
                (hours, driver_id)
            )

        connection.execute(
            """
            UPDATE assignments
            SET status = ?
            WHERE order_id = ?
            """,
            (new_status, order_id)
        )

        connection.commit()

        return {
            "driver_id": row["driver_id"],
            "result": result
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
