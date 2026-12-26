"""Shared commerce business logic used by both REST API routes and MCP tools."""

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Cart,
    CartItem,
    Dish,
    HiddenOrderHistory,
    HighValueOrderConfirmation,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    UserOrderStats,
    UserProfile,
)
from app.services.eta import calculate_delivery_eta
from app.services.guardrails import (
    check_allergen_compatibility,
    check_diet_compatibility,
    normalize_allergen_set,
    requires_high_value_confirmation,
)

ORDER_LIFECYCLE = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED", "PREPARING"}


class CommerceError(Exception):
    """Domain error with an HTTP-compatible status code and clear message."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes to UTC for safe comparison."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_user_city_and_address(db: Session, user: User) -> tuple[str, str]:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        return "", ""
    return profile.city or "", profile.address or ""


def _get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def _compute_cart_fingerprint(cart: Cart, items: list[CartItem]) -> str:
    """Create a deterministic hash of the cart's restaurant and dish quantities."""
    payload = {
        "restaurant_id": cart.restaurant_id or "",
        "items": sorted(
            [{"dish_id": item.dish_id, "quantity": item.quantity} for item in items],
            key=lambda x: x["dish_id"],
        ),
    }
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _invalidate_pending_confirmations(db: Session, cart_id: int) -> None:
    """Mark any unused confirmations and high-value confirmations for this cart as invalidated."""
    pending = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.is_used.is_(False),
        )
        .all()
    )
    conf_ids = [conf.id for conf in pending]
    for conf in pending:
        conf.is_used = True
    if conf_ids:
        pending_hv = (
            db.query(HighValueOrderConfirmation)
            .filter(
                HighValueOrderConfirmation.confirmation_id.in_(conf_ids),
                HighValueOrderConfirmation.is_used.is_(False),
            )
            .all()
        )
        for hv in pending_hv:
            hv.is_used = True


def search_restaurants(
    db: Session,
    user: User,
    cuisine: Optional[str] = None,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    eggetarian_only: Optional[bool] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    max_eta_minutes: Optional[int] = None,
    city: Optional[str] = None,
    include_closed: bool = False,
    limit: int = 20,
) -> list[dict]:
    """Search restaurants with cuisine, diet suitability, price, rating, and ETA filters."""
    if limit < 1 or limit > 100:
        raise CommerceError(422, "limit must be between 1 and 100")
    if max_price is not None and max_price < 0:
        raise CommerceError(422, "max_price must be non-negative")
    if min_rating is not None and (min_rating < 0 or min_rating > 5):
        raise CommerceError(422, "min_rating must be between 0 and 5")
    if max_eta_minutes is not None and max_eta_minutes < 1:
        raise CommerceError(422, "max_eta_minutes must be at least 1")

    user_city, _ = _get_user_city_and_address(db, user)
    target_city = city.strip() if city else user_city
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    excluded_allergens = (
        normalize_allergen_set(profile.allergens)
        if profile is not None and profile.allergens
        else set()
    )

    query = db.query(Restaurant)
    if not include_closed:
        query = query.filter(Restaurant.is_open.is_(True))
    if target_city:
        query = query.filter(Restaurant.city.ilike(f"%{target_city}%"))
    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)

    restaurants = query.order_by(Restaurant.rating.desc()).all()
    results: list[dict] = []

    for restaurant in restaurants:
        dishes = restaurant.dishes
        if not dishes:
            continue

        matching_dishes = dishes
        if veg_only:
            matching_dishes = [d for d in matching_dishes if d.veg_type == "veg"]
        elif eggetarian_only:
            matching_dishes = [d for d in matching_dishes if d.veg_type in {"veg", "egg"}]
        if jain_only:
            matching_dishes = [d for d in matching_dishes if d.jain_friendly]
        if max_price is not None:
            matching_dishes = [d for d in matching_dishes if d.price <= max_price]
        if excluded_allergens:
            matching_dishes = [
                d
                for d in matching_dishes
                if d.allergens is not None
                and not (normalize_allergen_set(d.allergens) & excluded_allergens)
            ]

        if not matching_dishes:
            continue

        avg_prep = round(
            sum(d.prep_minutes for d in matching_dishes) / len(matching_dishes)
        )
        eta_minutes = calculate_delivery_eta(
            prep_minutes=avg_prep,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
            user_city=target_city or restaurant.city,
        )
        if max_eta_minutes is not None and eta_minutes > max_eta_minutes:
            continue

        results.append(
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "description": restaurant.description,
                "rating": restaurant.rating,
                "open_hours": restaurant.open_hours,
                "is_open": restaurant.is_open,
                "price_band": restaurant.price_band,
                "estimated_eta_minutes": eta_minutes,
                "min_dish_price": min(d.price for d in matching_dishes),
                "matching_dish_count": len(matching_dishes),
            }
        )
        if len(results) >= limit:
            break

    return results


