"""Commerce REST API routes: restaurants, menus, cart, and order lifecycle."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User
from app.schemas import (
    AddToCartRequest,
    AdvanceOrderStatusRequest,
    HighValueConfirmRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
    UpdateCartItemRequest,
)
from app.services import commerce

router = APIRouter(prefix="/api", tags=["commerce"])


def _raise_http(exc: commerce.CommerceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/restaurants")
def list_restaurants(
    cuisine: Optional[str] = Query(default=None),
    veg_only: Optional[bool] = Query(default=None),
    jain_only: Optional[bool] = Query(default=None),
    eggetarian_only: Optional[bool] = Query(default=None),
    max_price: Optional[float] = Query(default=None, ge=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    max_eta_minutes: Optional[int] = Query(default=None, ge=1),
    city: Optional[str] = Query(default=None),
    include_closed: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Search restaurants with cuisine, diet, price, rating, and ETA filters."""
    try:
        items = commerce.search_restaurants(
            db=db,
            user=current_user,
            cuisine=cuisine,
            veg_only=veg_only,
            jain_only=jain_only,
            eggetarian_only=eggetarian_only,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            city=city,
            include_closed=include_closed,
            limit=limit,
        )
        return {"restaurants": items, "count": len(items)}
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    veg_only: Optional[bool] = Query(default=None),
    jain_only: Optional[bool] = Query(default=None),
    eggetarian_only: Optional[bool] = Query(default=None),
    max_price: Optional[float] = Query(default=None, ge=0),
    exclude_allergens: Optional[list[str]] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Retrieve a restaurant's menu and dish details."""
    try:
        return commerce.get_menu(
            db=db,
            restaurant_id=restaurant_id,
            veg_only=veg_only,
            jain_only=jain_only,
            eggetarian_only=eggetarian_only,
            max_price=max_price,
            exclude_allergens=exclude_allergens,
            user=current_user,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/cart")
def get_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """View the logged-in user's cart."""
    db.expire_all()
    return commerce.view_cart(db=db, user=current_user)


@router.post("/cart/items", status_code=status.HTTP_201_CREATED)
def add_cart_item(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Add a dish to the logged-in user's cart."""
    try:
        return commerce.add_to_cart(
            db=db,
            user=current_user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.put("/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Update quantity for a dish in the cart (0 removes it)."""
    try:
        return commerce.update_cart_item(
            db=db,
            user=current_user,
            dish_id=dish_id,
            quantity=payload.quantity,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.delete("/cart/items/{dish_id}")
def delete_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Remove a dish from the logged-in user's cart."""
    try:
        return commerce.remove_from_cart(db=db, user=current_user, dish_id=dish_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders/preview")
def preview_user_order(
    payload: PreviewOrderRequest = PreviewOrderRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Calculate final order total and ETA and issue a confirmation ID."""
    try:
        return commerce.preview_order(
            db=db,
            user=current_user,
            delivery_address=payload.delivery_address,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders/confirm-high-value")
def confirm_high_value_user_order(
    payload: HighValueConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Issue a single-use second confirmation token for an order above ₹2,000."""
    try:
        return commerce.confirm_high_value_order(
            db=db,
            user=current_user,
            confirmation_id=payload.confirmation_id,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def place_user_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Place an order using a valid confirmation ID (and high-value confirmation ID if > ₹2,000)."""
    try:
        return commerce.place_order(
            db=db,
            user=current_user,
            confirmation_id=payload.confirmation_id,
            high_value_confirmation_id=payload.high_value_confirmation_id,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/orders")
def list_order_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return the logged-in user's latest 3 orders and lifetime placed/cancelled counts."""
    try:
        return commerce.get_order_history(db=db, user=current_user, limit=3)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.delete("/orders/history")
def clear_user_order_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Prune older completed/cancelled orders while preserving latest 3, active orders, and lifetime counts."""
    try:
        return commerce.clear_order_history(db=db, user=current_user, keep_latest=3)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.get("/orders/{order_id}")
def get_order_status(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Track an order belonging to the logged-in user."""
    try:
        return commerce.track_order(db=db, user=current_user, order_id=order_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders/{order_id}/advance")
def advance_order(
    order_id: int,
    payload: AdvanceOrderStatusRequest = AdvanceOrderStatusRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Simulate order status progression through the valid lifecycle."""
    try:
        return commerce.advance_order_status(
            db=db,
            user=current_user,
            order_id=order_id,
            target_status=payload.target_status,
        )
    except commerce.CommerceError as exc:
        _raise_http(exc)


@router.post("/orders/{order_id}/cancel")
def cancel_user_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Cancel an order belonging to the logged-in user."""
    try:
        return commerce.cancel_order(db=db, user=current_user, order_id=order_id)
    except commerce.CommerceError as exc:
        _raise_http(exc)
