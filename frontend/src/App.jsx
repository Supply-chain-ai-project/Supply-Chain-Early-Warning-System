import { useState, useEffect } from "react";
import "./App.css";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";

const API = "http://localhost:8000";

const levelColor = { HIGH: "#e53935", MEDIUM: "#fb8c00", LOW: "#43a047" };
const levelIcon = { HIGH: "🔴", MEDIUM: "🟠", LOW: "🟢" };

export default function App() {
  const [tab, setTab] = useState("live");
  return (
    <div className="app">
      <div className="fx">
        {Array.from({ length: 14 }).map((_, i) => (
          <span
            key={i}
            className={`orb ${["c", "v", "p"][i % 3]}`}
            style={{
              left: `${(i * 7.3) % 100}%`,
              animationDuration: `${12 + (i % 6) * 3}s`,
              animationDelay: `${-(i * 1.7)}s`,
            }}
          />
        ))}
      </div>
      <div className="scan" />
      <header>
        <h1>⚠️ Supply Chain Early-Warning System</h1>
        <p className="subtitle">
          An ML model predicts late-delivery risk before shipping; AI agents explain why,
          a boardroom debates the action, and you can question its reasoning.
        </p>
      </header>

      <div className="tabs">
        <button className={tab === "live" ? "tab active" : "tab"} onClick={() => setTab("live")}>
          🛰️ Live Feed
        </button>
        <button className={tab === "dashboard" ? "tab active" : "tab"} onClick={() => setTab("dashboard")}>
          📊 Order Dashboard
        </button>
        <button className={tab === "manual" ? "tab active" : "tab"} onClick={() => setTab("manual")}>
          ✍️ Manual Scenario
        </button>
        <button className={tab === "performance" ? "tab active" : "tab"} onClick={() => setTab("performance")}>
          📈 Model Performance
        </button>
      </div>

      {tab === "live" && <LiveTab />}
      {tab === "dashboard" && <DashboardTab />}
      {tab === "manual" && <ManualTab />}
      {tab === "performance" && <PerformanceTab />}
    </div>
  );
}

function ShipmentCard({ s }) {
  const [analysis, setAnalysis] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [board, setBoard] = useState(null);
  const [convening, setConvening] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [asking, setAsking] = useState(false);

  const summary = `${s.product} to ${s.customer_city} (${s.order_region}), via ${s.shipping_mode}, ${s.scheduled_days}-day window, risk ${Math.round(s.risk_probability * 100)}%.`;

  async function analyze() {
    setAnalyzing(true);
    const res = await fetch(`${API}/analyze`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(s),
    });
    setAnalysis(await res.json());
    setAnalyzing(false);
  }

  async function convene() {
    setConvening(true);
    const res = await fetch(`${API}/boardroom`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(s),
    });
    setBoard(await res.json());
    setConvening(false);
  }

  async function ask() {
    if (!question.trim()) return;
    setAsking(true);
    const res = await fetch(`${API}/ask`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        shipment_summary: summary,
        opinions: board.opinions,
        decision: board.decision,
        question,
      }),
    });
    const data = await res.json();
    setAnswer(data.answer);
    setAsking(false);
  }

  return (
    <div className="card" style={{ borderLeft: `6px solid ${levelColor[s.risk_level]}` }}>
      <div className="card-head">
        {levelIcon[s.risk_level]} <b>{s.product}</b> → {s.customer_city} ({s.order_region})
      </div>
      <div className="card-meta">
        Mode: {s.shipping_mode} | Scheduled: {s.scheduled_days} days |{" "}
        <b style={{ color: levelColor[s.risk_level] }}>
          Risk: {Math.round(s.risk_probability * 100)}% ({s.risk_level})
        </b>
      </div>

      {(s.risk_level === "HIGH" || s.risk_level === "MEDIUM") && (
        <button className="explain-btn" onClick={analyze} disabled={analyzing}>
          {analyzing ? "Analyzing..." : "💡 Explain & recommend action"}
        </button>
      )}

      {analysis && (
        <div className="analysis">
          <div className="explain-box"><b>Why it's risky:</b><br />{analysis.explanation}</div>
          <div className="action-box"><b>Recommended action:</b><br />{analysis.action}</div>
        </div>
      )}

      {s.risk_level === "HIGH" && (
        <button className="board-btn" onClick={convene} disabled={convening}>
          {convening ? "Boardroom debating..." : "🏢 Convene Boardroom for decision"}
        </button>
      )}

      {board && (
        <div className="boardroom">
          <h4>💬 Boardroom Debate</h4>
          <div className="opinions">
            {Object.entries(board.opinions).map(([agent, op]) => (
              <div key={agent} className="opinion"><b>{agent}</b><br />{op}</div>
            ))}
          </div>
          <div className="decision-box"><b>🎯 Final Decision:</b><br />{board.decision}</div>

          <div className="qa">
            <h4>❓ Ask the Boardroom</h4>
            <p className="qa-hint">e.g. "Why did you prioritize the Cost Agent?" or "What if the profit was negative?"</p>
            <div className="qa-row">
              <input value={question} onChange={(e) => setQuestion(e.target.value)}
                placeholder="Type your question..." />
              <button onClick={ask} disabled={asking}>{asking ? "..." : "Ask"}</button>
            </div>
            {answer && <div className="answer-box">{answer}</div>}
          </div>
        </div>
      )}
    </div>
  );
}

