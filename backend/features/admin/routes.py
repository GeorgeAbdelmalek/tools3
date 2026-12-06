"""Admin features.

Feature #9  - Manage Orders   (list all orders, update status, delete)
Feature #10 - Assign Orders to Courier (list couriers, assign / reassign)
"""
from flask import Blueprint, g, jsonify

try:
    from ...auth_utils import error, parse_json
    from ...db import get_db
    from ..courier.routes import roles_required
except ImportError:
    from auth_utils import error, parse_json
    from db import get_db
    from features.courier.routes import roles_required

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
admin_required = roles_required("admin")

ALL_STATUSES = ["pending", "accepted", "picked_up", "in_transit", "delivered", "cancelled"]

ORDER_SELECT = """
    SELECT o.*,
           u.name  AS customer_name,
           u.phone AS customer_phone,
           c.name  AS assigned_courier_name
    FROM orders o
    JOIN users u ON u.id = o.user_id
    LEFT JOIN users c ON c.id = o.courier_id
"""


def _order(order_id: int):
    return get_db().execute(ORDER_SELECT + " WHERE o.id = ?", (order_id,)).fetchone()


def _record_history(db, order_id: int, status: str) -> None:
    db.execute(
        "INSERT INTO order_status_history (order_id, status, changed_by) VALUES (?, ?, ?)",
        (order_id, status, g.user["id"]),
    )


# --------------------------------------------------------------------------
# Feature #9 - Manage Orders
# --------------------------------------------------------------------------
@admin_bp.get("/orders")
@admin_required
def list_all_orders():
    rows = get_db().execute(ORDER_SELECT + " ORDER BY o.created_at DESC, o.id DESC").fetchall()
    return jsonify({"orders": [dict(row) for row in rows], "statuses": ALL_STATUSES})


@admin_bp.patch("/orders/<int:order_id>/status")
@admin_required
def update_status(order_id: int):
    data = parse_json()
    new_status = str(data.get("status", "")).strip().lower()
    if new_status not in ALL_STATUSES:
        return error(
            "Invalid status", 400, {"status": "Status must be one of: " + ", ".join(ALL_STATUSES)}
        )

    row = _order(order_id)
    if row is None:
        return error("Order not found", 404)
    if row["status"] == new_status:
        return error(f"Order is already {new_status}", 409)

    db = get_db()
    db.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
    # Going back to pending means nobody has accepted it yet.
    if new_status == "pending":
        db.execute(
            "UPDATE orders SET courier_name = NULL, courier_phone = NULL WHERE id = ?",
            (order_id,),
        )
    _record_history(db, order_id, new_status)
    db.commit()
    return jsonify({"message": f"Order #{order_id} is now {new_status}", "order": dict(_order(order_id))})


@admin_bp.delete("/orders/<int:order_id>")
@admin_required
def delete_order(order_id: int):
    if _order(order_id) is None:
        return error("Order not found", 404)
    db = get_db()
    db.execute("DELETE FROM orders WHERE id = ?", (order_id,))  # history rows cascade
    db.commit()
    return jsonify({"message": f"Order #{order_id} deleted", "order_id": order_id})


# --------------------------------------------------------------------------
# Feature #10 - Assign Orders to Courier
# --------------------------------------------------------------------------
@admin_bp.get("/couriers")
@admin_required
def list_couriers():
    rows = get_db().execute(
        """
        SELECT u.id, u.name, u.email, u.phone,
               COALESCE(SUM(CASE WHEN o.status IN ('pending','accepted','picked_up','in_transit')
                                 THEN 1 ELSE 0 END), 0) AS active_orders
        FROM users u
        LEFT JOIN orders o ON o.courier_id = u.id
        WHERE u.role = 'courier'
        GROUP BY u.id
        ORDER BY u.name
        """
    ).fetchall()
    return jsonify({"couriers": [dict(row) for row in rows]})


@admin_bp.put("/orders/<int:order_id>/courier")
@admin_required
def assign_courier(order_id: int):
    """Assign an order to a courier, or reassign it to a different one."""
    data = parse_json()
    try:
        courier_id = int(data.get("courier_id"))
    except (TypeError, ValueError):
        return error("courier_id is required", 400, {"courier_id": "Choose a courier."})

    db = get_db()
    order = _order(order_id)
    if order is None:
        return error("Order not found", 404)
    if order["status"] in ("delivered", "cancelled"):
        return error(f"A {order['status']} order cannot be assigned", 409)

    courier = db.execute(
        "SELECT id, name FROM users WHERE id = ? AND role = 'courier'", (courier_id,)
    ).fetchone()
    if courier is None:
        return error("Courier not found", 404)
    if order["courier_id"] == courier_id:
        return error(f"Order is already assigned to {courier['name']}", 409)

    # The new courier has to accept it again, so the order goes back to pending.
    db.execute(
        "UPDATE orders SET courier_id = ?, courier_name = NULL, courier_phone = NULL, "
        "status = 'pending' WHERE id = ?",
        (courier_id, order_id),
    )
    _record_history(db, order_id, "assigned")
    db.commit()
    return jsonify(
        {"message": f"Order #{order_id} assigned to {courier['name']}", "order": dict(_order(order_id))}
    )


@admin_bp.delete("/orders/<int:order_id>/courier")
@admin_required
def unassign_courier(order_id: int):
    order = _order(order_id)
    if order is None:
        return error("Order not found", 404)
    if order["courier_id"] is None:
        return error("Order has no courier", 409)
    if order["status"] in ("picked_up", "in_transit", "delivered"):
        return error(f"Cannot remove the courier from an order that is {order['status']}", 409)

    db = get_db()
    db.execute(
        "UPDATE orders SET courier_id = NULL, courier_name = NULL, courier_phone = NULL, "
        "status = CASE WHEN status = 'accepted' THEN 'pending' ELSE status END WHERE id = ?",
        (order_id,),
    )
    _record_history(db, order_id, "unassigned")
    db.commit()
    return jsonify({"message": f"Courier removed from order #{order_id}", "order": dict(_order(order_id))})
