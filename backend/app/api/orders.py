"""Заявки покупателя: только чтение своих заявок и скачивание счёта."""

import re
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from app.api.auth import current_user
from app.config import get_settings
from app.db import get_session
from app.models import Order, User
from app.orders import (
    DEMO_LOGIN,
    ITEM_TITLES,
    PAYMENT_TITLES,
    PROCESSING,
    InvoiceData,
    ItemData,
    ItemStatus,
    OrderData,
    PayerData,
    PaymentCode,
    ProcessingCode,
    StepState,
    apply_demo_state,
    processed_count,
    processing_steps,
    total_is_final,
    total_kopecks,
)

router = APIRouter(prefix="/orders", tags=["orders"])


class StatusOut(BaseModel):
    code: ProcessingCode
    title: str


class StepOut(StatusOut):
    state: StepState


class ProcessingOut(StatusOut):
    description: str
    customer_action: str | None
    action_required: bool
    steps: list[StepOut]


class PaymentOut(BaseModel):
    code: PaymentCode
    title: str


class ItemOut(BaseModel):
    position: int
    client_name: str
    supplier_name: str | None
    supplier_sku: str | None
    quantity: int
    unit: str
    unit_price_kopecks: int | None
    line_total_kopecks: int | None
    shipping_eta: str | None
    status: ItemStatus
    status_title: str
    question: str | None


class InvoiceOut(BaseModel):
    number: str
    filename: str | None
    available: bool


class OrderSummaryOut(BaseModel):
    number: str
    created_at: datetime
    currency: str
    processing: StatusOut
    payment: PaymentOut
    processed_count: int
    total_count: int
    total_kopecks: int | None
    total_is_final: bool


class OrderOut(BaseModel):
    number: str
    currency: str
    processing: ProcessingOut
    payment: PaymentOut
    payer: PayerData
    items: list[ItemOut]
    processed_count: int
    total_count: int
    total_kopecks: int | None
    total_is_final: bool
    invoice: InvoiceOut | None


async def find_orders_by_owner(session: AsyncSession, owner_id: int) -> list[Order]:
    query = (
        select(Order)
        .where(Order.owner_id == owner_id)
        .options(selectinload(Order.items))
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    return list(await session.scalars(query))


async def find_order_by_number(session: AsyncSession, number: str, owner_id: int) -> Order | None:
    query = (
        select(Order)
        .where(Order.number == number, Order.owner_id == owner_id)
        .options(selectinload(Order.items))
    )
    return await session.scalar(query)


def _order_data(order: Order) -> OrderData:
    return OrderData(
        number=order.number,
        currency=order.currency,
        processing_status=order.processing_status,
        payment_status=order.payment_status,
        payer=PayerData(
            name=order.payer_name,
            inn=order.payer_inn,
            kpp=order.payer_kpp,
            address=order.payer_address,
            email=order.payer_email,
            is_fictional=order.payer_is_fictional,
            note=order.payer_note,
        ),
        invoice=InvoiceData(number=order.invoice_number, filename=order.invoice_filename)
        if order.invoice_number
        else None,
        items=[
            ItemData.model_validate(item, from_attributes=True)
            for item in sorted(order.items, key=lambda i: i.position)
        ],
    )


def _status(code: str) -> StatusOut:
    return StatusOut(code=code, title=PROCESSING[code].title)


def _payment(data: OrderData) -> PaymentOut:
    return PaymentOut(code=data.payment_status, title=PAYMENT_TITLES[data.payment_status])


class Totals(TypedDict):
    processed_count: int
    total_count: int
    total_kopecks: int | None
    total_is_final: bool


def _totals(data: OrderData) -> Totals:
    return {
        "processed_count": processed_count(data),
        "total_count": len(data.items),
        "total_kopecks": total_kopecks(data),
        "total_is_final": total_is_final(data),
    }


def _order_out(data: OrderData) -> OrderOut:
    text = PROCESSING[data.processing_status]
    return OrderOut(
        number=data.number,
        currency=data.currency,
        processing=ProcessingOut(
            code=data.processing_status,
            title=text.title,
            description=text.description,
            customer_action=text.customer_action,
            action_required=text.customer_action is not None,
            steps=[
                StepOut(code=code, title=PROCESSING[code].title, state=state)
                for code, state in processing_steps(data)
            ],
        ),
        payment=_payment(data),
        payer=data.payer,
        items=[
            ItemOut(**item.model_dump(), status_title=ITEM_TITLES[item.status])
            for item in data.items
        ],
        invoice=InvoiceOut(
            number=data.invoice.number,
            filename=data.invoice.filename,
            available=data.invoice.filename is not None,
        )
        if data.invoice
        else None,
        **_totals(data),
    )


@router.get("")
async def list_orders(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[OrderSummaryOut]:
    result = []
    for order in await find_orders_by_owner(session, user.id):
        data = _order_data(order)
        result.append(
            OrderSummaryOut(
                number=data.number,
                created_at=order.created_at,
                currency=data.currency,
                processing=_status(data.processing_status),
                payment=_payment(data),
                **_totals(data),
            )
        )
    return result


def _not_found() -> HTTPException:
    """Один ответ на все случаи: по телу не отличить чужую заявку от отсутствующего счёта."""
    return HTTPException(status.HTTP_404_NOT_FOUND, "Заявка не найдена")


async def _load_order(
    number: str, state: str | None, user: User, session: AsyncSession
) -> OrderData:
    """Своя заявка с учётом демонстрационного состояния; иначе 404 или 422."""
    # Нулевой байт Postgres в строках не принимает.
    order = None if "\x00" in number else await find_order_by_number(session, number, user.id)
    if order is None:
        raise _not_found()
    data = _order_data(order)
    if state is not None and user.login == DEMO_LOGIN:
        try:
            data = apply_demo_state(data, state)
        except ValueError as error:
            raise RequestValidationError(
                [{"type": "value_error", "loc": ("query", "state"), "msg": str(error)}]
            ) from error
    return data


def _invoice_path(filename: str) -> Path | None:
    """Файл счёта внутри INVOICE_DIR. Имя с путём, выход из каталога или нет файла — None."""
    if filename != Path(filename).name or "\x00" in filename:
        return None
    # В каталоге могут лежать и другие файлы: отдаём только PDF.
    if not filename.lower().endswith(".pdf"):
        return None
    directory = Path(get_settings().invoice_dir).resolve()
    # resolve раскрывает и символические ссылки: ссылка наружу не пройдёт проверку.
    path = (directory / filename).resolve()
    return path if path.parent == directory and path.is_file() else None


def _download_name(invoice_number: str) -> str:
    return f"schet-{re.sub(r'[^A-Za-z0-9_-]', '_', invoice_number)[:64]}.pdf"


@router.get("/{number}")
async def get_order(
    number: str,
    state: str | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> OrderOut:
    return _order_out(await _load_order(number, state, user, session))


@router.get(
    "/{number}/invoice",
    response_class=FileResponse,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def get_invoice(
    number: str,
    state: str | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> FileResponse:
    invoice = (await _load_order(number, state, user, session)).invoice
    path = None
    if invoice and invoice.filename:
        # Обращения к диску не должны блокировать цикл событий.
        path = await run_in_threadpool(_invoice_path, invoice.filename)
    if invoice is None or path is None:
        raise _not_found()
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=_download_name(invoice.number),
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