function LiveTab() {
  const [orders, setOrders] = useState([]);
  const [running, setRunning] = useState(true);
  const [stats, setStats] = useState({ total: 0, high: 0 });
  const [pulse, setPulse] = useState(false);

  useEffect(() => {
    if (!running) return;
    const interval = setInterval(async () => {
      try {
        const res = await fetch(`${API}/live_order`);
        const order = await res.json();
        setPulse(true);
        setTimeout(() => setPulse(false), 400);
        setOrders((prev) => [order, ...prev].slice(0, 20)); // keep last 20
        setStats((s) => ({
          total: s.total + 1,
          high: s.high + (order.risk_level === "HIGH" ? 1 : 0),
        }));
      } catch { /* backend not ready */ }
    }, 5000); // new order every 5s
    return () => clearInterval(interval);
  }, [running]);

  const levelColor = { HIGH: "#FF3860", MEDIUM: "#FFB020", LOW: "#00E8A0" };
  const levelIcon = { HIGH: "🔴", MEDIUM: "🟠", LOW: "🟢" };

  return (
    <div>
      <div className="live-header">
        <div className="live-status">
          <span className={`live-dot ${running ? "on" : "off"} ${pulse ? "ping" : ""}`} />
          {running ? "LIVE — orders streaming in" : "PAUSED"}
        </div>
        <button className="live-toggle" onClick={() => setRunning((r) => !r)}>
          {running ? "⏸ Pause" : "▶ Resume"}
        </button>
      </div>

      <div className="kpis" style={{ marginBottom: 20 }}>
        <div className="kpi"><span>Orders processed</span><b>{stats.total}</b></div>
        <div className="kpi"><span>High-risk caught</span><b>{stats.high}</b></div>
        <div className="kpi"><span>Feed status</span><b style={{ fontSize: "1.3rem" }}>{running ? "ACTIVE" : "PAUSED"}</b></div>
      </div>

      <h2>🛰️ Incoming Orders</h2>
      {orders.length === 0 && <div className="empty">Waiting for orders to arrive...</div>}

      <div className="feed">
        {orders.map((o, i) => (
          <div key={o.id + i} className={`feed-row ${i === 0 ? "fresh" : ""}`}
            style={{ borderLeft: `4px solid ${levelColor[o.risk_level]}` }}>
            <span className="feed-time">{o.timestamp}</span>
            <span className="feed-id">{o.id}</span>
            <span className="feed-product">{levelIcon[o.risk_level]} {o.product} → {o.customer_city}</span>
            <span className="feed-mode">{o.shipping_mode}</span>
            <span className="feed-risk" style={{ color: levelColor[o.risk_level] }}>
              {Math.round(o.risk_probability * 100)}% {o.risk_level}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function DashboardTab() {
  const [sum, setSum] = useState(null);
  const [orders, setOrders] = useState([]);
  const [meta, setMeta] = useState({ page: 1, total_pages: 1, total_matches: 0 });
  const [loading, setLoading] = useState(false);

  // filters
  const [riskLevels, setRiskLevels] = useState([]);
  const [region, setRegion] = useState("");
  const [mode, setMode] = useState("");
  const [search, setSearch] = useState("");
  const [liveOnly, setLiveOnly] = useState(false);
  const [page, setPage] = useState(1);

  // load summary once
  useEffect(() => {
    fetch(`${API}/dashboard_summary`).then((r) => r.json()).then(setSum).catch(() => {});
  }, []);

  // load orders whenever filters/page change
  useEffect(() => {
    setLoading(true);
    fetch(`${API}/dashboard`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        risk_levels: riskLevels, region, shipping_mode: mode, search, live_only: liveOnly, page, page_size: 15,
      }),
    })
      .then((r) => r.json())
      .then((d) => {
        setOrders(d.orders);
        setMeta({ page: d.page, total_pages: d.total_pages, total_matches: d.total_matches });
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, [riskLevels, region, mode, search, liveOnly, page]);

  function toggleRisk(level) {
    setPage(1);
    setRiskLevels((r) => r.includes(level) ? r.filter((x) => x !== level) : [...r, level]);
  }

  if (!sum) return <div className="empty">Loading dashboard...</div>;

  return (
    <div>
      {/* Summary KPIs */}
      <h2>📊 Order Overview</h2>
      <div className="kpis">
        <div className="kpi"><span>Total orders</span><b>{sum.total}</b></div>
        <div className="kpi"><span>🔴 High risk</span><b>{sum.high}</b></div>
        <div className="kpi"><span>🟠 Medium</span><b>{sum.medium}</b></div>
        <div className="kpi"><span>🟢 Low</span><b>{sum.low}</b></div>
        <div className="kpi"><span>% at high risk</span><b>{sum.high_pct}%</b></div>
      </div>

      {/* Charts */}
      <div className="charts">
        <div className="chart-box">
          <h4>High-Risk % by Region</h4>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={sum.region_chart} layout="vertical" margin={{ left: 10 }}>
              <XAxis type="number" domain={[0, 100]} tick={{ fill: "#9aa0a6", fontSize: 11 }} />
              <YAxis type="category" dataKey="name" width={110} tick={{ fill: "#c0c4c8", fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "#161b22", border: "1px solid #30363d", borderRadius: 8 }}
                labelStyle={{ color: "#EAF2FF" }}
                itemStyle={{ color: "#00E5FF" }}
              />
              <Bar dataKey="high_pct" radius={[0, 4, 4, 0]}>
                {sum.region_chart.map((e, i) => (
                  <Cell key={i} fill={e.high_pct >= 60 ? "#e53935" : e.high_pct >= 40 ? "#fb8c00" : "#43a047"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-box">
          <h4>High-Risk % by Shipping Mode</h4>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={sum.mode_chart}>
              <XAxis dataKey="name" tick={{ fill: "#c0c4c8", fontSize: 11 }} />
              <YAxis domain={[0, 100]} tick={{ fill: "#9aa0a6", fontSize: 11 }} />
              <Tooltip
                contentStyle={{ background: "#161b22", border: "1px solid #30363d", borderRadius: 8 }}
                labelStyle={{ color: "#EAF2FF" }}
                itemStyle={{ color: "#00E5FF" }}
              />
              <Bar dataKey="high_pct" radius={[4, 4, 0, 0]}>
                {sum.mode_chart.map((e, i) => (
                  <Cell key={i} fill={e.high_pct >= 60 ? "#e53935" : e.high_pct >= 40 ? "#fb8c00" : "#43a047"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Filters */}
      <div className="filters">
        <div className="filter-group">
          <span>Risk:</span>
          {["HIGH", "MEDIUM", "LOW"].map((lvl) => (
            <button key={lvl}
              className={riskLevels.includes(lvl) ? "chip active" : "chip"}
              onClick={() => toggleRisk(lvl)}>{lvl}</button>
          ))}
        </div>
        <select value={region} onChange={(e) => { setPage(1); setRegion(e.target.value); }}>
          <option value="">All regions</option>
          {sum.regions.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <select value={mode} onChange={(e) => { setPage(1); setMode(e.target.value); }}>
          <option value="">All shipping modes</option>
          {sum.shipping_modes.map((m) => <option key={m} value={m}>{m}</option>)}
        </select>
        <input placeholder="Search product or city..."
          value={search} onChange={(e) => { setPage(1); setSearch(e.target.value); }} />
        <button className={liveOnly ? "chip active" : "chip"}
          onClick={() => { setPage(1); setLiveOnly((v) => !v); }}>
          🛰️ Live only
        </button>
      </div>

      <div className="result-count">
        {loading ? "Loading..." : `${meta.total_matches} orders match`}
      </div>

      {/* Order cards */}
      {orders.map((s) => <ShipmentCard key={s.id} s={s} />)}

      {/* Pagination */}
      {meta.total_pages > 1 && (
        <div className="pagination">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)}>← Prev</button>
          <span>Page {meta.page} of {meta.total_pages}</span>
          <button disabled={page >= meta.total_pages} onClick={() => setPage(page + 1)}>Next →</button>
        </div>
      )}
    </div>
  );
}

function PerformanceTab() {
  const [perf, setPerf] = useState(null);
  useEffect(() => {
    fetch(`${API}/model_performance`).then((r) => r.json()).then(setPerf).catch(() => {});
  }, []);

  if (!perf) return <div className="empty">Loading model performance...</div>;

  return (
    <div>
      <h2>📈 Model Performance</h2>
      <p className="subtitle">
        Validated on {perf.test_set_size.toLocaleString()} held-out orders the model never saw during training.
      </p>

      <div className="kpis">
        <div className="kpi"><span>ROC-AUC</span><b>{perf.roc_auc}</b></div>
        <div className="kpi"><span>High-risk precision</span><b>{perf.high_risk_precision}%</b></div>
        <div className="kpi"><span>Explanation faithfulness</span><b>{perf.explanation_faithfulness}/5</b></div>
        <div className="kpi"><span>Explanation clarity</span><b>{perf.explanation_clarity}/5</b></div>
      </div>

      <div className="chart-box" style={{ marginTop: 20 }}>
        <h4>Risk-Tier Calibration — do the tiers match real late rates?</h4>
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={perf.tier_calibration}>
            <XAxis dataKey="tier" tick={{ fill: "#c0c4c8" }} />
            <YAxis domain={[0, 100]} tick={{ fill: "#9aa0a6" }} />
            <Tooltip
                contentStyle={{ background: "#161b22", border: "1px solid #30363d", borderRadius: 8 }}
                labelStyle={{ color: "#EAF2FF" }}
                itemStyle={{ color: "#00E5FF" }}
              />
            <Bar dataKey="actual_late_rate" radius={[4, 4, 0, 0]}>
              {perf.tier_calibration.map((e, i) => (
                <Cell key={i} fill={e.tier === "HIGH" ? "#e53935" : e.tier === "MEDIUM" ? "#fb8c00" : "#43a047"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <p className="chart-note">
          Clean separation (85% → 57% → 36%) proves the risk tiers are meaningful, not arbitrary.
        </p>
      </div>
    </div>
  );
}

function ManualTab() {
  const [opts, setOpts] = useState(null);
  const [form, setForm] = useState({
    product: "", customer_city: "", order_region: "",
    shipping_mode: "First Class", scheduled_days: 1, market: "", order_type: "DEBIT",
  });
  const [scored, setScored] = useState(null);
  const [scoring, setScoring] = useState(false);

  useEffect(() => {
    fetch(`${API}/options`)
      .then((r) => r.json())
      .then((data) => {
        setOpts(data);
        const firstRegion = data.regions?.[0] ?? "";
        const firstCity = data.region_to_cities?.[firstRegion]?.[0] ?? "";
        const market = data.region_to_market?.[firstRegion] ?? "";
        setForm((f) => ({
          ...f,
          product: data.products?.[0] ?? f.product,
          order_region: firstRegion,
          customer_city: firstCity,
          market,
          shipping_mode: data.shipping_modes?.[0] ?? f.shipping_mode,
          order_type: data.order_types?.[0] ?? f.order_type,
          scheduled_days: data.scheduled_days?.[0] ?? f.scheduled_days,
        }));
      })
      .catch(() => {});
  }, []);

  function upd(k, v) { setForm((f) => ({ ...f, [k]: v })); }

  function changeRegion(region) {
    const cities = opts.region_to_cities?.[region] ?? [];
    const market = opts.region_to_market?.[region] ?? "";
    setForm((f) => ({ ...f, order_region: region, customer_city: cities[0] ?? "", market }));
  }

  async function score() {
    setScoring(true);
    try {
      const res = await fetch(`${API}/score_manual`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, scheduled_days: Number(form.scheduled_days) }),
      });
      const data = await res.json();
      setScored({ ...data, id: "manual" });
    } catch { alert("Backend not reachable."); }
    setScoring(false);
  }

  if (!opts) return <div className="empty">Loading options from backend...</div>;

  const citiesForRegion = opts.region_to_cities?.[form.order_region] ?? [];

  return (
    <div className="layout">
      <aside className="sidebar">
        <h3>✍️ Enter a Shipment</h3>

        <label>Product</label>
        <select value={form.product} onChange={(e) => upd("product", e.target.value)}>
          {opts.products.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>

        <label>Order region</label>
        <select value={form.order_region} onChange={(e) => changeRegion(e.target.value)}>
          {opts.regions.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>

        <label>Customer city (in {form.order_region})</label>
        <select value={form.customer_city} onChange={(e) => upd("customer_city", e.target.value)}>
          {citiesForRegion.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>

        <label>Market (auto from region)</label>
        <input value={form.market} readOnly className="readonly" />

        <label>Shipping mode</label>
        <select value={form.shipping_mode} onChange={(e) => upd("shipping_mode", e.target.value)}>
          {opts.shipping_modes.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>

        <label>Scheduled days</label>
        <select value={form.scheduled_days} onChange={(e) => upd("scheduled_days", e.target.value)}>
          {opts.scheduled_days.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>

        <label>Order type</label>
        <select value={form.order_type} onChange={(e) => upd("order_type", e.target.value)}>
          {opts.order_types.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>

        <button className="scan-btn" onClick={score} disabled={scoring}>
          {scoring ? "Scoring..." : "🎯 Predict Risk"}
        </button>
      </aside>

      <main className="main">
        <h2>Your Scenario</h2>
        {!scored && <div className="empty">Fill the form and click "Predict Risk".</div>}
        {scored && <ShipmentCard s={scored} />}
      </main>
    </div>
  );
}
