"""SQLAlchemy ORM models for Twiggy Genie."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class User(Base):
    """Registered or evaluation user account."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), default="", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_eval = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    profile = relationship(
        "UserProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    cart = relationship(
        "Cart",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    orders = relationship(
        "Order",
        back_populates="user",
        cascade="all, delete-orphan",
    )


class UserProfile(Base):
    """User food preferences, address, allergens, and default budget."""

    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    address = Column(String(500), default="", nullable=False)
    city = Column(String(100), default="", nullable=False)
    # Canonical values: "veg", "nonveg", "jain"
    diet = Column(String(20), default="veg", nullable=False)
    allergens = Column(JSON, default=list, nullable=False)
    default_budget = Column(Float, nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    user = relationship("User", back_populates="profile")


class Restaurant(Base):
    """Restaurant seeded from the official Twiggy Genie dataset."""

    __tablename__ = "restaurants"

    id = Column(String(20), primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    city = Column(String(100), nullable=False, index=True)
    cuisine = Column(String(100), nullable=False)
    description = Column(Text, default="", nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    rating = Column(Float, nullable=False)
    open_hours = Column(String(50), nullable=False)
    is_open = Column(Boolean, default=True, nullable=False)
    price_band = Column(Integer, nullable=False)

    dishes = relationship(
        "Dish",
        back_populates="restaurant",
        cascade="all, delete-orphan",
    )


class Dish(Base):
    """Dish belonging to a restaurant from the official dataset."""

    __tablename__ = "dishes"

    id = Column(String(20), primary_key=True, index=True)
    restaurant_id = Column(
        String(20),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False)
    veg_type = Column(String(20), nullable=False)  # "veg", "egg", "nonveg"
    jain_friendly = Column(Boolean, default=False, nullable=False)
    spice_level = Column(Integer, nullable=False)
    allergens = Column(JSON, default=list, nullable=False)
    price = Column(Float, nullable=False)
    prep_minutes = Column(Integer, nullable=False)
    rating = Column(Float, nullable=False)

    restaurant = relationship("Restaurant", back_populates="dishes")


class Cart(Base):
    """Shopping cart owned by a single user."""

    __tablename__ = "carts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    restaurant_id = Column(
        String(20),
        ForeignKey("restaurants.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    user = relationship("User", back_populates="cart")
    items = relationship(
        "CartItem",
        back_populates="cart",
        cascade="all, delete-orphan",
    )


class CartItem(Base):
    """Item inside a user's cart."""

    __tablename__ = "cart_items"

    id = Column(Integer, primary_key=True, index=True)
    cart_id = Column(
        Integer,
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dish_id = Column(
        String(20),
        ForeignKey("dishes.id", ondelete="CASCADE"),
        nullable=False,
    )
    quantity = Column(Integer, default=1, nullable=False)

    cart = relationship("Cart", back_populates="items")


class Order(Base):
    """Placed food order owned by a single user."""

    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    restaurant_id = Column(
        String(20),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    confirmation_id = Column(String(64), unique=True, nullable=True, index=True)
    status = Column(String(30), default="PLACED", nullable=False)
    total_amount = Column(Float, nullable=False)
    delivery_address = Column(String(500), default="", nullable=False)
    estimated_minutes = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    user = relationship("User", back_populates="orders")
    items = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
    )


class UserOrderStats(Base):
    """Persistent lifetime order counters per user (preserved across history pruning)."""

    __tablename__ = "user_order_stats"

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    total_placed = Column(Integer, default=0, nullable=False)
    total_cancelled = Column(Integer, default=0, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class OrderConfirmation(Base):
    """Short-lived confirmation token tying a previewed cart snapshot to a user."""

    __tablename__ = "order_confirmations"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cart_id = Column(
        Integer,
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cart_fingerprint = Column(String(64), nullable=False)
    restaurant_id = Column(
        String(20),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    total_amount = Column(Float, nullable=False)
    estimated_minutes = Column(Integer, nullable=False)
    delivery_address = Column(String(500), default="", nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class HighValueOrderConfirmation(Base):
    """Single-use second explicit confirmation token required for orders above ₹2,000."""

    __tablename__ = "high_value_confirmations"

    id = Column(String(64), primary_key=True, index=True)
    confirmation_id = Column(
        String(64),
        ForeignKey("order_confirmations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cart_fingerprint = Column(String(64), nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class HiddenOrderHistory(Base):
    """Per-user hidden terminal orders for Clear History without deleting Order rows."""

    __tablename__ = "hidden_order_history"

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    order_id = Column(
        Integer,
        ForeignKey("orders.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    hidden_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ConversationSession(Base):
    """Chat session owned by a single authenticated user."""

    __tablename__ = "conversation_sessions"

    id = Column(String(36), primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pending_confirmation_id = Column(String(64), nullable=True)
    pending_total = Column(Float, nullable=True)
    confirmation_stage = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    messages = relationship(
        "ConversationMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ConversationMessage.id",
    )


class ConversationMessage(Base):
    """Single message turn inside a user's conversation session."""

    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        String(36),
        ForeignKey("conversation_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    tool_trace = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    session = relationship("ConversationSession", back_populates="messages")


class OrderItem(Base):
    """Line item inside a placed order."""

    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(
        Integer,
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dish_id = Column(
        String(20),
        ForeignKey("dishes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dish_name = Column(String(255), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
