import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";

// Polls the API's health endpoint so the sidebar shows the real connection state.
export function useApiStatus(intervalMs = 30000) {
  const [status, setStatus] = useState("checking");
  const online = status === "online";

  useEffect(() => {
    let alive = true;
    const check = () => {
      api.health().then(() => alive && setStatus("online")).catch(() => alive && setStatus("offline"));
    };
    check();
    // While the server is unreachable (or waking up), look again quickly.
    const timer = setInterval(check, online ? intervalMs : 4000);
    window.addEventListener("online", check);
    window.addEventListener("offline", check);
    return () => {
      alive = false;
      clearInterval(timer);
      window.removeEventListener("online", check);
      window.removeEventListener("offline", check);
    };
  }, [intervalMs, online]);

  return status;
}

export function useDebounced(value, delayMs = 250) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(id);
  }, [value, delayMs]);
  return debounced;
}

// Keeps only the newest of several overlapping async calls.
export function useLatest() {
  const counter = useRef(0);
  return (promise) => {
    const id = ++counter.current;
    return promise.then(
      (value) => ({ stale: id !== counter.current, value }),
      (error) => { if (id !== counter.current) return { stale: true }; throw error; },
    );
  };
}
