"""Модели SQLAlchemy.

Каждая модель наследует app.db.Base. После изменения моделей создать миграцию:
    uv run alembic revision --autogenerate -m "описание"
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class User(Base):
    """Пользователь сайта. Регистрации нет: создают `app.cli` и миграция 0003 (INITIAL_USERS)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String())
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Order(Base):
    """Заявка покупателя. Деньги во всех таблицах — целые копейки."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    currency: Mapped[str] = mapped_column(String(3))
    payment_status: Mapped[str] = mapped_column(String(16))
    processing_status: Mapped[str] = mapped_column(String(32))
    payer_name: Mapped[str] = mapped_column(String())
    payer_inn: Mapped[str] = mapped_column(String(12))
    payer_kpp: Mapped[str] = mapped_column(String(9))
    payer_address: Mapped[str] = mapped_column(String())
    payer_email: Mapped[str] = mapped_column(String())
    payer_is_fictional: Mapped[bool]
    payer_note: Mapped[str | None] = mapped_column(String())
    invoice_number: Mapped[str | None] = mapped_column(String())
    invoice_filename: Mapped[str | None] = mapped_column(String())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    items: Mapped[list[OrderItem]] = relationship(
        order_by="OrderItem.position", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    """Строка заявки: что просил клиент и что предлагает поставщик."""

    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "position", name="uq_order_items_order_id_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    position: Mapped[int]
    client_name: Mapped[str] = mapped_column(String())
    supplier_name: Mapped[str | None] = mapped_column(String())
    supplier_sku: Mapped[str | None] = mapped_column(String())
    quantity: Mapped[int]
    unit: Mapped[str] = mapped_column(String(16))
    unit_price_kopecks: Mapped[int | None] = mapped_column(BigInteger)
    line_total_kopecks: Mapped[int | None] = mapped_column(BigInteger)
    shipping_eta: Mapped[str | None] = mapped_column(String())
    status: Mapped[str] = mapped_column(String(32))


__all__ = ["Base", "Order", "OrderItem", "User"]