def get_menu(
    db: Session,
    restaurant_id: str,
    veg_only: Optional[bool] = None,
    jain_only: Optional[bool] = None,
    eggetarian_only: Optional[bool] = None,
    max_price: Optional[float] = None,
    exclude_allergens: Optional[list[str]] = None,
    user: Optional[User] = None,
) -> dict:
    """Return restaurant info and its filtered menu dishes."""
    restaurant = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if restaurant is None:
        raise CommerceError(404, f"Restaurant '{restaurant_id}' not found")

    if max_price is not None and max_price < 0:
        raise CommerceError(422, "max_price must be non-negative")

    excluded = normalize_allergen_set(exclude_allergens)
    if user is not None:
        profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
        if profile is not None and profile.allergens:
            excluded |= normalize_allergen_set(profile.allergens)

    dishes = []
    for dish in sorted(restaurant.dishes, key=lambda d: d.id):
        if veg_only and dish.veg_type != "veg":
            continue
        if eggetarian_only and dish.veg_type not in {"veg", "egg"}:
            continue
        if jain_only and not dish.jain_friendly:
            continue
        if max_price is not None and dish.price > max_price:
            continue
        if excluded:
            if dish.allergens is None:
                continue
            dish_allergens = normalize_allergen_set(dish.allergens)
            if dish_allergens & excluded:
                continue
        dishes.append(
            {
                "id": dish.id,
                "restaurant_id": dish.restaurant_id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens if dish.allergens is not None else None,
                "price": dish.price,
                "prep_minutes": dish.prep_minutes,
                "rating": dish.rating,
            }
        )

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": restaurant.description,
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
        },
        "dishes": dishes,
    }


