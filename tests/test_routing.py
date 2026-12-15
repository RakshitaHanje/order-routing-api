
from app.routing import (
    haversine_distance,
    estimate_trip_hours,
    check_driver_truck,
)
from app.models import OrderRequest


# -------------------------------
# Helper functions
# -------------------------------

def sample_driver():
    return {
        "driver_id": "D001",
        "name": "Test Driver",
        "licence_class": "LMV",
        "hazmat_certified": False,
        "depot": "BLR",
        "hours_driven_today": 2.0,
        "on_duty": True,
        "rating": 4.5,
    }


def sample_truck():
    return {
        "truck_id": "T001",
        "type": "mini",
        "capacity_kg": 1000,
        "capacity_m3": 5,
        "gvw_kg": 3000,
        "refrigerated": False,
        "hazmat_approved": False,
        "depot": "BLR",
        "status": "available",
    }


def sample_order():
    return OrderRequest(
        order_id="TEST001",
        customer="Test Customer",
        pickup_lat=12.9716,
        pickup_lon=77.5946,
        drop_lat=12.9352,
        drop_lon=77.6245,
        weight_kg=500,
        volume_m3=2,
        temp_controlled=False,
        hazmat=False,
        priority="standard",
    )


# -------------------------------
# Distance calculation tests
# -------------------------------

def test_same_location_distance_is_zero():
    distance = haversine_distance(
        12.9716, 77.5946,
        12.9716, 77.5946
    )
    assert distance == 0


def test_distance_is_positive():
    distance = haversine_distance(
        12.9716, 77.5946,
        19.0760, 72.8777
    )
    assert distance > 0


def test_distance_is_symmetric():
    distance1 = haversine_distance(
        12.9716, 77.5946,
        19.0760, 72.8777
    )

    distance2 = haversine_distance(
        19.0760, 72.8777,
        12.9716, 77.5946
    )

    assert abs(distance1 - distance2) < 0.001


def test_trip_hours_calculation():
    hours = estimate_trip_hours(20, 60)

    assert hours == 2.5


# -------------------------------
# Hard routing rule tests
# -------------------------------

def test_reject_insufficient_truck_capacity():
    driver = sample_driver()
    truck = sample_truck()
    order = sample_order()

    order.weight_kg = 1500

    reasons, _, _, _ = check_driver_truck(
        driver, truck, order, set(), set()
    )

    assert "Truck weight capacity is insufficient" in reasons


def test_reject_driver_not_on_duty():
    driver = sample_driver()
    driver["on_duty"] = False

    reasons, _, _, _ = check_driver_truck(
        driver, sample_truck(), sample_order(), set(), set()
    )

    assert "Driver is not on duty" in reasons


def test_reject_driver_daily_hours_exceeded():
    driver = sample_driver()
    driver["hours_driven_today"] = 8.9

    reasons, _, _, _ = check_driver_truck(
        driver, sample_truck(), sample_order(), set(), set()
    )

    assert "Driver daily 9-hour limit exceeded" in reasons


def test_reject_insufficient_volume_capacity():
    driver = sample_driver()
    truck = sample_truck()
    order = sample_order()

    order.volume_m3 = 10

    reasons, _, _, _ = check_driver_truck(
        driver, truck, order, set(), set()
    )

    assert "Truck volume capacity is insufficient" in reasons


def test_reject_non_refrigerated_truck():
    order = sample_order()
    order.temp_controlled = True

    reasons, _, _, _ = check_driver_truck(
        sample_driver(), sample_truck(), order, set(), set()
    )

    assert "Refrigerated truck required" in reasons


def test_reject_hazmat_without_certification():
    order = sample_order()
    order.hazmat = True

    reasons, _, _, _ = check_driver_truck(
        sample_driver(), sample_truck(), order, set(), set()
    )

    assert "Hazmat-approved truck required" in reasons
    assert "Hazmat-certified driver required" in reasons


def test_reject_lmv_driver_for_heavy_truck():
    driver = sample_driver()
    truck = sample_truck()

    truck["gvw_kg"] = 8000

    reasons, _, _, _ = check_driver_truck(
        driver, truck, sample_order(), set(), set()
    )

    assert "HMV licence required" in reasons


