import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ResponsiveContainer,
  Area,
  Line,
  ComposedChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import "./style.css";

const pages = [
  "Portfolio",
  "Market",
  "Positions",
  "Orders",
  "Trade history",
  "Strategies",
  "Regimes",
  "Risk",
  "Backtest lab",
  "Experiments",
  "Model registry",
  "Monitoring",
  "Configuration",
  "Audit log",
];
type Row = Record<string, any>;
const usd = (v: number) =>
  v.toLocaleString("en-US", { style: "currency", currency: "USD" });
const pct = (v: number) => (100 * v).toFixed(2) + "%";
const fmt = (v: any): string =>
  v == null
    ? "—"
    : typeof v === "number"
      ? v.toLocaleString("en-US", { maximumFractionDigits: 5 })
      : typeof v === "object"
        ? JSON.stringify(v)
        : String(v);
function Table({
  rows,
  empty = "No records yet",
}: {
  rows: Row[];
  empty?: string;
}) {
  const keys = [...new Set(rows.flatMap(Object.keys))];
  return rows.length ? (
    <div className="table">
      <table>
        <thead>
          <tr>
            {keys.map((k) => (
              <th key={k}>{k.replaceAll("_", " ")}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {keys.map((k) => (
                <td key={k}>{fmt(r[k])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <p>{empty}</p>
  );
}
function Chart({ rows, draw = false }: { rows: Row[]; draw?: boolean }) {
  const colors = ["#54dbb1", "#859afd", "#ffbf71", "#c699f9", "#8193a8"];
  const lines = draw
    ? ["drawdown"]
    : ["equity", "passive", "simple", "matched", "cash"].filter(
        (x) => x in rows[0],
      );
  return (
    <ResponsiveContainer width="100%" height={draw ? 180 : 325}>
      <ComposedChart data={rows} margin={{ left: 3, right: 15, top: 16 }}>
        <CartesianGrid vertical={false} stroke="#223142" />
        <XAxis dataKey="date" minTickGap={50} tickLine={false} />
        <YAxis
          width={68}
          domain={["auto", "auto"]}
          tickFormatter={(v) =>
            draw ? pct(v) : "$" + (v / 1000).toFixed(1) + "k"
          }
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          contentStyle={{ background: "#101c29", border: "1px solid #324358" }}
          formatter={(v) => (draw ? pct(Number(v)) : usd(Number(v)))}
        />
        <Legend />
        {draw ? (
          <Area
            dataKey="drawdown"
            isAnimationActive={false}
            stroke="#fd8984"
            fill="#fd898433"
          />
        ) : (
          lines.map((k, i) => (
            <Line
              key={k}
              dataKey={k}
              dot={false}
              isAnimationActive={false}
              stroke={colors[i]}
              strokeWidth={i ? 1.3 : 2.2}
            />
          ))
        )}
      </ComposedChart>
    </ResponsiveContainer>
  );
}
function Cards({ items }: { items: Row }) {
  return (
    <div className="cards">
      {Object.entries(items).map(([k, v]) => (
        <div key={k}>
          <small>{k}</small>
          <strong>{fmt(v)}</strong>
        </div>
      ))}
    </div>
  );
}
function Bars({ items }: { items: Row }) {
  return (
    <>
      {Object.entries(items).map(([k, v]) => (
        <div key={k} className="bar">
          {k.replaceAll("_", " ")} <b>{pct(v)}</b>
          <div>
            <i style={{ width: pct(Math.min(1, Math.max(0, v))) }} />
          </div>
        </div>
      ))}
    </>
  );
}
function App() {
  const [token, T] = useState(""),
    [state, S] = useState<Row>(),
    [selected, R] = useState<Row>(),
    [page, P] = useState(0),
    [error, E] = useState(""),
    [pending, B] = useState(false);
  async function request(url: string, post = false) {
    const r = await fetch("/api/" + url, {
      method: post ? "POST" : "GET",
      headers: { Authorization: "Bearer " + token },
    });
    if (!r.ok)
      throw Error(
        r.status === 401
          ? "Check access token"
          : "Request failed (" + r.status + "). Verify service and ledger.",
      );
    return r.json();
  }
  async function refresh(id?: string) {
    try {
      const s = await request("state");
      S((old: Row | undefined) =>
        old?.paper.killed ? { ...s, paper: { ...s.paper, killed: true } } : s,
      );
      const key =
        id ||
        selected?.id ||
        s.runs.find((x: Row) => x.status === "complete")?.id;
      if (key && key !== selected?.id) R(await request("runs/" + key));
      E("");
    } catch (e) {
      E(String(e));
    }
  }
  useEffect(() => {
    if (state) {
      const t = setInterval(() => refresh(), 30000);
      return () => clearInterval(t);
    }
  }, [state, selected]);
  async function send(path: string) {
    try {
      if (path !== "kill") B(true);
      const r = await request(path, true);
      if (r.killed)
        S(
          (old: Row | undefined) =>
            old && { ...old, paper: { ...old.paper, killed: true } },
        );
      await refresh(r.id);
    } catch (e) {
      E(String(e));
    } finally {
      if (path !== "kill") B(false);
    }
  }
  const logo = (
    <h2>
      <span>◭</span> APEX <em>QUANT</em>
    </h2>
  );
  if (!state)
    return (
      <form
        className="login"
        onSubmit={(e) => {
          e.preventDefault();
          refresh();
        }}
      >
        {logo}
        <h1>Research desk</h1>
        <p>Local access · Paper only</p>
        <label>
          Access token
          <input
            type="password"
            autoComplete="off"
            required
            value={token}
            onChange={(e) => T(e.target.value)}
          />
        </label>
        <button>Open workspace →</button>
        <p role="alert">{error}</p>
      </form>
    );
  const s = state.paper,
    admin = state.role === "admin",
    r = selected,
    m = r?.market,
    b = r?.results[0];
  const research = [1, 5, 6, 8, 9, 10].includes(page);
  const positions = Object.entries(s.positions).map(
    ([symbol, p]: [string, any]) => ({ symbol, ...p, value: p.price * p.qty }),
  );
  const runs = state.runs.filter((x: Row) => x.status === "complete");
  return (
    <div className="layout">
      <aside>
        {logo}
        <nav>
          {pages.map((n, i) => (
            <React.Fragment key={n}>
              {[0, 5, 11].includes(i) && (
                <small>
                  {i === 0
                    ? "Account"
                    : i === 5
                      ? "Research & risk"
                      : "Operations"}
                </small>
              )}
              <button
                className={page === i ? "active" : ""}
                onClick={() => P(i)}
              >
                <em>{String(i + 1).padStart(2, "0")}</em>
                {n}
              </button>
            </React.Fragment>
          ))}
        </nav>
      </aside>
      <main>
        <header>
          <span>● PAPER ONLY　 /　 {state.role}</span>
          <div>
            <button onClick={() => refresh()}>Refresh</button>{" "}
            {admin && (
              <button
                className="stop"
                onClick={() => send("kill")}
                disabled={s.killed}
              >
                {s.killed ? "Paper halted" : "Stop paper trading"}
              </button>
            )}{" "}
            <button onClick={() => location.reload()}>Lock</button>
          </div>
        </header>
        {error && <p role="alert">{error}</p>}
        <small>
          {research
            ? "Historical research · USDT at USD parity"
            : "Manual paper simulation · USD"}
        </small>
        <h1>{pages[page]}</h1>
        {research && page !== 10 && runs.length > 0 && (
          <select
            aria-label="Experiment"
            value={r?.id}
            onChange={(e) => refresh(e.target.value)}
          >
            {runs.map((x: Row) => (
              <option key={x.id} value={x.id}>
                {x.symbol} / {x.strategy} / {x.created.slice(0, 19)} UTC
              </option>
            ))}
          </select>
        )}
        {page === 0 && (
          <>
            <Cards
              items={{
                Equity: usd(s.equity),
                Cash: usd(s.cash),
                "Realized P&L": usd(s.realized),
                Drawdown: pct(1 - s.equity / s.peak),
              }}
            />
            <section>
              <h3>Paper equity</h3>
              {s.history.length ? (
                <Chart
                  rows={s.history.map((x: Row) => ({
                    date: x.timestamp,
                    equity: x.equity,
                  }))}
                />
              ) : (
                <div className="empty">
                  <h2>No paper fills or marks</h2>
                  <p>
                    Capital is unallocated. No strategy has passed validation.
                  </p>
                  <button onClick={() => P(8)}>
                    Explore historical runs →
                  </button>
                </div>
              )}
            </section>
            <section>
              <h3>Allocation</h3>
              <Bars
                items={{
                  Cash: s.cash / s.equity,
                  ...Object.fromEntries(
                    positions.map((x: Row) => [x.symbol, x.value / s.equity]),
                  ),
                }}
              />
            </section>
          </>
        )}
        {page === 8 && admin && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              send("study/" + f.get("symbol") + "/" + f.get("strategy"));
            }}
          >
            <select name="symbol" aria-label="Asset">
              {state.datasets.map((x: string) => (
                <option key={x}>{x}</option>
              ))}
            </select>{" "}
            <select name="strategy" aria-label="Rule">
              <option>trend</option>
              <option>reversion</option>
            </select>{" "}
            <button disabled={pending || !state.datasets.length}>
              {pending ? "Running…" : "Run study"}
            </button>
          </form>
        )}
        {research && !r && page !== 10 && (
          <p>Ingest development data and run a study to begin.</p>
        )}
        {page === 1 && m && (
          <>
            <Cards
              items={{
                Asset: r.symbol,
                "Last bar UTC": m.date,
                Close: usd(m.close),
                Volume: m.volume,
              }}
            />
            <p>Archived daily bars. No real-time feed connected.</p>
          </>
        )}
        {page === 2 && <Table rows={positions} />}
        {page === 3 && (
          <>
            <p>
              Risk-gated paper orders. Waiting targets appear under Positions.
            </p>
            <Table rows={[...s.orders].reverse()} />
          </>
        )}
        {page === 4 && (
          <Table rows={s.history.filter((h: Row) => h.fill_qty).reverse()} />
        )}
        {(page === 5 || page === 8) && r && (
          <>
            <Cards
              items={{
                "Net return": pct(b.total),
                "Max drawdown": pct(b.drawdown),
                Sharpe: b.sharpe,
                "Closed trades": b.trades,
              }}
            />
            <section>
              <h3>
                Historical equity · {r.symbol} / {r.strategy}
              </h3>
              <Chart rows={r.curve} />
              <Chart rows={r.curve} draw />
            </section>
            <p>
              {r.decision}. Matched passive uses realized volatility for
              comparison only.
            </p>
            <h3>Stress results</h3>
            <Table rows={r.results} />
            <h3>Chronological windows</h3>
            <Table rows={r.folds} />
          </>
        )}
        {page === 6 && m && (
          <section>
            <h3>
              {m.regime} · {m.date}
            </h3>
            <Bars items={m.probabilities} />
            <p>Rule scores normalized to one. These are uncalibrated.</p>
          </section>
        )}
        {page === 7 && (
          <section>
            <h3>
              {s.killed ? "Emergency stop latched" : "Paper limits"} · no
              leverage
            </h3>
            <Bars items={state.limits} />
          </section>
        )}
        {page === 9 && (
          <Table
            rows={state.runs.map((x: Row) => ({
              symbol: x.symbol,
              rule: x.strategy,
              status: x.status,
              created: x.created,
              ...x.base,
              id: x.id,
            }))}
          />
        )}
        {page === 10 && (
          <>
            <p>
              BTCUSDT challengers · chronological validation · no active
              champion
            </p>
            <Table rows={state.models} />
          </>
        )}
        {page === 11 && (
          <>
            <Cards
              items={{
                Ledger: s.killed ? "Stopped" : "Reachable",
                Datasets: state.datasets.length,
                Experiments: state.runs.length,
                "Last mark": s.last || "None",
              }}
            />
            <p>Refresh interval 30 seconds. External brokers disconnected.</p>
          </>
        )}
        {page === 12 && (
          <Table
            rows={[
              {
                capital: s.capital,
                mode: "internal paper",
                shorting: false,
                leverage: false,
                ...state.limits,
              },
            ]}
          />
        )}
        {page === 13 && <Table rows={[...s.events].reverse()} />}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