def view_cart(db: Session, user: User) -> dict:
    """Return the authenticated user's current cart and totals."""
    cart = _get_or_create_cart(db, user)
    db.commit()

    cart_items = db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
    restaurant_name = None
    if cart.restaurant_id:
        rest = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
        restaurant_name = rest.name if rest else None

    items_out: list[dict] = []
    subtotal = 0.0
    for ci in cart_items:
        dish = db.query(Dish).filter(Dish.id == ci.dish_id).first()
        if dish is None:
            continue
        line_total = round(dish.price * ci.quantity, 2)
        subtotal += line_total
        items_out.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": ci.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": dish.allergens or [],
            }
        )

    subtotal = round(subtotal, 2)
    return {
        "cart_id": cart.id,
        "user_id": user.id,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": restaurant_name,
        "items": items_out,
        "subtotal": subtotal,
        "delivery_fee": 0.0,
        "total": subtotal,
    }


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the user's cart, validating restaurant open status."""
    if quantity < 1:
        raise CommerceError(422, "quantity must be at least 1")

    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if dish is None:
        raise CommerceError(404, f"Dish '{dish_id}' not found")

    restaurant = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
    if restaurant is None or not restaurant.is_open:
        raise CommerceError(
            400,
            f"Restaurant '{dish.restaurant_id}' is currently closed and cannot accept orders",
        )

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is not None:
        diet_err = check_diet_compatibility(dish, profile.diet)
        if diet_err:
            raise CommerceError(400, diet_err)
        if profile.allergens:
            allergen_err = check_allergen_compatibility(dish, profile.allergens)
            if allergen_err:
                raise CommerceError(400, allergen_err)

    cart = _get_or_create_cart(db, user)
    existing_items = db.query(CartItem).filter(CartItem.cart_id == cart.id).all()

    if existing_items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        raise CommerceError(
            400,
            f"Cart already contains items from restaurant '{cart.restaurant_id}'. "
            "Remove existing items before ordering from another restaurant.",
        )

    cart.restaurant_id = restaurant.id
    existing_item = next((i for i in existing_items if i.dish_id == dish.id), None)
    if existing_item is not None:
        existing_item.quantity += quantity
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

    _invalidate_pending_confirmations(db, cart.id)
    db.commit()
    return view_cart(db, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    """Update quantity of a dish in the user's cart (0 removes it)."""
    cart = _get_or_create_cart(db, user)
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
        .first()
    )
    if item is None:
        raise CommerceError(404, f"Dish '{dish_id}' is not in your cart")

    if quantity <= 0:
        db.delete(item)
    else:
        item.quantity = quantity

    db.flush()
    remaining = db.query(CartItem).filter(CartItem.cart_id == cart.id).count()
    if remaining == 0:
        cart.restaurant_id = None

    _invalidate_pending_confirmations(db, cart.id)
    db.commit()
    return view_cart(db, user)


def remove_from_cart(db: Session, user: User, dish_id: str) -> dict:
    """Remove a dish from the user's cart."""
    return update_cart_item(db, user, dish_id, quantity=0)


