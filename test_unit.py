import pytest

from app import DeliveryError, calculate_delivery


def item(price: int, weight: float, pickup_only: bool = False) -> dict:
    return {"price": price, "weight_kg": weight, "pickup_only": pickup_only}


def test_base_tariff_up_to_five_kg():
    assert calculate_delivery("LOCAL", [item(3000, 5)]) == 300


def test_each_started_excess_kilogram_costs_50():
    assert calculate_delivery("REGIONAL", [item(4000, 7.5)]) == 650


@pytest.mark.parametrize(
    ("zone", "price", "weight"),
    [("LOCAL", 5000, 10), ("REGIONAL", 8000, 6)],
)
def test_free_delivery_thresholds(zone, price, weight):
    assert calculate_delivery(zone, [item(price, weight)]) == 0


def test_remote_delivery_is_never_free():
    assert calculate_delivery("REMOTE", [item(100_000, 6)]) == 850


@pytest.mark.parametrize(
    ("weight", "code"),
    [(0, "INVALID_WEIGHT"), (-1, "INVALID_WEIGHT"), (30.01, "WEIGHT_LIMIT_EXCEEDED")],
)
def test_invalid_weight_is_rejected(weight, code):
    with pytest.raises(DeliveryError, match=code):
        calculate_delivery("LOCAL", [item(1000, weight)])


def test_pickup_only_item_is_rejected():
    with pytest.raises(DeliveryError, match="PICKUP_ONLY"):
        calculate_delivery("LOCAL", [item(1000, 2), item(500, 1, True)])


def test_empty_order_is_rejected():
    with pytest.raises(DeliveryError, match="EMPTY_ORDER"):
        calculate_delivery("LOCAL", [])
