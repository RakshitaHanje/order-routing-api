# Order Routing API

A Python-based REST API that automatically assigns delivery orders to suitable drivers and trucks based on vehicle capacity, driver availability, depot location, safety requirements, and estimated delivery time.

The application is built using **FastAPI** and **SQLite**.

## Features

- Automatic driver and truck assignment.
- Validation of vehicle capacity and driver eligibility.
- Support for temperature-controlled and hazardous-material orders.
- Haversine distance calculation for route estimation.
- Driver daily working-hour limit enforcement.
- Single-order and batch-order routing.
- Assignment cancellation and completion.
- Persistent assignment storage using SQLite.
- Idempotent order retries.
- Database-level protection against duplicate open resource assignments.
- Input validation using Pydantic.
- Automated tests using Pytest.

## Technology Stack

- Python
- FastAPI
- SQLite
- Pandas
- Pydantic
- Pytest
- Uvicorn

## Project Structure

```text
order-routing-api/
│
├── app/
│   ├── __init__.py
│   ├── data_loader.py
│   ├── models.py
│   ├── routing.py
│   ├── database.py
│   └── main.py
│
├── data/
│   ├── drivers.csv
│   ├── trucks.csv
│   ├── orders.csv
│   └── assignments.db
│
├── docs/
│   └── DATA_DICTIONARY.md
│
├── tests/
│   ├── conftest.py
│   └── test_routing.py
│
├── requirements.txt
├── ASSIGNMENT.md
└── README.md
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone <your-private-repository-url>
cd order-routing-api
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Start the API

```bash
python -m uvicorn app.main:app --reload
```

The API will run at:

`http://127.0.0.1:8000`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

## Routing Rules

A driver and truck combination is considered valid only when all applicable conditions are satisfied.

1. The truck must have an available status.
2. The driver must be on duty.
3. Neither resource can already have an open assignment.
4. Truck weight and volume capacities must meet the order requirements.
5. Temperature-controlled orders require refrigerated trucks.
6. Hazardous-material orders require both a hazmat-approved truck and a hazmat-certified driver.
7. Trucks with GVW above 7,500 kg require an HMV-licensed driver.
8. Driver and truck must belong to the same depot.
9. Pickup must be within 100 km of the depot.
10. Estimated driving and handling time must not exceed the driver's 9-hour daily limit.

### Distance and Time Calculation

The Haversine formula calculates straight-line geographical distances.

Estimated trip time is calculated as:

```text
Total Distance = Depot-to-Pickup Distance
                 + Pickup-to-Drop Distance

Driving Hours = Total Distance / 40

Estimated Hours = Driving Hours + 0.5 Handling Hours
```

The Earth radius used is 6,371 km.

Depot coordinates are defined for DEL, BOM, BLR, and HYD.

## Driver and Truck Selection Strategy

When multiple valid combinations are available, the API uses a scoring strategy.

The selection priority is:

1. **Driver rating:** Prefer drivers with higher ratings.
2. **Truck utilization:** Prefer trucks that use their weight and volume capacities efficiently.
3. **Resource specialization:** Avoid assigning hazmat-certified drivers to ordinary orders when other equivalent candidates are available.
4. **Tie-breaking:** Use driver ID and truck ID for deterministic selection.

Truck utilization is calculated as:

```text
Weight Utilization = Order Weight / Truck Capacity

Volume Utilization = Order Volume / Truck Volume Capacity

Overall Utilization =
    (Weight Utilization + Volume Utilization) / 2
```

The highest-rated valid driver is prioritized, followed by the best-fitting truck.

### Batch Processing Strategy

Batch orders are sorted before routing:

1. Express orders first.
2. Hazmat and temperature-controlled orders next.
3. Higher-weight orders before lower-weight orders.
4. Order ID as a deterministic tie-breaker.

This helps assign specialized resources to more constrained orders before processing ordinary orders.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check API health |
| GET | `/drivers` | List drivers |
| GET | `/trucks` | List trucks |
| POST | `/orders/route` | Route a single order |
| POST | `/orders/route-batch` | Route multiple orders |
| GET | `/assignments` | List all assignments |
| GET | `/assignments/{order_id}` | Get an assignment |
| DELETE | `/assignments/{order_id}` | Cancel an assignment |
| POST | `/assignments/{order_id}/complete` | Complete an assignment |