def test_reject_driver_and_truck_from_different_depots():
    driver = sample_driver()
    truck = sample_truck()

    truck["depot"] = "DEL"

    reasons, _, _, _ = check_driver_truck(
        driver, truck, sample_order(), set(), set()
    )

    assert "Driver and truck depots do not match" in reasons


def test_reject_pickup_more_than_100_km_from_depot():
    order = sample_order()

    order.pickup_lat = 19.0760
    order.pickup_lon = 72.8777

    reasons, _, _, _ = check_driver_truck(
        sample_driver(), sample_truck(), order, set(), set()
    )

    assert "Pickup is more than 100 km from depot" in reasons


def test_reject_already_assigned_driver():
    driver = sample_driver()

    reasons, _, _, _ = check_driver_truck(
        driver,
        sample_truck(),
        sample_order(),
        {"D001"},
        set()
    )

    assert "Driver is already assigned" in reasons


def test_reject_already_assigned_truck():
    truck = sample_truck()

    reasons, _, _, _ = check_driver_truck(
        sample_driver(),
        truck,
        sample_order(),
        set(),
        {"T001"}
    )

    assert "Truck is already assigned" in reasons


# -------------------------------
# API endpoint tests
# -------------------------------

def test_health_endpoint(test_client):
    response = test_client.get("/health")

    assert response.status_code == 200


def test_get_drivers_endpoint(test_client):
    response = test_client.get("/drivers")

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_trucks_endpoint(test_client):
    response = test_client.get("/trucks")

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_route_order_endpoint(test_client):
    order = {
        "order_id": "PYTEST001",
        "customer": "Test Customer",
        "pickup_lat": 12.9716,
        "pickup_lon": 77.5946,
        "drop_lat": 12.9352,
        "drop_lon": 77.6245,
        "weight_kg": 300,
        "volume_m3": 2,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard"
    }

    response = test_client.post("/orders/route", json=order)

    assert response.status_code == 200
    assert response.json()["routed"] is True



