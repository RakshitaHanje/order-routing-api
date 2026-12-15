
import pandas as pd
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def load_csv(filename):
    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    return pd.read_csv(file_path, dtype=str)


def parse_boolean(value, column_name):
    value = str(value).strip().lower()

    if value == "true":
        return True
    if value == "false":
        return False

    raise ValueError(
        f"Invalid boolean value in {column_name}: {value}"
    )


def load_drivers():
    drivers = load_csv("drivers.csv")

    required_columns = [
        "driver_id", "name", "licence_class",
        "hazmat_certified", "depot",
        "hours_driven_today", "on_duty", "rating"
    ]

    for column in required_columns:
        if column not in drivers.columns:
            raise ValueError(f"Missing driver column: {column}")

    if drivers["driver_id"].duplicated().any():
        raise ValueError("Duplicate driver IDs found")

    valid_licences = {"LMV", "HMV"}
    valid_depots = {"DEL", "BOM", "BLR", "HYD"}

    result = []

    for _, row in drivers.iterrows():
        if row["licence_class"] not in valid_licences:
            raise ValueError("Invalid driver licence class")

        if row["depot"] not in valid_depots:
            raise ValueError("Invalid driver depot")

        driver = row.to_dict()

        driver["hazmat_certified"] = parse_boolean(
            row["hazmat_certified"], "hazmat_certified"
        )
        driver["on_duty"] = parse_boolean(
            row["on_duty"], "on_duty"
        )
        driver["hours_driven_today"] = float(
            row["hours_driven_today"]
        )
        driver["rating"] = float(row["rating"])

        if not 0 <= driver["hours_driven_today"] <= 24:
            raise ValueError("Invalid driver hours")

        if not 1 <= driver["rating"] <= 5:
            raise ValueError("Invalid driver rating")

        result.append(driver)

    return result


def load_trucks():
    trucks = load_csv("trucks.csv")

    required_columns = [
        "truck_id", "type", "capacity_kg",
        "capacity_m3", "gvw_kg", "refrigerated",
        "hazmat_approved", "depot", "status"
    ]

    for column in required_columns:
        if column not in trucks.columns:
            raise ValueError(f"Missing truck column: {column}")

    if trucks["truck_id"].duplicated().any():
        raise ValueError("Duplicate truck IDs found")

    valid_depots = {"DEL", "BOM", "BLR", "HYD"}
    valid_statuses = {"available", "maintenance"}

    result = []

    for _, row in trucks.iterrows():
        if row["depot"] not in valid_depots:
            raise ValueError("Invalid truck depot")

        if row["status"] not in valid_statuses:
            raise ValueError("Invalid truck status")

        truck = row.to_dict()

        truck["capacity_kg"] = float(row["capacity_kg"])
        truck["capacity_m3"] = float(row["capacity_m3"])
        truck["gvw_kg"] = float(row["gvw_kg"])

        truck["refrigerated"] = parse_boolean(
            row["refrigerated"], "refrigerated"
        )
        truck["hazmat_approved"] = parse_boolean(
            row["hazmat_approved"], "hazmat_approved"
        )

        if min(
            truck["capacity_kg"],
            truck["capacity_m3"],
            truck["gvw_kg"]
        ) <= 0:
            raise ValueError("Truck capacities must be positive")

        result.append(truck)

    return result
