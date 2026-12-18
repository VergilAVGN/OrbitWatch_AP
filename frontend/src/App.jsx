import { useCallback, useEffect, useState } from "react";
import SatelliteMap from "./SatelliteMap.jsx";

const REFRESH_MS = 1000;
const TRACK_LIMIT = 600;
const SIM_ID = "ORBITWATCH-1";
const COLORS = ["#ff4d4d", "#4da3ff", "#43d17a", "#ffb020", "#c77dff", "#00d1d1", "#ff7ab8", "#b5e61d"];

function Row({ label, value }) {
  return (
    <div className="row">
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}

export default function App() {
  const [tracks, setTracks] = useState({});
  const [sats, setSats] = useState([]);
  const [selected, setSelected] = useState(SIM_ID);
  const [latest, setLatest] = useState(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(null);

  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [tr, sa, la, st] = await Promise.all([
        fetch("/api/tracks"),
        fetch("/api/satellites"),
        fetch(`/api/telemetry/latest?sat=${encodeURIComponent(selected)}`),
        fetch("/api/stats"),
      ]);
      if (tr.ok) setTracks(await tr.json());
      if (sa.ok) setSats(await sa.json());
      setLatest(la.ok ? await la.json() : null);
      if (st.ok) setStats(await st.json());
      setError(null);
    } catch {
      setError("No connection to API");
    }
  }, [selected]);

  useEffect(() => {
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [load]);

  const doSearch = async () => {
    const q = query.trim();
    if (q.length < 2) return;
    setSearching(true);
    setSearchError(null);
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Error ${res.status}`);
      }
      setResults(await res.json());
    } catch (e) {
      setSearchError(e.message);
      setResults(null);
    } finally {
      setSearching(false);
    }
  };

  const track = async (noradId) => {
    setBusy(true);
    setSearchError(null);
    try {
      const res = await fetch("/api/track", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ norad_id: noradId }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setSearchError(body.detail || `Error ${res.status}`);
      } else {
        setSelected(String(noradId));
        setResults(null);
        setQuery("");
      }
    } finally {
      setBusy(false);
    }
  };

  const untrack = async (satId) => {
    await fetch(`/api/track/${satId}`, { method: "DELETE" });
    if (selected === satId) setSelected(SIM_ID);
    load();
  };

  const colors = Object.fromEntries(sats.map((s, i) => [s.sat_id, COLORS[i % COLORS.length]]));

  return (
    <div className="layout">
      <aside className="panel">
        <h1>🛰 OrbitWatch</h1>
        {error && <div className="error">{error}</div>}

        <h3>Find a satellite</h3>
        <div className="search">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && doSearch()}
            placeholder="Name or NORAD ID"
          />
          <button onClick={doSearch} disabled={searching}>
            {searching ? "..." : "Search"}
          </button>
        </div>
        {searchError && <div className="error">{searchError}</div>}
        {results &&
          (results.length === 0 ? (
            <div className="small">Nothing found</div>
          ) : (
            <div className="list">
              {results.map((r) => {
                const already = sats.some((s) => s.sat_id === String(r.norad_id));
                return (
                  <div className="item" key={r.norad_id}>
                    <span className="name">
                      {r.name} <span className="small">#{r.norad_id}</span>
                    </span>
                    <button disabled={already || busy} onClick={() => track(r.norad_id)}>
                      {already ? "✓" : "Track"}
                    </button>
                  </div>
                );
              })}
            </div>
          ))}

        <h3>Tracked satellites</h3>
        <div className="list">
          {sats.map((s) => (
            <div
              key={s.sat_id}
              className={`item ${s.sat_id === selected ? "active" : ""}`}
              onClick={() => setSelected(s.sat_id)}
            >
              <span className="dot" style={{ background: colors[s.sat_id] }} />
              <span className="name">{s.name}</span>
              {s.kind === "real" && (
                <button
                  className="x"
                  onClick={(e) => {
                    e.stopPropagation();
                    untrack(s.sat_id);
                  }}
                >
                  ×
                </button>
              )}
            </div>
          ))}
        </div>

        {latest ? (
          <>
            <h2 className="satname">{latest.sat_name}</h2>
            {latest.obc && (
              <div className={`badge ${latest.obc.system_mode === "SAFE" ? "safe" : "ok"}`}>
                {latest.obc.system_mode}
              </div>
            )}

            <h3>Position</h3>
            <Row label="Latitude" value={`${latest.position.lat}°`} />
            <Row label="Longitude" value={`${latest.position.lon}°`} />
            <Row label="Altitude" value={`${latest.position.alt_km} km`} />
            <Row label="Illumination" value={latest.eclipse ? "🌑 Eclipse" : "☀️ Sunlit"} />

            {latest.orbit && (
              <>
                <h3>Orbit (computed from TLE)</h3>
                <Row label="Speed" value={`${latest.orbit.speed_kms} km/s`} />
                <Row label="Period" value={`${latest.orbit.period_min} min`} />
                <Row label="Apogee" value={`${latest.orbit.apogee_km} km`} />
                <Row label="Perigee" value={`${latest.orbit.perigee_km} km`} />
                <Row label="Inclination" value={`${latest.orbit.inclination_deg}°`} />
                <div className="small">Elements epoch: {latest.orbit.elements_epoch}</div>
              </>
            )}

            {latest.eps && (
              <>
                <h3>Power (EPS)</h3>
                <Row label="Charge" value={`${latest.eps.battery_soc_pct} %`} />
                <Row label="Battery" value={`${latest.eps.battery_voltage_v} V`} />
                <Row label="Battery current" value={`${latest.eps.battery_current_ma} mA`} />
                <Row label="Battery temp" value={`${latest.eps.battery_temp_c} °C`} />
                <Row label="Solar panels" value={`${latest.eps.solar_voltage_v} V`} />

                <h3>Computer (OBC)</h3>
                <Row label="CPU temp" value={`${latest.obc.cpu_temp_c} °C`} />
                <Row label="Uptime" value={`${latest.obc.uptime_sec} s`} />

                <h3>Communications</h3>
                <Row label="RSSI" value={`${latest.comms.rssi_dbm} dBm`} />
                <Row label="TX power" value={`${latest.comms.tx_power_dbm} dBm`} />
              </>
            )}

            <div className="footer">Packet #{latest.packet_seq}</div>
          </>
        ) : (
          <p>Waiting for telemetry...</p>
        )}

        {stats && (
          <>
            <h3>System</h3>
            <Row label="Redis queue" value={`${stats.queue_length} msgs`} />
            <Row label="Saved in DB" value={`${stats.db_records} records`} />
          </>
        )}
      </aside>

      <main className="map">
        <SatelliteMap
          sats={sats}
          tracks={tracks}
          colors={colors}
          selected={selected}
          onSelect={setSelected}
        />
      </main>
    </div>
  );
}