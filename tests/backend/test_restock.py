"""
Tests for restocking API endpoints (recommendations and submitted restock orders).
"""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_restock_orders():
    """Restock orders are stored in a module-level list; reset it so tests stay independent."""
    main.restock_orders.clear()
    yield
    main.restock_orders.clear()


class TestRestockRecommendations:
    """Test suite for GET /api/restock/recommendations."""

    def test_zero_budget_recommends_nothing(self, client):
        """Test that a zero budget yields no items and flags shortfalls as unaffordable."""
        response = client.get("/api/restock/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert data["items"] == []
        assert data["total_cost"] == 0
        assert data["remaining_budget"] == 0
        assert len(data["unaffordable"]) > 0

    def test_recommendation_structure(self, client):
        """Test that recommended items have the expected fields and types."""
        response = client.get("/api/restock/recommendations?budget=500000")
        data = response.json()
        assert len(data["items"]) > 0

        for item in data["items"]:
            for field in ["sku", "item_name", "trend", "forecasted_demand", "quantity_on_hand",
                          "shortfall", "quantity", "unit_cost", "line_total", "lead_time_days", "supplier"]:
                assert field in item
            assert isinstance(item["quantity"], int)
            assert isinstance(item["unit_cost"], (int, float))

    def test_total_never_exceeds_budget(self, client):
        """Test that the recommended total stays within the budget for several budgets."""
        for budget in [1000, 25000, 100000, 250000, 500000]:
            data = client.get(f"/api/restock/recommendations?budget={budget}").json()
            assert data["total_cost"] <= budget
            assert abs(data["remaining_budget"] - (budget - data["total_cost"])) < 0.01

    def test_line_totals_add_up(self, client):
        """Test that line totals equal quantity * unit cost and sum to the total."""
        data = client.get("/api/restock/recommendations?budget=100000").json()

        for item in data["items"]:
            assert abs(item["line_total"] - item["quantity"] * item["unit_cost"]) < 0.01
        assert abs(sum(i["line_total"] for i in data["items"]) - data["total_cost"]) < 0.01

    def test_quantity_never_exceeds_shortfall(self, client):
        """Test that no item is recommended beyond what the forecast needs."""
        data = client.get("/api/restock/recommendations?budget=500000").json()

        for item in data["items"]:
            assert 0 < item["quantity"] <= item["shortfall"]
            assert item["shortfall"] == item["forecasted_demand"] - item["quantity_on_hand"]

    def test_items_without_shortfall_excluded(self, client):
        """Test that SKUs whose stock already covers forecast demand are not recommended."""
        data = client.get("/api/restock/recommendations?budget=500000").json()
        skus = [i["sku"] for i in data["items"]]

        # PSU-501 and MTR-304 have more stock on hand than forecasted demand
        assert "PSU-501" not in skus
        assert "MTR-304" not in skus

    def test_larger_budget_never_costs_less(self, client):
        """Test that raising the budget does not reduce what gets recommended."""
        small = client.get("/api/restock/recommendations?budget=20000").json()
        large = client.get("/api/restock/recommendations?budget=200000").json()
        assert large["total_cost"] >= small["total_cost"]

    def test_increasing_trend_ranked_first(self, client):
        """Test that increasing-demand items are filled before other items."""
        data = client.get("/api/restock/recommendations?budget=500000").json()
        trends = [i["trend"] == "increasing" for i in data["items"]]

        # Once a non-increasing item appears, no increasing item may follow
        assert trends == sorted(trends, reverse=True)

    def test_negative_budget_rejected(self, client):
        """Test that a negative budget returns 400."""
        response = client.get("/api/restock/recommendations?budget=-5")
        assert response.status_code == 400
        assert "detail" in response.json()


class TestRestockOrders:
    """Test suite for POST/GET /api/restock-orders."""

    def test_no_orders_initially(self, client):
        """Test that the order list starts empty."""
        response = client.get("/api/restock-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_order(self, client):
        """Test submitting a restock order returns a priced order with lead time."""
        response = client.post("/api/restock-orders", json={
            "items": [{"sku": "WDG-001", "quantity": 10}, {"sku": "MTR-304", "quantity": 2}]
        })
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"].startswith("RST-")
        assert order["status"] == "Submitted"
        assert len(order["items"]) == 2
        # 10 * 185 + 2 * 1450
        assert abs(order["total_cost"] - 4750.00) < 0.01

    def test_order_lead_time_is_slowest_item(self, client):
        """Test that order lead time is the longest lead time among its items."""
        order = client.post("/api/restock-orders", json={
            "items": [{"sku": "FLT-405", "quantity": 1}, {"sku": "MTR-304", "quantity": 1}]
        }).json()

        assert order["lead_time_days"] == max(i["lead_time_days"] for i in order["items"])
        assert order["lead_time_days"] == 21

    def test_expected_delivery_matches_lead_time(self, client):
        """Test that expected delivery is submitted date plus lead time."""
        from datetime import datetime
        order = client.post("/api/restock-orders", json={"items": [{"sku": "GSK-203", "quantity": 5}]}).json()

        submitted = datetime.fromisoformat(order["submitted_date"])
        expected = datetime.fromisoformat(order["expected_delivery"])
        assert (expected - submitted).days == order["lead_time_days"]

    def test_submitted_order_appears_in_list_newest_first(self, client):
        """Test that submitted orders are listed with the newest first."""
        client.post("/api/restock-orders", json={"items": [{"sku": "WDG-001", "quantity": 1}]})
        second = client.post("/api/restock-orders", json={"items": [{"sku": "BRG-102", "quantity": 1}]}).json()

        orders = client.get("/api/restock-orders").json()
        assert len(orders) == 2
        assert orders[0]["id"] == second["id"]

    def test_client_cannot_set_price(self, client):
        """Test that prices come from the catalog even if the client sends its own."""
        order = client.post("/api/restock-orders", json={
            "items": [{"sku": "WDG-001", "quantity": 1, "unit_cost": 0.01}]
        }).json()
        assert order["items"][0]["unit_cost"] == 185.00

    def test_empty_order_rejected(self, client):
        """Test that an order with no items returns 400."""
        response = client.post("/api/restock-orders", json={"items": []})
        assert response.status_code == 400
        assert "detail" in response.json()

    def test_unknown_sku_rejected(self, client):
        """Test that an unknown SKU returns 400."""
        response = client.post("/api/restock-orders", json={"items": [{"sku": "NOPE-999", "quantity": 1}]})
        assert response.status_code == 400
        assert "NOPE-999" in response.json()["detail"]

    def test_non_positive_quantity_rejected(self, client):
        """Test that zero or negative quantities return 400."""
        for qty in [0, -3]:
            response = client.post("/api/restock-orders", json={"items": [{"sku": "WDG-001", "quantity": qty}]})
            assert response.status_code == 400

    def test_malformed_body_rejected(self, client):
        """Test that a body missing required fields returns 422."""
        response = client.post("/api/restock-orders", json={"items": [{"sku": "WDG-001"}]})
        assert response.status_code == 422
