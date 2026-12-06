from decimal import Decimal, ROUND_CEILING


BASE_TARIFFS = {"LOCAL": 300, "REGIONAL": 500, "REMOTE": 800}
FREE_THRESHOLDS = {"LOCAL": 5000, "REGIONAL": 8000}


class DeliveryError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def calculate_delivery(zone: str, items: list[dict]) -> int:
    if not items:
        raise DeliveryError("EMPTY_ORDER", "В заказе нет товаров")
    if any(item.get("pickup_only", False) for item in items):
        raise DeliveryError(
            "PICKUP_ONLY", "Заказ содержит товар, доступный только для самовывоза"
        )

    weight = sum((Decimal(str(item["weight_kg"])) for item in items), Decimal())
    if weight <= 0:
        raise DeliveryError("INVALID_WEIGHT", "Вес должен быть больше нуля")
    if weight > 30:
        raise DeliveryError("WEIGHT_LIMIT_EXCEEDED", "Максимальный вес — 30 кг")

    price = sum(item["price"] for item in items)
    if zone in FREE_THRESHOLDS and price >= FREE_THRESHOLDS[zone]:
        return 0

    excess = max(Decimal(), weight - 5)
    excess_kg = int(excess.to_integral_value(rounding=ROUND_CEILING))
    return max(0, BASE_TARIFFS[zone] + excess_kg * 50)
