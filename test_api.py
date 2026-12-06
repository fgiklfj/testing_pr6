from decimal import Decimal

from fastapi.testclient import TestClient

from app import DeliveryError, DeliveryOffer, create_app


class StubService:
    result = None
    error = None

    async def calculate(self, request):
        if self.error:
            raise self.error
        return self.result

    def find(self, order_id):
        return self.result


def request(order_id="1", price=2000, weight=4, pickup_only=False):
    return {
        "order_id": order_id,
        "address": "Санкт-Петербург, Невский проспект, 1",
        "items": [
            {"price": price, "weight_kg": weight, "pickup_only": pickup_only}
        ],
    }


def test_successful_calculation_response():
    service = StubService()
    service.result = DeliveryOffer(
        order_id="1", zone="LOCAL", weight_kg=Decimal("4"), delivery_cost=300
    )

    response = TestClient(create_app(service)).post("/api/v1/delivery-offers", json=request())

    assert response.status_code == 200
    assert response.json() == {
        "order_id": "1", "zone": "LOCAL", "weight_kg": "4", "delivery_cost": 300
    }


def test_free_regional_delivery_response():
    service = StubService()
    service.result = DeliveryOffer(
        order_id="2", zone="REGIONAL", weight_kg=Decimal("6"), delivery_cost=0
    )

    response = TestClient(create_app(service)).post(
        "/api/v1/delivery-offers", json=request("2", 8000, 6)
    )

    assert response.status_code == 200
    assert response.json()["delivery_cost"] == 0


def test_pickup_only_rejection_has_reason_and_no_cost():
    service = StubService()
    service.error = DeliveryError("PICKUP_ONLY", "Только самовывоз")

    response = TestClient(create_app(service)).post(
        "/api/v1/delivery-offers", json=request("3", pickup_only=True)
    )

    assert response.status_code == 422
    assert response.json() == {"code": "PICKUP_ONLY", "message": "Только самовывоз"}
    assert "delivery_cost" not in response.json()


def test_empty_order_rejection():
    service = StubService()
    service.error = DeliveryError("EMPTY_ORDER", "В заказе нет товаров")
    payload = request("4")
    payload["items"] = []

    response = TestClient(create_app(service)).post("/api/v1/delivery-offers", json=payload)

    assert response.status_code == 422
    assert response.json()["code"] == "EMPTY_ORDER"
