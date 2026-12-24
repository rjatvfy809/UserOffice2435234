"""Заявка покупателя: данные, названия статусов и демонстрационные состояния.

Чистый модуль: без базы и FastAPI.
"""

from dataclasses import dataclass
from typing import Literal, NotRequired, TypedDict, get_args

from pydantic import BaseModel, ConfigDict, Field

DEMO_LOGIN = "demo"

ProcessingCode = Literal[
    "received",
    "matching",
    "needs_clarification",
    "offer_ready",
    "preparing",
    "shipped",
    "cancelled",
]
PaymentCode = Literal["not_invoiced", "unpaid", "paid"]
ItemStatus = Literal["matched", "pending", "needs_clarification"]
StepState = Literal["done", "current", "upcoming"]
DemoState = Literal[
    "received",
    "matching",
    "offer_ready",
    "needs_clarification",
    "preparing",
    "shipped",
    "cancelled",
]
DEMO_STATES: tuple[str, ...] = get_args(DemoState)


@dataclass(frozen=True)
class ProcessingText:
    title: str
    description: str
    customer_action: str | None = None


PROCESSING: dict[str, ProcessingText] = {
    "received": ProcessingText(
        "Заявка получена", "Заявка в учётной системе, к подбору ещё не приступали."
    ),
    "matching": ProcessingText(
        "Подбираем товары", "Часть позиций подобрана, остальные ещё в работе."
    ),
    "needs_clarification": ProcessingText(
        "Нужно ваше уточнение",
        "По одной из позиций есть вопрос.",
        "Ответьте менеджеру на вопрос по позиции.",
    ),
    "offer_ready": ProcessingText(
        "Предложение готово",
        "Счёт выставлен на подобранные позиции.",
        "Проверьте предложение и оплатите счёт.",
    ),
    "preparing": ProcessingText("Готовим к отгрузке", "Оплата получена, идёт комплектация."),
    "shipped": ProcessingText("Отгружено", "Товар передан в доставку.", "Примите товар."),
    "cancelled": ProcessingText("Заявка отменена", "Обработка заявки прекращена."),
}
PAYMENT_TITLES: dict[str, str] = {
    "not_invoiced": "Счёт не выставлен",
    "unpaid": "Ожидает оплаты",
    "paid": "Оплачено",
}
ITEM_TITLES: dict[str, str] = {
    "matched": "Подобрано",
    "pending": "Подбираем вариант",
    "needs_clarification": "Нужно ваше уточнение",
}
MAIN_STEPS = ("received", "matching", "offer_ready", "preparing", "shipped")


class PayerData(BaseModel):
    name: str
    inn: str
    kpp: str
    address: str
    email: str
    is_fictional: bool
    note: str | None = None


class InvoiceData(BaseModel):
    number: str
    filename: str | None = None


class ItemData(BaseModel):
    # strict: деньги и количество — только целые, float не округляется молча.
    model_config = ConfigDict(strict=True)

    position: int
    client_name: str
    supplier_name: str | None = None
    supplier_sku: str | None = None
    quantity: int
    unit: str
    unit_price_kopecks: int | None = None
    line_total_kopecks: int | None = None
    shipping_eta: str | None = None
    status: ItemStatus
    question: str | None = None


class OrderData(BaseModel):
    number: str = Field(min_length=1, max_length=32)
    currency: str
    processing_status: ProcessingCode
    payment_status: PaymentCode
    payer: PayerData
    invoice: InvoiceData | None
    items: list[ItemData]


class RawPayer(TypedDict):
    name: str
    inn: str
    kpp: str
    address: str
    email: str
    isFictional: bool
    note: NotRequired[str | None]


class RawInvoice(TypedDict):
    number: str
    filename: str | None


class RawItem(TypedDict):
    id: int
    clientName: str
    supplierName: str | None
    supplierSku: str | None
    quantity: int
    unit: str
    unitPriceKopecks: int | None
    lineTotalKopecks: int | None
    shippingEta: str | None
    status: ItemStatus


