// Feature #9 - Manage Orders page (admin): all orders in a table,
// update the status, delete an order.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { formatDate, statusLabel } from "./courierShared";
import "./courier.css";
import "./admin.css";

export default function AdminOrders() {
  const [orders, setOrders] = useState([]);
  const [statuses, setStatuses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setError("");
    try {
      const data = await api.adminOrders();
      setOrders(data.orders);
      setStatuses(data.statuses);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleStatus(order, status) {
    if (status === order.status) return;
    setBusyId(order.id);
    setError("");
    setNotice("");
    try {
      const data = await api.adminUpdateStatus(order.id, status);
      setOrders((prev) => prev.map((o) => (o.id === order.id ? { ...o, ...data.order } : o)));
      setNotice(data.message);
    } catch (e) {
      setError(e.message);
      load();
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(order) {
    if (!window.confirm(`Delete order #${order.id}? This cannot be undone.`)) return;
    setBusyId(order.id);
    setError("");
    setNotice("");
    try {
      const data = await api.adminDeleteOrder(order.id);
      setOrders((prev) => prev.filter((o) => o.id !== order.id));
      setNotice(data.message);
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
          <h1>Manage Orders</h1>
          <p>{orders.length} order{orders.length === 1 ? "" : "s"} in the system.</p>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={load}>
          Refresh
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-success">{notice}</div>}

      {orders.length === 0 ? (
        <div className="card courier-empty">There are no orders yet.</div>
      ) : (
        <div className="table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Customer</th>
                <th>Route</th>
                <th>Package</th>
                <th>Delivery time</th>
                <th>Courier</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.id}>
                  <td>
                    <strong>{o.id}</strong>
                  </td>
                  <td>
                    {o.customer_name}
                    <div className="muted">{o.customer_phone}</div>
                  </td>
                  <td>
                    {o.pickup_location} → {o.dropoff_location}
                  </td>
                  <td>{o.package_details}</td>
                  <td>{formatDate(o.delivery_time)}</td>
                  <td>{o.assigned_courier_name || <span className="muted">Not assigned</span>}</td>
                  <td>
                    <div className="cell-actions">
                      <span className={`badge badge-${o.status}`}>{statusLabel(o.status)}</span>
                      <select
                        className="input"
                        aria-label={`Status of order ${o.id}`}
                        value={o.status}
                        disabled={busyId === o.id}
                        onChange={(e) => handleStatus(o, e.target.value)}
                      >
                        {statuses.map((s) => (
                          <option key={s} value={s}>
                            {statusLabel(s)}
                          </option>
                        ))}
                      </select>
                    </div>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      disabled={busyId === o.id}
                      onClick={() => handleDelete(o)}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