def test_order_retry_returns_existing_assignment(test_client):
    order = {
        "order_id": "PYTEST002",
        "customer": "Retry Test",
        "pickup_lat": 12.9716,
        "pickup_lon": 77.5946,
        "drop_lat": 12.9352,
        "drop_lon": 77.6245,
        "weight_kg": 300,
        "volume_m3": 2,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard"
    }

    first_response = test_client.post(
        "/orders/route", json=order
    )

    second_response = test_client.post(
        "/orders/route", json=order
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_data = first_response.json()
    second_data = second_response.json()

    assert first_data["routed"] is True
    assert second_data["routed"] is True

    assert (
        first_data["driver"]["driver_id"]
        == second_data["driver"]["driver_id"]
    )

    assert (
        first_data["truck"]["truck_id"]
        == second_data["truck"]["truck_id"]
    )


def test_reject_same_order_id_with_different_data(test_client):
    order = {
        "order_id": "PYTEST003",
        "customer": "Original Customer",
        "pickup_lat": 12.9716,
        "pickup_lon": 77.5946,
        "drop_lat": 12.9352,
        "drop_lon": 77.6245,
        "weight_kg": 300,
        "volume_m3": 2,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard"
    }

    first_response = test_client.post(
        "/orders/route", json=order
    )

    changed_order = order.copy()
    changed_order["customer"] = "Different Customer"

    second_response = test_client.post(
        "/orders/route", json=changed_order
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 409


def test_cancel_assignment(test_client):
    order = {
        "order_id": "PYTEST004",
        "customer": "Cancellation Test",
        "pickup_lat": 12.9716,
        "pickup_lon": 77.5946,
        "drop_lat": 12.9352,
        "drop_lon": 77.6245,
        "weight_kg": 300,
        "volume_m3": 2,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard"
    }

    route_response = test_client.post(
        "/orders/route", json=order
    )

    assert route_response.status_code == 200

    cancel_response = test_client.delete(
        "/assignments/PYTEST004"
    )

    assert cancel_response.status_code == 200
def test_complete_assignment_updates_driver_hours(test_client):
    order = {
        "order_id": "COMPLETE_TEST001",
        "customer": "Test Customer",
        "pickup_lat": 12.9716,
        "pickup_lon": 77.5946,
        "drop_lat": 12.9352,
        "drop_lon": 77.6245,
        "weight_kg": 300,
        "volume_m3": 2,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard"
    }

    route_response = test_client.post(
        "/orders/route",
        json=order
    )

    assert route_response.status_code == 200
    assert route_response.json()["routed"] is True

    driver_id = route_response.json()["driver"]["driver_id"]
    estimated_hours = route_response.json()["estimated_hours"]

    complete_response = test_client.post(
        f"/assignments/{order['order_id']}/complete"
    )

    assert complete_response.status_code == 200

    data = complete_response.json()

    assert data["driver_id"] == driver_id
    assert data["hours_added"] == estimated_hours
    assert data["total_hours_today"] > 0
def test_batch_routing_processes_express_first(test_client):
    orders = [
        {
            "order_id": "BATCH_STANDARD_TEST",
            "customer": "Standard Customer",
            "pickup_lat": 12.9716,
            "pickup_lon": 77.5946,
            "drop_lat": 12.9352,
            "drop_lon": 77.6245,
            "weight_kg": 300,
            "volume_m3": 2,
            "temp_controlled": False,
            "hazmat": False,
            "priority": "standard"
        },
        {
            "order_id": "BATCH_EXPRESS_TEST",
            "customer": "Express Customer",
            "pickup_lat": 12.9716,
            "pickup_lon": 77.5946,
            "drop_lat": 12.9352,
            "drop_lon": 77.6245,
            "weight_kg": 200,
            "volume_m3": 1,
            "temp_controlled": False,
            "hazmat": False,
            "priority": "express"
        }
    ]

    response = test_client.post(
        "/orders/route-batch",
        json={"orders": orders}
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_orders"] == 2
    assert data["successful"] == 2
    assert data["unsuccessful"] == 0

    assert data["results"][0]["routed"] is True
    assert data["results"][1]["routed"] is True

    # Express order should be processed first.
    assert data["results"][0]["driver"]["driver_id"] == (
        test_client.get(
            f"/assignments/BATCH_EXPRESS_TEST"
        ).json()["driver_id"]
    )
def test_database_prevents_duplicate_open_resources(test_client):
    import sqlite3
    from app.database import get_connection

    order = {
        "order_id": "INDEX_TEST001",
        "customer": "Index Test",
        "pickup_lat": 12.9716,
        "pickup_lon": 77.5946,
        "drop_lat": 12.9352,
        "drop_lon": 77.6245,
        "weight_kg": 300,
        "volume_m3": 2,
        "temp_controlled": False,
        "hazmat": False,
        "priority": "standard"
    }

    response = test_client.post("/orders/route", json=order)

    assert response.status_code == 200

    assigned = response.json()
    driver_id = assigned["driver"]["driver_id"]
    truck_id = assigned["truck"]["truck_id"]

    connection = get_connection()

    try:
        # Attempt to reuse the same driver.
        try:
            connection.execute(
                """
                INSERT INTO assignments
                (order_id, order_data, driver_id, truck_id, result, status)
                VALUES (?, ?, ?, ?, ?, 'open')
                """,
                ("INDEX_TEST002", "{}", driver_id, "FAKE_TRUCK", "{}")
            )
            assert False, "Duplicate open driver was allowed"
        except sqlite3.IntegrityError:
            pass

        connection.rollback()

        # Attempt to reuse the same truck.
        try:
            connection.execute(
                """
                INSERT INTO assignments
                (order_id, order_data, driver_id, truck_id, result, status)
                VALUES (?, ?, ?, ?, ?, 'open')
                """,
                ("INDEX_TEST003", "{}", "FAKE_DRIVER", truck_id, "{}")
            )
            assert False, "Duplicate open truck was allowed"
        except sqlite3.IntegrityError:
            pass

    finally:
        connection.close()