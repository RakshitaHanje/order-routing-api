
import json

from fastapi import FastAPI, HTTPException

from app.models import OrderRequest, BatchOrderRequest
from app.data_loader import load_drivers, load_trucks
from app.routing import select_best_pair
from app.database import (
    initialize_database,
    fetch_driver_hours,
    fetch_open_resource_ids,
    fetch_all_assignments,
    fetch_assignment,
    reserve_assignment,
    update_assignment_status
)


app = FastAPI(
    title="Order Routing API",
    description="API to assign valid drivers and trucks to orders",
    version="1.0.0"
)


# Load fleet data and initialize the database
drivers = load_drivers()
trucks = load_trucks()

initialize_database(drivers)


def format_assignment(row):
    return {
        "order_id": row["order_id"],
        "order": json.loads(row["order_data"]),
        "driver_id": row["driver_id"],
        "truck_id": row["truck_id"],
        "result": json.loads(row["result"]),
        "status": row["status"]
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "message": "Order Routing API is running"
    }


@app.get("/drivers")
def get_drivers(available_only: bool = False):
    hours = fetch_driver_hours()
    assigned_drivers, _ = fetch_open_resource_ids()

    result = []

    for driver in drivers:
        item = driver.copy()
        item["hours_driven_today"] = hours[item["driver_id"]]

        if available_only:
            if not item["on_duty"]:
                continue

            if item["driver_id"] in assigned_drivers:
                continue

        result.append(item)

    return result


@app.get("/trucks")
def get_trucks(available_only: bool = False):
    _, assigned_trucks = fetch_open_resource_ids()

    if not available_only:
        return trucks

    return [
        truck for truck in trucks
        if truck["status"] == "available"
        and truck["truck_id"] not in assigned_trucks
    ]


@app.post("/orders/route")
def route_order(order: OrderRequest):

    # Check whether this order was already submitted
    existing = fetch_assignment(order.order_id)

    if existing:
        if existing["order_data"] != json.dumps(
            order.model_dump(), sort_keys=True
        ):
            raise HTTPException(
                status_code=409,
                detail="Order ID already exists with different data"
            )

        if existing["status"] == "open":
            return json.loads(existing["result"])

        raise HTTPException(
            status_code=409,
            detail="This order has already been completed or cancelled"
        )

    assigned_drivers, assigned_trucks = fetch_open_resource_ids()
    current_hours = fetch_driver_hours()

    # Use the latest saved driver hours
    current_drivers = []

    for driver in drivers:
        item = driver.copy()
        item["hours_driven_today"] = current_hours[item["driver_id"]]
        current_drivers.append(item)

    result = select_best_pair(
        order,
        current_drivers,
        trucks,
        assigned_drivers,
        assigned_trucks
    )

    if not result["routed"]:
        return result

    try:
        return reserve_assignment(order, result)

    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))


@app.get("/assignments")
def get_assignments():
    rows = fetch_all_assignments()
    return [format_assignment(row) for row in rows]


@app.get("/assignments/{order_id}")
def get_assignment(order_id: str):
    row = fetch_assignment(order_id)

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Assignment not found"
        )

    return format_assignment(row)


@app.delete("/assignments/{order_id}")
def cancel_assignment(order_id: str):
    result = update_assignment_status(order_id, "cancelled")

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Open assignment not found"
        )

    return {
        "message": "Assignment cancelled successfully",
        "order_id": order_id
    }


@app.post("/assignments/{order_id}/complete")
def complete_assignment(order_id: str):
    result = update_assignment_status(order_id, "completed")

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Open assignment not found"
        )

    driver_id = result["driver_id"]
    hours = result["result"]["estimated_hours"]

    updated_hours = fetch_driver_hours()[driver_id]

    return {
        "message": "Order completed successfully",
        "order_id": order_id,
        "driver_id": driver_id,
        "hours_added": hours,
        "total_hours_today": round(updated_hours, 2)
    }

@app.post("/orders/route-batch")
def route_batch(batch: BatchOrderRequest):
    # Process express and more constrained orders first.
    orders = sorted(
        batch.orders,
        key=lambda order: (
            order.priority != "express",
            not (order.hazmat or order.temp_controlled),
            -order.weight_kg,
            order.order_id
        )
    )

    results = []

    for order in orders:
        order_data = json.dumps(order.model_dump(), sort_keys=True)

        # Check whether this order already exists.
        existing = fetch_assignment(order.order_id)

        if existing:
            if existing["order_data"] != order_data:
                results.append({
                    "order_id": order.order_id,
                    "routed": False,
                    "reason": "Order ID already exists with different data"
                })
                continue

            if existing["status"] == "open":
                results.append(json.loads(existing["result"]))
            else:
                results.append({
                    "order_id": order.order_id,
                    "routed": False,
                    "reason": "Order already has a completed or cancelled assignment"
                })
            continue

        # Read currently occupied resources.
        assigned_drivers, assigned_trucks = fetch_open_resource_ids()

        # Read the latest saved driver hours.
        saved_hours = fetch_driver_hours()

        current_drivers = [
            {
                **driver,
                "hours_driven_today": saved_hours.get(
                    driver["driver_id"],
                    driver["hours_driven_today"]
                )
            }
            for driver in drivers
        ]

        # Find the best valid driver and truck.
        result = select_best_pair(
            order,
            current_drivers,
            trucks,
            assigned_drivers,
            assigned_trucks
        )

        if not result["routed"]:
            results.append({
                "order_id": order.order_id,
                **result
            })
            continue

        # Save the assignment in SQLite.
        try:
            saved_result = reserve_assignment(order, result)
            results.append(saved_result)

        except ValueError as error:
            results.append({
                "order_id": order.order_id,
                "routed": False,
                "reason": str(error)
            })

    successful = sum(
        1 for result in results if result.get("routed") is True
    )

    return {
        "total_orders": len(results),
        "successful": successful,
        "unsuccessful": len(results) - successful,
        "results": results
    }
