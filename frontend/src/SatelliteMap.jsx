import { Fragment, useEffect } from "react";
import {
  MapContainer,
  TileLayer,
  Polyline,
  Marker,
  Tooltip,
  useMap,
} from "react-leaflet";
import L from "leaflet";

const WORLD = [[-85.05, -180], [85.05, 180]];
const SATELLITE_ICON = new L.Icon({
  iconUrl: "/IconProbe1.png",
  iconSize: [48, 50],
  iconAnchor: [24, 25],
});
const SATELLITE_ICON_SELECTED = new L.Icon({
  iconUrl: "/IconProbe1.png",
  iconSize: [64, 66],
  iconAnchor: [32, 33],
});
const ECLIPSE_ICON = new L.Icon({
  iconUrl: "/IconProbe2.png",
  iconSize: [50, 50],
  iconAnchor: [25, 25],
});
const ECLIPSE_ICON_SELECTED = new L.Icon({
  iconUrl: "/IconProbe2.png",
  iconSize: [66, 66],
  iconAnchor: [33, 33],
});
const STATION_ICON = new L.Icon({
  iconUrl: "/IconStation1.png",
  iconSize: [48, 50],
  iconAnchor: [24, 25],
});
const STATION_ICON_SELECTED = new L.Icon({
  iconUrl: "/IconStation1.png",
  iconSize: [64, 66],
  iconAnchor: [32, 33],
});
const STATION_ECLIPSE_ICON = new L.Icon({
  iconUrl: "/iconStation2.png",
  iconSize: [48, 50],
  iconAnchor: [24, 25],
});
const STATION_ECLIPSE_ICON_SELECTED = new L.Icon({
  iconUrl: "/iconStation2.png",
  iconSize: [64, 66],
  iconAnchor: [32, 33],
});

function FitWorld() {
  const map = useMap();
  useEffect(() => {
    const fit = () => {
      map.invalidateSize();
      const zoom = map.getBoundsZoom(WORLD, true);
      map.setMinZoom(zoom);
      map.setView([20, 0], zoom, { animate: false });
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [map]);
  return null;
}

// Splits the track into separate lines where the satellite crosses the 180° meridian
// or where there is a time gap (e.g. the worker was restarted), so no fake straight lines appear.
function splitSegments(track) {
  const times = track.map((t) => new Date(t.ts).getTime());

  const diffs = [];
  for (let i = 1; i < times.length; i++) diffs.push(times[i] - times[i - 1]);
  diffs.sort((a, b) => a - b);
  const median = diffs.length ? diffs[Math.floor(diffs.length / 2)] : 1000;
  const maxGap = Math.max(median * 5, 3000);

  const segments = [];
  let current = [];
  for (let i = 0; i < track.length; i++) {
    if (current.length > 0) {
      const prev = track[i - 1];
      const wrapped = Math.abs(track[i].lon - prev.lon) > 180;
      const gap = times[i] - times[i - 1] > maxGap;
      if (wrapped || gap) {
        segments.push(current);
        current = [];
      }
    }
    current.push([track[i].lat, track[i].lon]);
  }
  if (current.length > 0) segments.push(current);
  return segments;
}

export default function SatelliteMap({ sats, tracks, colors, selected, onSelect }) {
  return (
    <MapContainer
      center={[20, 0]}
      zoom={2}
      zoomSnap={0.1}
      maxBounds={WORLD}
      maxBoundsViscosity={1.0}
      style={{ height: "100%", width: "100%" }}
    >
      <FitWorld />
      <TileLayer
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution="&copy; OpenStreetMap contributors"
        noWrap={true}
      />

      {sats.map((s) => {
        const track = tracks[s.sat_id] || [];
        if (track.length === 0) return null;
        const color = colors[s.sat_id];
        const isSel = s.sat_id === selected;
        const segments = splitSegments(track);
        const last = track[track.length - 1];
        const isStation = s.sat_id === "25544";
        const customIcon = isStation
          ? last.eclipse
            ? (isSel ? STATION_ECLIPSE_ICON_SELECTED : STATION_ECLIPSE_ICON)
            : (isSel ? STATION_ICON_SELECTED : STATION_ICON)
          : last.eclipse
            ? (isSel ? ECLIPSE_ICON_SELECTED : ECLIPSE_ICON)
            : (isSel ? SATELLITE_ICON_SELECTED : SATELLITE_ICON);

        return (
          <Fragment key={s.sat_id}>
            {segments.map((seg, i) => (
              <Polyline
                key={i}
                positions={seg}
                pathOptions={{ color, weight: isSel ? 3 : 1.5, opacity: isSel ? 1 : 0.6 }}
              />
            ))}
            <Marker
              position={[last.lat, last.lon]}
              icon={customIcon}
              eventHandlers={{ click: () => onSelect(s.sat_id) }}
            >
              <Tooltip permanent={isSel} direction="top">
                {s.name}
              </Tooltip>
            </Marker>
          </Fragment>
        );
      })}
    </MapContainer>
  );
}