import { NavLink } from "react-router-dom";
import { useApi } from "../useApi.js";
import { api } from "../api.js";
import TradingCalendar from "./TradingCalendar.jsx";
import { useEffect, useState } from "react";

// The frame around every page: top nav + the routed page content (children).
// It fetches one small thing of its own — the price-source status — because the
// indicator lives in the chrome, not in any single page.
export default function Layout({ children, user, onLogout }) {
  const [theme, setTheme] = useState(() => { try { return localStorage.getItem('shivtech-theme') || 'light'; } catch { return 'light'; } });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('shivtech-theme', theme); } catch {}
  }, [theme]);
  const { data: src } = useApi(() => api.priceSources(), []);
  return (
    <div className="app">
      <header className="topbar-wrap">
        <div className="topbar">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">S<span>↗</span></span><span className="brand-name">Shiv<span>Tech</span></span>
            {src && (
              <span className="source-chip" style={{ marginLeft: 10 }} title={`source: ${src.mode}${src.nse.reachable ? " · NSE live" : " · NSE unreachable, using fallback"}`}>
                <span className={`live-dot ${src.market_open ? "" : "closed"}`} />
                {src.market_open ? "market open" : "market closed"}
                {" · "}
                {src.nse.reachable ? "NSE live" : "delayed"}
              </span>
            )}
          </div>
          <nav>
            <NavLink to="/" end>Dashboard</NavLink>
            <NavLink to="/watchlist">Watchlist</NavLink>
            <NavLink to="/backtest">Backtest</NavLink>
            <NavLink to="/analysis/top-gainers">Analysis</NavLink>
            <NavLink to="/core">Core</NavLink>
            <NavLink to="/gap-study">Gap Study</NavLink>
            <NavLink to="/patterns">Pattern Library</NavLink>
            <NavLink to="/report">Report</NavLink>
          </nav>
          <div className="header-tools">
            <button className="theme-toggle" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}>{theme === 'light' ? '☾' : '☀'} <span>{theme === 'light' ? 'Dark' : 'Light'}</span></button>
            {user && <details className="profile-menu"><summary aria-label="Open profile menu"><span className="profile-avatar">{user.username?.slice(0, 1).toUpperCase() || 'S'}</span></summary><div className="profile-popover"><strong>{user.username}</strong><span className="muted">ShivTech workspace</span><button onClick={onLogout}>Log out</button></div></details>}
          </div>
        </div>
        {user && (
          <div className="topbar-calendar-row">
            <details className="calendar-menu"><summary>Trading calendar</summary><TradingCalendar /></details>
          </div>
        )}
      </header>
      <main className="content">{children}</main>
      <footer className="foot muted">
        ShivTech · Research. Practice. Refine. <span>Virtual trading · No real money</span>
      </footer>
    </div>
  );
}