def preview_order(
    db: Session, user: User, delivery_address: Optional[str] = None
) -> dict:
    """Validate cart, calculate final totals/ETA, and issue a confirmation ID."""
    cart = _get_or_create_cart(db, user)
    cart_items = db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
    if not cart_items or not cart.restaurant_id:
        raise CommerceError(400, "Your cart is empty")

    restaurant = db.query(Restaurant).filter(Restaurant.id == cart.restaurant_id).first()
    if restaurant is None or not restaurant.is_open:
        raise CommerceError(
            400, "Restaurant is currently closed and cannot accept orders"
        )

    user_city, profile_address = _get_user_city_and_address(db, user)
    final_address = (
        delivery_address.strip()
        if delivery_address and delivery_address.strip()
        else (profile_address or user_city or restaurant.city)
    )

    items_summary: list[dict] = []
    subtotal = 0.0
    max_prep = 0
    for ci in cart_items:
        dish = db.query(Dish).filter(Dish.id == ci.dish_id).first()
        if dish is None:
            raise CommerceError(400, f"Dish '{ci.dish_id}' is no longer available")
        line_total = round(dish.price * ci.quantity, 2)
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items_summary.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": ci.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
            }
        )

    total_amount = round(subtotal, 2)
    eta_minutes = calculate_delivery_eta(
        prep_minutes=max_prep,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_city=user_city or restaurant.city,
    )

    fingerprint = _compute_cart_fingerprint(cart, cart_items)
    _invalidate_pending_confirmations(db, cart.id)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.ORDER_CONFIRMATION_EXPIRE_MINUTES)
    conf_id = f"conf_{uuid.uuid4().hex[:16]}"

    confirmation = OrderConfirmation(
        id=conf_id,
        user_id=user.id,
        cart_id=cart.id,
        cart_fingerprint=fingerprint,
        restaurant_id=restaurant.id,
        total_amount=total_amount,
        estimated_minutes=eta_minutes,
        delivery_address=final_address,
        is_used=False,
        created_at=now,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    return {
        "confirmation_id": conf_id,
        "expires_at": expires_at.isoformat(),
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "delivery_address": final_address,
        "estimated_minutes": eta_minutes,
        "items": items_summary,
        "subtotal": total_amount,
        "delivery_fee": 0.0,
        "total_amount": total_amount,
        "requires_high_value_confirmation": requires_high_value_confirmation(total_amount),
    }


def _validate_confirmation_for_cart(
    db: Session, user: User, confirmation_id: str
) -> tuple[OrderConfirmation, Cart, list[CartItem], str]:
    """Validate confirmation ownership, unused state, expiry, cart fingerprint, and open restaurant."""
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError(400, "confirmation_id is required to place an order")

    conf = (
        db.query(OrderConfirmation)
        .filter(OrderConfirmation.id == confirmation_id.strip())
        .first()
    )
    if conf is None:
        raise CommerceError(404, "Invalid confirmation_id")
    if conf.user_id != user.id:
        raise CommerceError(403, "confirmation_id does not belong to the current user")
    if conf.is_used:
        raise CommerceError(
            409,
            "confirmation_id has already been used or invalidated by a cart change. "
            "Please call preview_order again.",
        )

    now = datetime.now(timezone.utc)
    if _ensure_utc(conf.expires_at) < now:
        raise CommerceError(
            400, "confirmation_id has expired. Please call preview_order again."
        )

    cart = _get_or_create_cart(db, user)
    cart_items = db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
    if not cart_items or not cart.restaurant_id:
        raise CommerceError(400, "Cannot place order with an empty cart")

    current_fingerprint = _compute_cart_fingerprint(cart, cart_items)
    if current_fingerprint != conf.cart_fingerprint:
        conf.is_used = True
        db.query(HighValueOrderConfirmation).filter(
            HighValueOrderConfirmation.confirmation_id == conf.id,
            HighValueOrderConfirmation.is_used.is_(False),
        ).update({"is_used": True}, synchronize_session="fetch")
        db.commit()
        raise CommerceError(
            400,
            "Cart has changed since preview_order was called. "
            "Please call preview_order again for a fresh confirmation_id.",
        )

    restaurant = db.query(Restaurant).filter(Restaurant.id == conf.restaurant_id).first()
    if restaurant is None or not restaurant.is_open:
        raise CommerceError(
            400, "Restaurant is currently closed and cannot accept orders"
        )

    return conf, cart, cart_items, current_fingerprint


def confirm_high_value_order(db: Session, user: User, confirmation_id: str) -> dict:
    """Issue a single-use second confirmation token for an order above ₹2,000."""
    conf, _cart, _cart_items, current_fingerprint = _validate_confirmation_for_cart(
        db=db, user=user, confirmation_id=confirmation_id
    )
    if not requires_high_value_confirmation(conf.total_amount):
        raise CommerceError(
            400,
            "High-value confirmation is only required for orders above ₹2,000.",
        )

    # Invalidate any prior unused high-value token for this confirmation_id
    db.query(HighValueOrderConfirmation).filter(
        HighValueOrderConfirmation.confirmation_id == conf.id,
        HighValueOrderConfirmation.is_used.is_(False),
    ).update({"is_used": True}, synchronize_session="fetch")

    now = datetime.now(timezone.utc)
    hv_id = f"hvconf_{uuid.uuid4().hex[:16]}"
    hv_conf = HighValueOrderConfirmation(
        id=hv_id,
        confirmation_id=conf.id,
        user_id=user.id,
        cart_fingerprint=current_fingerprint,
        is_used=False,
        created_at=now,
        expires_at=_ensure_utc(conf.expires_at),
    )
    db.add(hv_conf)
    db.commit()

    return {
        "confirmation_id": conf.id,
        "high_value_confirmation_id": hv_id,
        "total_amount": conf.total_amount,
        "expires_at": _ensure_utc(conf.expires_at).isoformat(),
        "requires_high_value_confirmation": True,
    }


def _serialize_order(order: Order, db: Session) -> dict:
    restaurant = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
    return {
        "order_id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else order.restaurant_id,
        "status": order.status,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "estimated_minutes": order.estimated_minutes,
        "confirmation_id": order.confirmation_id,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": round(item.unit_price * item.quantity, 2),
            }
            for item in order.items
        ],
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_confirmation_id: Optional[str] = None,
) -> dict:
    """Place an order only when given valid, unused, unexpired confirmation token(s)."""
    conf, cart, cart_items, current_fingerprint = _validate_confirmation_for_cart(
        db=db, user=user, confirmation_id=confirmation_id
    )
    now = datetime.now(timezone.utc)

    if requires_high_value_confirmation(conf.total_amount):
        if not high_value_confirmation_id or not high_value_confirmation_id.strip():
            raise CommerceError(
                400,
                f"High-value order (₹{conf.total_amount:.2f} > ₹2,000) requires a second "
                "explicit confirmation (high_value_confirmation_id).",
            )
        hv_conf = (
            db.query(HighValueOrderConfirmation)
            .filter(HighValueOrderConfirmation.id == high_value_confirmation_id.strip())
            .first()
        )
        if hv_conf is None or hv_conf.confirmation_id != conf.id:
            raise CommerceError(400, "Invalid high_value_confirmation_id for this order")
        if hv_conf.user_id != user.id:
            raise CommerceError(
                403, "high_value_confirmation_id does not belong to the current user"
            )
        if hv_conf.is_used:
            raise CommerceError(
                409,
                "high_value_confirmation_id has already been used or invalidated. "
                "Please confirm again.",
            )
        if _ensure_utc(hv_conf.expires_at) < now:
            raise CommerceError(
                400,
                "high_value_confirmation_id has expired. Please call preview_order again.",
            )
        if hv_conf.cart_fingerprint != current_fingerprint:
            hv_conf.is_used = True
            conf.is_used = True
            db.commit()
            raise CommerceError(
                400,
                "Cart has changed since high-value confirmation. Please call preview_order again.",
            )

        hv_updated = (
            db.query(HighValueOrderConfirmation)
            .filter(
                HighValueOrderConfirmation.id == hv_conf.id,
                HighValueOrderConfirmation.is_used.is_(False),
            )
            .update({"is_used": True}, synchronize_session="fetch")
        )
        if hv_updated != 1:
            db.rollback()
            raise CommerceError(409, "High-value confirmation has already been used")

    # Atomic conditional update prevents duplicate orders on concurrent requests
    updated_rows = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.id == conf.id,
            OrderConfirmation.is_used.is_(False),
        )
        .update({"is_used": True}, synchronize_session="fetch")
    )
    if updated_rows != 1:
        db.rollback()
        raise CommerceError(409, "Order already placed for this confirmation_id")

    # Initialize/backfill lifetime stats before adding the new order so counts never double-count
    stats = _get_or_init_order_stats(db, user.id)

    order = Order(
        user_id=user.id,
        restaurant_id=conf.restaurant_id,
        confirmation_id=conf.id,
        status="PLACED",
        total_amount=conf.total_amount,
        delivery_address=conf.delivery_address,
        estimated_minutes=conf.estimated_minutes,
    )
    db.add(order)
    db.flush()

    for ci in cart_items:
        dish = db.query(Dish).filter(Dish.id == ci.dish_id).first()
        if dish is None:
            db.rollback()
            raise CommerceError(400, f"Dish '{ci.dish_id}' is no longer available")
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=ci.quantity,
                unit_price=dish.price,
            )
        )

    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete(synchronize_session=False)
    cart.restaurant_id = None
    stats.total_placed += 1
    db.commit()
    db.refresh(order)
    return _serialize_order(order, db)


