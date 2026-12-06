// Feature #10 - Assign Orders to Courier page (admin): see who has what,
// assign or reassign an order, remove the courier from an order.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { formatDate, statusLabel } from "./courierShared";
import "./courier.css";
import "./admin.css";

export default function AdminAssign() {
  const [orders, setOrders] = useState([]);
  const [couriers, setCouriers] = useState([]);
  const [choice, setChoice] = useState({}); // orderId -> selected courier id
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setError("");
    try {
      const [o, c] = await Promise.all([api.adminOrders(), api.adminCouriers()]);
      setOrders(o.orders);
      setCouriers(c.couriers);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleAssign(order) {
    const courierId = Number(choice[order.id]);
    if (!courierId) {
      setError("Choose a courier first.");
      return;
    }
    setBusyId(order.id);
    setError("");
    setNotice("");
    try {
      const data = await api.adminAssignCourier(order.id, courierId);
      setNotice(data.message);
      setChoice((prev) => ({ ...prev, [order.id]: "" }));
      await load();
    } catch (e) {
      setError(e.message);
      load();
    } finally {
      setBusyId(null);
    }
  }

  async function handleUnassign(order) {
    if (!window.confirm(`Remove the courier from order #${order.id}?`)) return;
    setBusyId(order.id);
    setError("");
    setNotice("");
    try {
      const data = await api.adminUnassignCourier(order.id);
      setNotice(data.message);
      await load();
    } catch (e) {
      setError(e.message);
      load();
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <div className="page-loader">Loading...</div>;

  return (
    <div className="admin-page">
      <div className="courier-head">
        <div>
          <h1>Assign Orders to Couriers</h1>
          <p>Assign new orders, or reassign an order to a different courier.</p>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={load}>
          Refresh
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="courier-chips">
        {couriers.length === 0 && (
          <div className="chip muted">No couriers yet. Run: python seed_demo.py make-courier EMAIL</div>
        )}
        {couriers.map((c) => (
          <div key={c.id} className="chip">
            <strong>{c.name}</strong>
            <span className="muted">
              {c.active_orders} active order{Number(c.active_orders) === 1 ? "" : "s"}
            </span>
          </div>
        ))}
      </div>

      {orders.length === 0 ? (
        <div className="card courier-empty">There are no orders to assign yet.</div>
      ) : (
        <div className="table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Route</th>
                <th>Delivery time</th>
                <th>Status</th>
                <th>Current courier</th>
                <th>Assign / reassign</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => {
                const closed = o.status === "delivered" || o.status === "cancelled";
                return (
                  <tr key={o.id}>
                    <td>
                      <strong>{o.id}</strong>
                    </td>
                    <td>
                      {o.pickup_location} → {o.dropoff_location}
                    </td>
                    <td>{formatDate(o.delivery_time)}</td>
                    <td>
                      <span className={`badge badge-${o.status}`}>{statusLabel(o.status)}</span>
                    </td>
                    <td>{o.assigned_courier_name || <span className="muted">Not assigned</span>}</td>
                    <td>
                      {closed ? (
                        <span className="muted">Closed</span>
                      ) : (
                        <div className="cell-actions">
                          <select
                            className="input"
                            aria-label={`Courier for order ${o.id}`}
                            value={choice[o.id] || ""}
                            disabled={busyId === o.id}
                            onChange={(e) => setChoice((p) => ({ ...p, [o.id]: e.target.value }))}
                          >
                            <option value="">Choose courier...</option>
                            {couriers
                              .filter((c) => c.id !== o.courier_id)
                              .map((c) => (
                                <option key={c.id} value={c.id}>
                                  {c.name}
                                </option>
                              ))}
                          </select>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            disabled={busyId === o.id}
                            onClick={() => handleAssign(o)}
                          >
                            {o.courier_id ? "Reassign" : "Assign"}
                          </button>
                          {o.courier_id && !["picked_up", "in_transit"].includes(o.status) && (
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              disabled={busyId === o.id}
                              onClick={() => handleUnassign(o)}
                            >
                              Remove
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
