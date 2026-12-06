from fastapi.testclient import TestClient

from app import DeliveryService, FileStorage, GeoUnavailable, create_app


class GeoStub:
    def __init__(self, zone="LOCAL", error=None):
        self.zone = zone
        self.error = error
        self.calls = 0

    async def classify(self, address):
        self.calls += 1
        if self.error:
            raise self.error
        return self.zone


def request(order_id, price=2000, weight=2.7, pickup_only=False):
    return {
        "order_id": order_id,
        "address": "test address",
        "items": [
            {"price": price, "weight_kg": weight, "pickup_only": pickup_only}
        ],
    }


def system(tmp_path, geo):
    return TestClient(create_app(DeliveryService(geo, FileStorage(tmp_path))))


def test_end_to_end_calculation_and_storage(tmp_path):
    response = system(tmp_path, GeoStub()).post(
        "/api/v1/delivery-offers", json=request("s1")
    )

    assert response.status_code == 200
    assert response.json() == {
        "order_id": "s1", "zone": "LOCAL", "weight_kg": "2.7", "delivery_cost": 300
    }
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_offer_survives_service_restart(tmp_path):
    system(tmp_path, GeoStub("REGIONAL")).post(
        "/api/v1/delivery-offers", json=request("s2", 4000, 6)
    )

    restarted = system(tmp_path, GeoStub())
    response = restarted.get("/api/v1/delivery-offers/s2")

    assert response.status_code == 200
    assert response.json()["zone"] == "REGIONAL"
    assert response.json()["delivery_cost"] == 550


def test_geo_failure_returns_503_and_does_not_save(tmp_path):
    client = system(tmp_path, GeoStub(error=GeoUnavailable("Geo недоступен")))

    response = client.post("/api/v1/delivery-offers", json=request("s3"))

    assert response.status_code == 503
    assert response.json()["code"] == "GEO_UNAVAILABLE"
    assert not list(tmp_path.glob("*.json"))
    assert client.get("/api/v1/delivery-offers/s3").status_code == 404


def test_pickup_only_is_rejected_before_geo_call(tmp_path):
    geo = GeoStub()

    response = system(tmp_path, geo).post(
        "/api/v1/delivery-offers", json=request("s4", pickup_only=True)
    )

    assert response.status_code == 422
    assert response.json()["code"] == "PICKUP_ONLY"
    assert geo.calls == 0
    assert not list(tmp_path.glob("*.json"))