### Available Resource Filters

```http
GET /drivers?available_only=true
GET /trucks?available_only=true
```

These filters return drivers who are on duty and not assigned, and trucks that are available and not assigned.

## Example API Request

### Route a Single Order

`POST /orders/route`

```json
{
  "order_id": "ORD1001",
  "customer": "Test Customer",
  "pickup_lat": 12.9716,
  "pickup_lon": 77.5946,
  "drop_lat": 12.9352,
  "drop_lon": 77.6245,
  "weight_kg": 300,
  "volume_m3": 2,
  "temp_controlled": false,
  "hazmat": false,
  "priority": "standard"
}
```

A successful response contains:

- Routing status
- Selected driver details
- Selected truck details
- Depot-to-pickup distance
- Pickup-to-drop distance
- Estimated trip hours
- Selection reason

If no valid combination exists, the API returns `routed: false` with the reasons why routing failed.

### Route Multiple Orders

`POST /orders/route-batch`

```json
{
  "orders": [
    {
      "order_id": "ORD1002",
      "customer": "Customer A",
      "pickup_lat": 12.9716,
      "pickup_lon": 77.5946,
      "drop_lat": 12.9352,
      "drop_lon": 77.6245,
      "weight_kg": 300,
      "volume_m3": 2,
      "temp_controlled": false,
      "hazmat": false,
      "priority": "standard"
    }
  ]
}
```

The response includes the total number of orders, successful assignments, unsuccessful assignments, and individual routing results.

## Assignment Management

### Cancel an Assignment

```http
DELETE /assignments/ORD1001
```

Cancellation changes the assignment status to `cancelled` and releases its driver and truck for future assignments.

### Complete an Assignment

```http
POST /assignments/ORD1001/complete
```

Completion changes the status to `completed` and adds the estimated trip hours to the driver's recorded daily hours.

## Database and Concurrency

SQLite is used to persist assignments and driver working hours.

The database stores:

- Order information
- Assigned driver and truck IDs
- Routing result
- Assignment status
- Driver daily hours

Concurrency protection includes:

- SQLite `BEGIN IMMEDIATE` transactions.
- Rechecking open resource assignments before inserting.
- A 30-second database lock timeout.
- Unique partial indexes on driver and truck IDs for open assignments.

These safeguards prevent the same driver or truck from being reserved by multiple open assignments.

### Idempotency

When the same order ID and identical order data are submitted again, the existing open assignment is returned instead of creating another reservation.

If an existing order ID is submitted with different data, the API returns HTTP 409 Conflict.

Completed or cancelled assignments cannot be reopened using the same order ID.

## Input Validation

Pydantic validates incoming order data.

Examples of invalid inputs include:

- Missing required fields.
- Zero or negative weight and volume.
- Invalid latitude or longitude.
- Unsupported priority values.
- Invalid data types.

Invalid requests are rejected with HTTP 422 responses.

## Running Tests

Run the automated test suite:

```bash
python -m pytest -v
```

The tests cover distance calculations, estimated trip hours, routing restrictions, resource availability, API endpoints, idempotency, and cancellation.

## Assumptions and Design Decisions

- All geographical distances are straight-line distances rather than actual road distances.
- Average vehicle speed is assumed to be 40 km/h.
- Handling time is fixed at 0.5 hours per order.
- Driver daily working hours cannot exceed 9 hours.
- Driver and truck assignments remain reserved while their assignment status is `open`.
- Driver hours are updated when an assignment is completed.
- SQLite provides persistent storage across application restarts.
- Batch routing is processed sequentially after sorting by priority and constraints.
- The sample orders CSV is reference data; orders are submitted through the API.

## Future Improvements

- Integrate real road-distance and traffic APIs.
- Add authentication and role-based access control.
- Introduce logging and monitoring.
- Support automatic daily driver-hour resets.
- Improve concurrent routing with retry and alternative-resource selection.
- Add more comprehensive automated tests for batch processing and concurrent requests.
- Consider PostgreSQL for larger-scale deployments.

## Running the Application

```bash
python -m uvicorn app.main:app --reload
```

## Running the Tests

```bash
python -m pytest -v
```
