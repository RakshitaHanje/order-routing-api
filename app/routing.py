
import math


DEPOT_COORDINATES = {
    "DEL": (28.6139, 77.2090),
    "BOM": (19.0760, 72.8777),
    "BLR": (12.9716, 77.5946),
    "HYD": (17.3850, 78.4867),
}

EARTH_RADIUS_KM = 6371


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate the straight-line distance between
    two geographical coordinates in kilometres.
    """

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return EARTH_RADIUS_KM * c


def estimate_trip_hours(depot_distance, trip_distance):
    """
    Calculate estimated driving and handling time.
    """

    total_distance = depot_distance + trip_distance

    driving_hours = total_distance / 40

    handling_hours = 0.5

    return driving_hours + handling_hours

def check_driver_truck(driver, truck, order, assigned_drivers, assigned_trucks):
    reasons = []

    # Rule 1: Driver and truck availability
    if truck["status"] != "available":
        reasons.append("Truck is not available")

    if not driver["on_duty"]:
        reasons.append("Driver is not on duty")

    if truck["truck_id"] in assigned_trucks:
        reasons.append("Truck is already assigned")

    if driver["driver_id"] in assigned_drivers:
        reasons.append("Driver is already assigned")

    # Rule 2: Weight and volume capacity
    if truck["capacity_kg"] < order.weight_kg:
        reasons.append("Truck weight capacity is insufficient")

    if truck["capacity_m3"] < order.volume_m3:
        reasons.append("Truck volume capacity is insufficient")

    # Rule 3: Temperature-controlled order
    if order.temp_controlled and not truck["refrigerated"]:
        reasons.append("Refrigerated truck required")

    # Rule 4: Hazardous material
    if order.hazmat:
        if not truck["hazmat_approved"]:
            reasons.append("Hazmat-approved truck required")

        if not driver["hazmat_certified"]:
            reasons.append("Hazmat-certified driver required")

    # Rule 5: Heavy vehicle licence
    if truck["gvw_kg"] > 7500 and driver["licence_class"] != "HMV":
        reasons.append("HMV licence required")

    # Rule 6: Same depot
    if driver["depot"] != truck["depot"]:
        reasons.append("Driver and truck depots do not match")

    # Rule 7: Distance and daily driving hours
    depot_lat, depot_lon = DEPOT_COORDINATES[truck["depot"]]

    depot_distance = haversine_distance(
        depot_lat, depot_lon,
        order.pickup_lat, order.pickup_lon
    )

    trip_distance = haversine_distance(
        order.pickup_lat, order.pickup_lon,
        order.drop_lat, order.drop_lon
    )

    estimated_hours = estimate_trip_hours(
        depot_distance, trip_distance
    )

    if driver["hours_driven_today"] + estimated_hours > 9:
        reasons.append("Driver daily 9-hour limit exceeded")

    # Rule 8: Pickup within 100 km of depot
    if depot_distance > 100:
        reasons.append("Pickup is more than 100 km from depot")

    return reasons, depot_distance, trip_distance, estimated_hours

def select_best_pair(order, drivers, trucks, assigned_drivers, assigned_trucks):

    valid_pairs = []
    all_reasons = []

    for driver in drivers:
        for truck in trucks:

            reasons, depot_distance, trip_distance, estimated_hours = (
                check_driver_truck(
                    driver,
                    truck,
                    order,
                    assigned_drivers,
                    assigned_trucks
                )
            )

            if reasons:
                all_reasons.extend(reasons)
                continue

            # Calculate truck utilization
            weight_utilization = order.weight_kg / truck["capacity_kg"]
            volume_utilization = order.volume_m3 / truck["capacity_m3"]

            utilization = (weight_utilization + volume_utilization) / 2

            # Express orders prioritize higher-rated drivers
            rating_score = driver["rating"]

            if order.priority == "express":
                rating_score *= 2

            # Avoid unnecessarily using hazmat-certified drivers
            hazmat_penalty = (
                1 if driver["hazmat_certified"] and not order.hazmat else 0
            )

            score = (
            rating_score,
            utilization,
            hazmat_penalty
            )

            valid_pairs.append({
                "driver": driver,
                "truck": truck,
                "score": score,
                "depot_distance_km": round(depot_distance, 2),
                "trip_distance_km": round(trip_distance, 2),
                "estimated_hours": round(estimated_hours, 2)
            })

    if not valid_pairs:
        return {
            "routed": False,
            "message": "No valid driver and truck combination found",
            "reasons": sorted(set(all_reasons))
        }

    # Higher score first; for equal scores, choose the smaller IDs
    valid_pairs.sort(
    key=lambda pair: (
        -pair["score"][0],
        -pair["score"][1],
        pair["score"][2],
        pair["driver"]["driver_id"],
        pair["truck"]["truck_id"]
    )
)

    best = valid_pairs[0]

    return {
        "routed": True,
        "driver": best["driver"],
        "truck": best["truck"],
        "depot_distance_km": best["depot_distance_km"],
        "trip_distance_km": best["trip_distance_km"],
        "estimated_hours": best["estimated_hours"],
        "reason": "Selected based on driver rating, truck utilization and resource specialization"
    }
