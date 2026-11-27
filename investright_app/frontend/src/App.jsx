import { useCallback, useEffect, useState } from "react";
import "./App.css";
import { api } from "./api/client";
import { useApiStatus } from "./lib/hooks";

import Auth from "./screens/Auth";
import Chat from "./screens/Chat";
import Dashboard from "./screens/Dashboard";
import Profile from "./screens/Profile";
import Evaluation from "./screens/Evaluation";
import Feedback from "./screens/Feedback";

const STATUS_TEXT = {
  checking: "Connecting…",
  online: "Connected to the server",
  offline: "Can't reach the server",
};

const SCREEN_TITLES = {
  chat: "Your advisor",
  profile: "Your account",
  feedback: "User experience survey",
  evaluation: "Research evaluation",
  dashboard: "Your financial snapshot",
};

// Last overview we fetched, so the screen has something to show while the
// server (which may be waking up) answers.
const CACHE_KEY = "fin_dashboard_cache";
const readCache = () => {
  try { return JSON.parse(localStorage.getItem(CACHE_KEY) || "null"); } catch { return null; }
};

const CHAT_KEYS = ["fin_chat_msgs", "fin_chat_step", "fin_chat_phase", "fin_chat_profile", "fin_chat_risk"];

export default function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(!!localStorage.getItem("token"));
  const [currentUser, setCurrentUser] = useState(null);
  const [screen, setScreen] = useState("dashboard");
  const [mood, setMoodState] = useState(() => localStorage.getItem("fin_advisor_tone") || "straight");
  const setMood = (newMood) => {
    localStorage.setItem("fin_advisor_tone", newMood);
    setMoodState(newMood);
  };
  const [dashboardData, setDashboardData] = useState(() => (localStorage.getItem("token") ? readCache() : null));
  const [dashboardStatus, setDashboardStatus] = useState(() => (readCache() ? "ready" : "loading"));
  const [restartSignal, setRestartSignal] = useState(0);
  const apiStatus = useApiStatus();

  const handleLogout = useCallback(() => {
    localStorage.removeItem("token");
    localStorage.removeItem(CACHE_KEY);
    CHAT_KEYS.forEach((key) => localStorage.removeItem(key));
    setDashboardData(null);
    setDashboardStatus("loading");
    setCurrentUser(null);
    setIsAuthenticated(false);
  }, []);

  // Any request that comes back 401 means the token expired.
  useEffect(() => {
    window.addEventListener("fin:auth-expired", handleLogout);
    return () => window.removeEventListener("fin:auth-expired", handleLogout);
  }, [handleLogout]);

  const loadUser = useCallback(async () => {
    try { setCurrentUser(await api.getUser()); } catch { /* the auth-expired handler covers 401 */ }
  }, []);

  const refreshDashboard = useCallback(async () => {
    try {
      const data = await api.getDashboard();
      setDashboardData(data);
      setDashboardStatus("ready");
      localStorage.setItem(CACHE_KEY, JSON.stringify(data));
    } catch (error) {
      if (error.status === 404) {
        // Signed in, but no profile yet.
        setDashboardData(null);
        setDashboardStatus("empty");
        localStorage.removeItem(CACHE_KEY);
      } else if (error.status !== 401) {
        setDashboardStatus((current) => (current === "ready" ? current : "error"));
      }
    }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return;
    refreshDashboard();
    loadUser();
  }, [isAuthenticated, refreshDashboard, loadUser]);

  const isAdmin = Boolean(currentUser?.is_admin);

  const mainTabs = ["chat", "dashboard", "profile", "feedback", "evaluation"];
  const showTabBar = mainTabs.includes(screen);

  const handleAuthExpired = handleLogout;

  const handleAuthenticated = async () => {
    setIsAuthenticated(true);
    setScreen("dashboard");
  };

  if (!isAuthenticated) {
    return (
      <div className="app-backdrop">
        <div className="web-app entry-app">
          <main className="app-main">
            <Auth onAuthenticated={handleAuthenticated} />
          </main>
        </div>
      </div>
    );
  }

  return (
    <div className="app-backdrop">
      <div className={`web-app authenticated-app`}>
        <aside className="sidebar">
          <div className="sidebar-brand">
            <div className="avatar">F</div>
            <div><strong>Fin</strong><span>wealth, made clear</span></div>
          </div>
          <div className="sidebar-label">Workspace</div>
          <nav className="sidebar-nav" aria-label="Main navigation">
            <button className={screen === "dashboard" ? "active" : ""} aria-current={screen === "dashboard" ? "page" : undefined} onClick={() => setScreen("dashboard")}>
              <span aria-hidden="true">▦</span> Overview
            </button>
            <button className={screen === "chat" ? "active" : ""} aria-current={screen === "chat" ? "page" : undefined} onClick={() => setScreen("chat")}>
              <span aria-hidden="true">✦</span> Ask Fin
            </button>
            <button className={screen === "profile" ? "active" : ""} aria-current={screen === "profile" ? "page" : undefined} onClick={() => setScreen("profile")}>
              <span aria-hidden="true">◎</span> Profile &amp; settings
            </button>
            <button className={screen === "feedback" ? "active" : ""} aria-current={screen === "feedback" ? "page" : undefined} onClick={() => setScreen("feedback")}>
              <span aria-hidden="true">★</span> Experience &amp; feedback
            </button>
            {isAdmin && (
              <button className={screen === "evaluation" ? "active" : ""} aria-current={screen === "evaluation" ? "page" : undefined} onClick={() => setScreen("evaluation")}>
                <span aria-hidden="true">◇</span> Evaluation
              </button>
            )}
          </nav>
          <div className="sidebar-footer">
            <div className={`advisor-status ${apiStatus}`} role="status"><span aria-hidden="true" /> {STATUS_TEXT[apiStatus]}</div>
            <button onClick={handleLogout}>Sign out <span aria-hidden="true">↗</span></button>
          </div>
        </aside>

        <main className="app-main">
          <header className="topbar">
            <div className="mobile-brand">
              <div className="avatar" aria-hidden="true">F</div>
              <div><h1>Fin</h1><div className={`status ${apiStatus === "online" ? "on" : ""}`}>{apiStatus === "offline" ? "offline" : "your investment advisor"}</div></div>
            </div>
            <div className="header-context"><span className="header-kicker">INVESTRIGHT WORKSPACE</span><strong>{SCREEN_TITLES[screen]}</strong></div>
            <button className="header-help" onClick={() => setScreen("chat")}>Ask Fin <span aria-hidden="true">↗</span></button>
          </header>

          <div className="screens">
          <div hidden={screen !== "chat"} className="chat-pane">
            <Chat
              mood={mood}
              restartSignal={restartSignal}
              onProfileComplete={refreshDashboard}
              onViewDashboard={() => setScreen("dashboard")}
              onAuthExpired={handleAuthExpired}
            />
          </div>
          {screen === "dashboard" && (
            <Dashboard data={dashboardData} status={dashboardStatus} onRefresh={refreshDashboard} onStartChat={() => setScreen("chat")} />
          )}
          {screen === "profile" && (
            <Profile
              mood={mood}
              setMood={setMood}
              dashboard={dashboardData}
              onProfileChanged={refreshDashboard}
              onLogout={handleLogout}
              onRestart={() => { setRestartSignal((n) => n + 1); setScreen("chat"); }}
            />
          )}
          {screen === "feedback" && <Feedback isAdmin={isAdmin} currentUser={currentUser} onDone={() => setScreen("dashboard")} />}
          {screen === "evaluation" && (isAdmin ? <Evaluation /> : <Dashboard data={dashboardData} status={dashboardStatus} onRefresh={refreshDashboard} onStartChat={() => setScreen("chat")} />)}
          </div>

        {showTabBar && (
          <nav className="tabbar" aria-label="Main navigation">
            {[
              ["chat", "💬", "Chat"],
              ["dashboard", "📊", "Overview"],
              ["profile", "👤", "Profile"],
              ["feedback", "★", "Review"],
            ].map(([id, icon, label]) => (
              <button
                key={id}
                className={`tab ${screen === id ? "active" : ""}`}
                aria-current={screen === id ? "page" : undefined}
                onClick={() => setScreen(id)}
              >
                <span className="tab-icon" aria-hidden="true">{icon}</span>{label}
              </button>
            ))}
          </nav>
        )}
        </main>
      </div>
    </div>
  );
}
