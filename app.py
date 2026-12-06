import base64
import os
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel


BASE_TARIFFS = {"LOCAL": 300, "REGIONAL": 500, "REMOTE": 800}
FREE_THRESHOLDS = {"LOCAL": 5000, "REGIONAL": 8000}


class DeliveryError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def calculate_delivery(zone: str, items: list[dict]) -> int:
    weight, price = validate_order(items)

    if zone in FREE_THRESHOLDS and price >= FREE_THRESHOLDS[zone]:
        return 0

    excess = max(Decimal(), weight - 5)
    excess_kg = int(excess.to_integral_value(rounding=ROUND_CEILING))
    return max(0, BASE_TARIFFS[zone] + excess_kg * 50)


def validate_order(items: list[dict]) -> tuple[Decimal, int]:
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
    return weight, price


class GeoUnavailable(Exception):
    pass


class OfferNotFound(Exception):
    pass


class Item(BaseModel):
    price: int
    weight_kg: Decimal
    pickup_only: bool = False


class DeliveryRequest(BaseModel):
    order_id: str
    address: str
    items: list[Item]


class DeliveryOffer(BaseModel):
    order_id: str
    zone: Literal["LOCAL", "REGIONAL", "REMOTE"]
    weight_kg: Decimal
    delivery_cost: int


class GeoClient:
    def __init__(
        self, base_url: str, transport: httpx.AsyncBaseTransport | None = None
    ):
        self.base_url = base_url
        self.transport = transport

    async def classify(self, address: str) -> str:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, transport=self.transport
            ) as client:
                response = await client.post(
                    "/v1/zones:classify",
                    json={"address": address},
                    headers={"Accept": "application/json"},
                )
        except httpx.HTTPError as error:
            raise GeoUnavailable("Geo Service недоступен") from error

        if response.status_code == 404:
            raise DeliveryError(
                "ADDRESS_NOT_SERVICEABLE", "Адрес находится вне зоны обслуживания"
            )
        if response.status_code >= 400:
            raise GeoUnavailable(f"Geo Service вернул HTTP {response.status_code}")
        try:
            zone = response.json().get("zone")
        except (ValueError, AttributeError) as error:
            raise GeoUnavailable("Некорректный ответ Geo Service") from error
        if zone not in BASE_TARIFFS:
            raise GeoUnavailable("Geo Service вернул неизвестную зону")
        return zone


class FileStorage:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def save(self, offer: DeliveryOffer) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self._path(offer.order_id)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(offer.model_dump_json(), encoding="utf-8")
        temporary.replace(target)

    def find(self, order_id: str) -> DeliveryOffer | None:
        path = self._path(order_id)
        if not path.exists():
            return None
        return DeliveryOffer.model_validate_json(path.read_text(encoding="utf-8"))

    def _path(self, order_id: str) -> Path:
        name = base64.urlsafe_b64encode(order_id.encode()).decode().rstrip("=")
        return self.directory / f"{name}.json"


class DeliveryService:
    def __init__(self, geo, storage: FileStorage):
        self.geo = geo
        self.storage = storage

    async def calculate(self, request: DeliveryRequest) -> DeliveryOffer:
        items = [item.model_dump() for item in request.items]
        weight, _ = validate_order(items)
        zone = await self.geo.classify(request.address)
        offer = DeliveryOffer(
            order_id=request.order_id,
            zone=zone,
            weight_kg=weight,
            delivery_cost=calculate_delivery(zone, items),
        )
        self.storage.save(offer)
        return offer

    def find(self, order_id: str) -> DeliveryOffer:
        offer = self.storage.find(order_id)
        if offer is None:
            raise OfferNotFound(order_id)
        return offer


def create_app(service=None) -> FastAPI:
    if service is None:
        service = DeliveryService(
            GeoClient(os.getenv("GEO_SERVICE_BASE_URL", "http://localhost:9090")),
            FileStorage(os.getenv("DELIVERY_STORAGE_DIRECTORY", "data/offers")),
        )

    application = FastAPI(title="Delivery Service")

    @application.exception_handler(DeliveryError)
    async def delivery_error(_, error: DeliveryError):
        return JSONResponse(
            status_code=422, content={"code": error.code, "message": error.message}
        )

    @application.exception_handler(GeoUnavailable)
    async def geo_error(_, error: GeoUnavailable):
        return JSONResponse(
            status_code=503,
            content={"code": "GEO_UNAVAILABLE", "message": str(error)},
        )

    @application.exception_handler(OfferNotFound)
    async def not_found(_, error: OfferNotFound):
        return JSONResponse(
            status_code=404,
            content={"code": "OFFER_NOT_FOUND", "message": str(error)},
        )

    @application.post("/api/v1/delivery-offers", response_model=DeliveryOffer)
    async def calculate(request: DeliveryRequest):
        return await service.calculate(request)

    @application.get("/api/v1/delivery-offers/{order_id}", response_model=DeliveryOffer)
    async def find(order_id: str):
        return service.find(order_id)

    return application


app = create_app()