class RawOrder(TypedDict):
    """Формат файла учебной заявки. Сами значения проверяет Pydantic."""

    number: str
    currency: str
    paymentStatus: PaymentCode
    payer: RawPayer
    invoice: RawInvoice | None
    items: list[RawItem]


def parse_order(raw: RawOrder) -> OrderData:
    """Разбирает файл учебной заявки. Неверный формат — ValueError.

    Статуса обработки в файле нет: данные соответствуют `offer_ready`.
    """
    try:
        payer = raw["payer"]
        invoice = raw["invoice"]
        return OrderData(
            number=raw["number"],
            currency=raw["currency"],
            processing_status="offer_ready",
            payment_status=raw["paymentStatus"],
            payer=PayerData(
                name=payer["name"],
                inn=payer["inn"],
                kpp=payer["kpp"],
                address=payer["address"],
                email=payer["email"],
                is_fictional=payer["isFictional"],
                note=payer.get("note"),
            ),
            invoice=InvoiceData(number=invoice["number"], filename=invoice["filename"])
            if invoice
            else None,
            items=[
                ItemData(
                    position=item["id"],
                    client_name=item["clientName"],
                    supplier_name=item["supplierName"],
                    supplier_sku=item["supplierSku"],
                    quantity=item["quantity"],
                    unit=item["unit"],
                    unit_price_kopecks=item["unitPriceKopecks"],
                    line_total_kopecks=item["lineTotalKopecks"],
                    shipping_eta=item["shippingEta"],
                    status=item["status"],
                )
                for item in raw["items"]
            ],
        )
    except (KeyError, TypeError) as error:
        raise ValueError(f"Неверный формат файла заявки: {error!r}") from error


def apply_demo_state(order: OrderData, key: str) -> OrderData:
    """Копия заявки в демонстрационном состоянии. Неизвестный ключ — ValueError."""
    if key not in DEMO_STATES:
        raise ValueError(f"Допустимые значения: {', '.join(DEMO_STATES)}")
    result = order.model_copy(deep=True)
    result.processing_status = key
    # Отмена показана до выставления счёта: возврат оплаты в прототипе не описан.
    if key in ("received", "matching", "cancelled"):
        result.invoice = None
        result.payment_status = "not_invoiced"
    elif key in ("preparing", "shipped"):
        result.payment_status = "paid"
    else:
        result.payment_status = "unpaid"
    if key == "received":
        for item in result.items:
            item.supplier_name = item.supplier_sku = item.shipping_eta = None
            item.unit_price_kopecks = item.line_total_kopecks = None
            item.status = "pending"
    elif key == "needs_clarification" and result.items:
        item = next((i for i in result.items if i.status == "pending"), result.items[-1])
        item.status = "needs_clarification"
        item.question = (
            f"По позиции «{item.client_name}» точного варианта пока нет. "
            "Подойдёт ли замена или искать точное соответствие?"
        )
    return result


def processing_steps(order: OrderData) -> list[tuple[str, StepState]]:
    """Шаги шкалы обработки: ровно один из них текущий."""
    current = order.processing_status
    if current == "cancelled":
        return [("received", "done"), ("cancelled", "current")]
    codes = list(MAIN_STEPS)
    if current == "needs_clarification":
        # Уточнение занимает место шага, из которого в него ушли.
        anchor = "offer_ready" if order.invoice else "matching"
        codes[codes.index(anchor)] = current
    index = codes.index(current)
    return [
        (code, "done" if i < index else "current" if i == index else "upcoming")
        for i, code in enumerate(codes)
    ]


def processed_count(order: OrderData) -> int:
    return sum(item.status == "matched" for item in order.items)


def total_kopecks(order: OrderData) -> int | None:
    """Сумма оценённых позиций. None, если не оценена ни одна: это не «бесплатно»."""
    priced = [i.line_total_kopecks for i in order.items if i.line_total_kopecks is not None]
    return sum(priced) if priced else None


def total_is_final(order: OrderData) -> bool:
    return bool(order.items) and all(i.line_total_kopecks is not None for i in order.items)