def _get_owned_order(db: Session, user: User, order_id: int) -> Order:
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise CommerceError(404, f"Order {order_id} not found")
    if order.user_id != user.id:
        raise CommerceError(403, "You do not have access to this order")
    return order


def track_order(db: Session, user: User, order_id: int) -> dict:
    """Return the current status and details of a user's order."""
    order = _get_owned_order(db, user, order_id)
    return _serialize_order(order, db)


def advance_order_status(
    db: Session, user: User, order_id: int, target_status: Optional[str] = None
) -> dict:
    """Simulate order lifecycle progression: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    order = _get_owned_order(db, user, order_id)
    if order.status == "CANCELLED":
        raise CommerceError(400, "Cannot advance a cancelled order")
    if order.status == "DELIVERED":
        raise CommerceError(400, "Order has already been delivered")

    current_idx = ORDER_LIFECYCLE.index(order.status)
    expected_next = ORDER_LIFECYCLE[current_idx + 1]

    if target_status is not None:
        normalized = target_status.strip().upper()
        if normalized != expected_next:
            raise CommerceError(
                400,
                f"Invalid status transition from '{order.status}' to '{normalized}'. "
                f"Expected next status: '{expected_next}'.",
            )

    order.status = expected_next
    db.commit()
    db.refresh(order)
    return _serialize_order(order, db)


def cancel_order(db: Session, user: User, order_id: int) -> dict:
    """Cancel an order if it has not yet gone out for delivery."""
    order = _get_owned_order(db, user, order_id)
    if order.status == "CANCELLED":
        raise CommerceError(400, "Order is already cancelled")
    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            400,
            f"Order cannot be cancelled once status is '{order.status}'",
        )

    stats = _get_or_init_order_stats(db, user.id)
    order.status = "CANCELLED"
    stats.total_cancelled += 1
    db.commit()
    db.refresh(order)
    return _serialize_order(order, db)


def _get_or_init_order_stats(db: Session, user_id: int) -> UserOrderStats:
    """Return or backfill lifetime order counters for the given user."""
    stats = db.query(UserOrderStats).filter(UserOrderStats.user_id == user_id).first()
    if stats is None:
        placed = db.query(Order).filter(Order.user_id == user_id).count()
        cancelled = (
            db.query(Order)
            .filter(Order.user_id == user_id, Order.status == "CANCELLED")
            .count()
        )
        stats = UserOrderStats(
            user_id=user_id,
            total_placed=placed,
            total_cancelled=cancelled,
        )
        db.add(stats)
        db.flush()
    return stats


def get_order_history(db: Session, user: User, limit: int = 3) -> dict:
    """Return the user's latest visible orders and lifetime placed/cancelled counts."""
    db.expire_all()
    stats = _get_or_init_order_stats(db, user.id)
    db.commit()
    hidden_ids = [
        row[0]
        for row in db.query(HiddenOrderHistory.order_id)
        .filter(HiddenOrderHistory.user_id == user.id)
        .all()
    ]
    query = db.query(Order).filter(Order.user_id == user.id)
    if hidden_ids:
        query = query.filter(~Order.id.in_(hidden_ids))
    recent = (
        query.order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "orders": [_serialize_order(o, db) for o in recent],
        "total_placed": stats.total_placed,
        "total_cancelled": stats.total_cancelled,
    }


def clear_order_history(db: Session, user: User) -> dict:
    """Hide all DELIVERED/CANCELLED orders from the user's visible history without deleting DB rows."""
    try:
        _get_or_init_order_stats(db, user.id)
        already_hidden = {
            row[0]
            for row in db.query(HiddenOrderHistory.order_id)
            .filter(HiddenOrderHistory.user_id == user.id)
            .all()
        }
        terminal_ids = [
            row[0]
            for row in db.query(Order.id)
            .filter(
                Order.user_id == user.id,
                Order.status.in_(["DELIVERED", "CANCELLED"]),
            )
            .all()
        ]
        to_hide = [oid for oid in terminal_ids if oid not in already_hidden]
        for oid in to_hide:
            db.add(HiddenOrderHistory(user_id=user.id, order_id=oid))

        db.commit()
    except Exception as exc:
        db.rollback()
        raise CommerceError(500, "Failed to clear order history") from exc

    history = get_order_history(db, user, limit=3)
    history["cleared_count"] = len(to_hide)
    return history
