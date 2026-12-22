from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DIETS = "('jain', 'veg', 'eggetarian', 'nonveg')"


class Base(DeclarativeBase):
    # Predictable constraint names let later migrations refer to them.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        str: Text,
        datetime: DateTime(timezone=True),
        list[str]: ARRAY(Text),
    }


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("kind IN ('registered', 'eval')", name="kind"),
        CheckConstraint(f"diet IN {DIETS}", name="diet"),
        CheckConstraint("default_budget > 0", name="budget_positive"),
        CheckConstraint(
            "kind = 'eval' OR (email IS NOT NULL AND password_hash IS NOT NULL)",
            name="registered_has_login",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str]
    email: Mapped[str | None] = mapped_column(unique=True)
    password_hash: Mapped[str | None]
    name: Mapped[str | None]
    city: Mapped[str]
    address_text: Mapped[str]  # display label only; lat/lng are the city centroid
    lat: Mapped[float]
    lng: Mapped[float]
    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(server_default=text("'{}'"))
    default_budget: Mapped[int] = mapped_column(server_default=text("500"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    __table_args__ = (CheckConstraint("kind IN ('session', 'mcp', 'eval')", name="kind"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # never the raw token
    kind: Mapped[str]
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band"),
        Index(None, "city", "is_open", "cuisine"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str]
    cuisine: Mapped[str]
    description: Mapped[str]  # untrusted: may hold prompt injections, never sent to MCP or the LLM
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float] = mapped_column(Numeric(2, 1, asdecimal=False))
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="veg_type"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_level"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("prep_minutes > 0", name="prep_positive"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]  # not unique: the dataset repeats names inside a restaurant
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]]  # as given in the dataset; "fish" is derived in code
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float] = mapped_column(Numeric(2, 1, asdecimal=False))


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (CheckConstraint(f"extra_diet IN {DIETS}", name="extra_diet"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    # Restrictions added in chat. They can only tighten the user's profile.
    extra_diet: Mapped[str | None]
    extra_allergens: Mapped[list[str]] = mapped_column(server_default=text("'{}'"))
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity"),)

    cart_id: Mapped[UUID] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]


class Confirmation(Base):
    __tablename__ = "confirmations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'awaiting_reconfirmation', 'used')", name="status"
        ),
        CheckConstraint(
            "status <> 'awaiting_reconfirmation' OR reconfirmation_id IS NOT NULL",
            name="awaiting_has_reconfirmation",
        ),
        CheckConstraint("total > 0", name="total_positive"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_hash: Mapped[str] = mapped_column(String(64))
    total: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="active")
    # Same row, so it shares the user, cart and expiry of the first confirmation.
    reconfirmation_id: Mapped[str | None] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    used_at: Mapped[datetime | None]


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total > 0", name="total_positive"),
        Index(None, "user_id", "placed_at"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # Unique: one confirmation can never create two orders.
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)
    total: Mapped[int]
    delivery_address: Mapped[str]
    eta_minutes: Mapped[int]
    # Status is calculated from these two times, so it is not stored.
    placed_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 50", name="quantity"),)

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    # Copied at purchase time, so later menu changes do not alter old orders.
    dish_name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    turn_no: Mapped[int] = mapped_column(server_default=text("0"))
    clarification_used: Mapped[bool] = mapped_column(server_default=text("false"))
    max_total: Mapped[int | None]  # a limit the user stated, such as "under 300"
    pending_confirmation_id: Mapped[str | None] = mapped_column(ForeignKey("confirmations.id"))
    # The turns that showed each preview; a "yes" only counts in a later turn.
    pending_since_turn: Mapped[int | None]
    reconfirmation_since_turn: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (CheckConstraint("role IN ('user', 'assistant', 'tool')", name="role"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True
    )
    turn_no: Mapped[int]
    role: Mapped[str]
    content: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
