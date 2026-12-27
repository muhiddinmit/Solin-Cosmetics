import { api } from "../api.js";
import { lineChart } from "../charts.js";
import { badge, dt, esc, krw, showError } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Overview");
if (ctx) {
  try {
    const d = await api("/admin/analytics/overview/");
    const k = d.kpis;
    const kpi = (label, value, sub = "") => `<div class="card"><div class="kpi__label">${esc(label)}</div><div class="kpi__value">${esc(value)}</div><div class="kpi__sub">${esc(sub)}</div></div>`;
    const maxUnits = Math.max(...d.category_breakdown.map((c) => c.units_sold), 1);
    ctx.root.innerHTML = `
      <div class="grid kpi">
        ${kpi("Net revenue", krw(k.total_revenue), `Gross ${krw(k.gross_revenue)} · Refunded ${krw(k.total_refunded)}`)}
        ${kpi("Total orders", k.total_orders, `${k.pending_orders} in progress`)}
        ${kpi("Customers", k.total_customers)}
        ${kpi("Products", k.total_products, `${k.active_products} active · ${k.low_stock_variants} low stock`)}
        ${kpi("Pending reviews", k.pending_reviews)}
        ${kpi("Open inquiries", k.open_inquiries, `${k.newsletter_subscribers} newsletter subscribers`)}
      </div>
      <div class="grid two">
        <div class="card"><h2>Revenue — last 14 days</h2><div id="rev-chart"></div></div>
        <div class="card"><h2>Units sold by category</h2>${d.category_breakdown.map((c) => `<div class="bar-row"><span>${esc(c.category_name)}</span><div class="bar-track"><div class="bar-fill" style="width:${(c.units_sold / maxUnits) * 100}%"></div></div><span class="num">${c.units_sold}</span></div>`).join("") || '<div class="empty">No data</div>'}</div>
      </div>
      <div class="card"><h2>Recent orders</h2><div class="table-wrap"><table><thead><tr><th>Order</th><th>Customer</th><th>Status</th><th>Payment</th><th class="num">Total</th><th>Placed</th></tr></thead><tbody>
        ${d.recent_orders.map((o) => `<tr><td><a href="orders.html?q=${encodeURIComponent(o.order_number)}">${esc(o.order_number)}</a></td><td>${esc(o.customer_name)}<div class="muted">${esc(o.customer_email)}</div></td><td>${badge(o.status)}</td><td>${badge(o.payment_status)}</td><td class="num">${krw(o.grand_total)}</td><td>${dt(o.created_at)}</td></tr>`).join("") || '<tr><td colspan="6" class="empty">No orders yet</td></tr>'}
      </tbody></table></div></div>
      <div class="card"><h2>Best-selling products</h2><div class="table-wrap"><table><thead><tr><th>Product</th><th>Category</th><th class="num">Price</th><th class="num">Sold</th><th class="num">Stock</th></tr></thead><tbody>
        ${d.best_selling_products.map((p) => `<tr><td>${esc(p.name)}<div class="muted">${esc(p.brand_name)} · ${esc(p.sku_prefix)}</div></td><td>${esc(p.category_name)}</td><td class="num">${krw(p.effective_price)}</td><td class="num">${p.total_sold}</td><td class="num">${p.available_stock}</td></tr>`).join("")}
      </tbody></table></div></div>`;
    lineChart(document.getElementById("rev-chart"), d.revenue_series, { valueKey: "revenue", labelKey: "date", format: (v) => krw(v) });
  } catch (e) { showError(e); }
}
