"use client";

import { useEffect, useRef } from "react";

/**
 * The hero's background: a dotted globe that sways slowly around the Philippines, where the product starts, picked
 * out in a finer grid. Lights travel in and land on towns. It carries no words of its own, and it sits behind some, so
 * its dots get smaller there. They shrink and never fade: see-through yellow over black is brown.
 *
 * The coastlines are rough outlines drawn by hand for this page, enough to read as the continents in dots; they are
 * not survey data. Drawn on a canvas; it only animates while it is on screen, and with reduced motion it draws one
 * still frame.
 */

type Ring = [number, number][]; // [longitude, latitude]

const PHILIPPINES: Ring[] = [
  [[120.6, 18.5], [121.9, 18.4], [122.3, 17.3], [122.2, 16.2], [121.6, 15.7], [121.7, 14.7], [122.6, 14.2], [123.9, 13.8], [124.1, 12.6], [123.3, 13.0], [122.6, 13.6], [121.7, 13.9], [121.0, 13.7], [120.6, 14.2], [120.9, 14.6], [120.5, 14.8], [120.1, 15.0], [119.8, 16.2], [120.3, 16.6], [120.4, 17.5]], // Luzon
  [[120.3, 13.4], [121.1, 13.5], [121.5, 12.8], [121.2, 12.2], [120.8, 12.5]], // Mindoro
  [[117.2, 8.4], [117.9, 9.0], [118.7, 9.9], [119.5, 10.6], [119.7, 11.4], [119.3, 11.3], [118.9, 10.4], [118.0, 9.6], [117.3, 8.8]], // Palawan
  [[121.9, 11.9], [123.1, 11.5], [123.0, 10.9], [122.6, 10.4], [122.0, 10.4], [121.9, 11.0]], // Panay
  [[122.4, 9.9], [123.0, 10.9], [123.5, 10.9], [123.3, 9.3], [123.0, 9.0], [122.6, 9.4]], // Negros
  [[123.3, 9.5], [123.6, 9.5], [124.05, 11.2], [123.9, 11.2]], // Cebu
  [[123.8, 9.6], [124.6, 9.7], [124.5, 10.1], [123.9, 10.1]], // Bohol
  [[124.3, 10.1], [125.0, 10.0], [125.1, 11.0], [124.6, 11.5], [124.3, 11.2], [124.7, 10.7]], // Leyte
  [[124.3, 12.5], [125.3, 12.5], [125.7, 11.2], [125.0, 11.1], [124.9, 11.8]], // Samar
  [[123.2, 12.5], [123.9, 12.3], [124.0, 11.9], [123.4, 12.0]], // Masbate
  [[121.9, 6.9], [122.2, 7.8], [123.3, 8.6], [123.8, 8.0], [124.7, 8.9], [125.5, 9.8], [126.3, 9.0], [126.6, 7.3], [126.2, 6.3], [125.7, 6.9], [125.4, 5.6], [124.2, 6.2], [124.2, 7.3], [123.5, 7.6], [122.8, 7.3]], // Mindanao
];

// The rest of the world, coarser: continents and the larger islands.
const WORLD: Ring[] = [
  [[-168, 66], [-156, 71], [-141, 70], [-125, 70], [-110, 68], [-95, 72], [-82, 70], [-78, 62], [-65, 60], [-56, 52], [-66, 45], [-70, 42], [-75, 36], [-81, 31], [-80, 25], [-84, 30], [-90, 30], [-97, 28], [-97, 22], [-91, 19], [-87, 21], [-88, 16], [-84, 15], [-83, 10], [-79, 9], [-78, 7], [-83, 8], [-86, 12], [-92, 15], [-96, 16], [-105, 20], [-110, 24], [-113, 30], [-117, 33], [-124, 40], [-124, 48], [-130, 55], [-140, 60], [-152, 59], [-165, 62]], // North America
  [[-73, 78], [-60, 82], [-30, 83], [-18, 76], [-25, 70], [-40, 65], [-45, 60], [-52, 65], [-55, 70]], // Greenland
  [[-80, 9], [-72, 12], [-62, 10], [-52, 5], [-50, 0], [-44, -2], [-35, -6], [-39, -14], [-41, -22], [-48, -27], [-54, -34], [-58, -38], [-65, -41], [-67, -46], [-69, -52], [-74, -52], [-73, -42], [-71, -30], [-70, -18], [-76, -14], [-81, -5], [-80, 0], [-77, 4]], // South America
  [[-9, 37], [-9, 43], [-1, 44], [-4, 48], [2, 51], [8, 54], [9, 57], [5, 59], [6, 62], [14, 68], [25, 71], [40, 68], [44, 66], [60, 69], [60, 55], [50, 46], [40, 47], [38, 41], [28, 41], [26, 36], [22, 37], [19, 42], [13, 45], [16, 41], [15, 38], [12, 42], [9, 44], [3, 43], [0, 39], [-5, 36]], // Europe
  [[-6, 50], [1, 51], [0, 54], [-2, 58], [-6, 58], [-5, 54], [-10, 52]], // Britain and Ireland
  [[-17, 15], [-16, 21], [-10, 29], [-5, 35], [10, 37], [11, 33], [20, 32], [31, 31], [35, 24], [43, 12], [51, 11], [47, 2], [40, -5], [40, -15], [35, -24], [32, -29], [27, -34], [19, -35], [15, -27], [12, -17], [13, -8], [9, -1], [9, 4], [-4, 5], [-8, 4], [-13, 8]], // Africa
  [[44, -25], [47, -25], [50, -16], [49, -12], [44, -17]], // Madagascar
  [[60, 69], [75, 73], [100, 77], [113, 74], [140, 73], [160, 70], [180, 68], [178, 62], [163, 60], [156, 51], [142, 54], [135, 44], [130, 42], [127, 39], [129, 35], [126, 34], [122, 39], [118, 38], [122, 31], [120, 27], [117, 23.5], [113, 22.5], [110, 21], [107, 20], [106, 18], [108.5, 15.5], [109.3, 12.5], [107, 10.5], [105, 8.6], [100.5, 13], [99.5, 10], [103, 2], [101, 3], [98, 8], [98, 16], [94, 16], [92, 21], [88, 22], [86, 20], [80, 15], [80, 10], [77, 8], [73, 16], [72, 21], [67, 24], [61, 25], [57, 26], [52, 28], [48, 30], [51, 24], [56, 24], [59, 22], [55, 17], [45, 13], [43, 13], [39, 21], [35, 28], [36, 36], [28, 41], [38, 41], [40, 47], [50, 46], [60, 55]], // Asia
  [[130, 31], [131, 34], [136, 34], [140, 35], [142, 39], [141, 42], [145, 44], [142, 45], [140, 42], [139, 38], [136, 37], [132, 35.5]], // Japan
  [[120.1, 23.0], [121.0, 25.2], [121.9, 25.0], [121.5, 23.0], [120.8, 22.0]], // Taiwan
  [[109.0, 1.5], [111.0, 1.8], [113.0, 3.2], [115.0, 5.0], [116.8, 7.0], [118.5, 5.5], [117.8, 3.5], [118.0, 1.0], [116.5, -1.5], [116.0, -3.8], [114.5, -3.5], [112.0, -3.3], [110.2, -1.8], [109.2, 0.0]], // Borneo
  [[119.5, -0.5], [120.8, 1.2], [124.8, 1.5], [121.5, 0.3], [123.2, -1.0], [121.6, -2.0], [122.6, -4.5], [120.4, -5.6], [119.5, -3.5]], // Sulawesi
  [[95, 5.5], [98, 4], [104, -3], [106, -6], [104, -6], [100, -2], [97, 2]], // Sumatra
  [[105, -6.5], [114, -7], [114.5, -8.5], [106, -7.5]], // Java
  [[131, -1], [141, -2.5], [147, -6], [150, -10], [143, -9], [138, -8], [132, -4]], // New Guinea
  [[114, -22], [122, -17], [129, -15], [131, -12], [136, -12], [137, -16], [142, -11], [146, -19], [153, -26], [151, -34], [147, -38], [140, -38], [135, -35], [129, -32], [123, -34], [115, -34]], // Australia
];

// Where the lights land, [longitude, latitude]: decoration, not real activity.
const TOWNS = [[120.69, 15.03], [139.69, 35.68], [123.89, 10.32], [106.7, 10.78], [125.61, 7.07], [101.69, 3.14],
  [120.81, 14.84], [126.98, 37.57], [106.83, -6.2], [121.56, 25.04]];

const RAD = Math.PI / 180;
const HOME_LON = 122; // the Philippines
const SWAY = 7; // degrees either side of home, so the islands never leave
const SWAY_SECONDS = 80; // there and back
const TILT = -12; // the view's centre, just south of the equator: the dome shows the tropics up to the far north
const FLIGHT_MS = 1500;
const HOLD_MS = 4200;
const EVERY_MS = 3200;

function inRing(lon: number, lat: number, ring: Ring): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > lat !== yj > lat && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

interface Dot { x: number; y: number; z: number; kind: 0 | 1 | 2 } // unit sphere; 0 sea, 1 land, 2 the Philippines

function unit(lon: number, lat: number) {
  const l = lon * RAD, p = lat * RAD;
  return { x: Math.cos(p) * Math.sin(l), y: Math.sin(p), z: Math.cos(p) * Math.cos(l) };
}

function buildDots(): Dot[] {
  const dots: Dot[] = [];
  // The sea: an even grid across the visible side of the world.
  for (let lat = -14; lat <= 86; lat += 1.5) {
    const step = 1.5 / Math.max(0.2, Math.cos(lat * RAD));
    for (let lon = -180; lon < 180; lon += step) {
      if (PHILIPPINES.some((r) => inRing(lon, lat, r))) continue; // drawn finer below
      dots.push({ ...unit(lon, lat), kind: WORLD.some((r) => inRing(lon, lat, r)) ? 1 : 0 });
    }
  }
  // The Philippines: a much finer grid, so the islands read.
  // Rows are spaced wider than columns: this far from the view's centre the globe squeezes north-south, and an
  // even grid in degrees would close up into vertical streaks.
  for (let lat = 4.8; lat <= 19; lat += 0.5) {
    for (let lon = 116.6; lon <= 127; lon += 0.42) {
      if (PHILIPPINES.some((r) => inRing(lon, lat, r))) dots.push({ ...unit(lon, lat), kind: 2 });
    }
  }
  return dots;
}

interface Flight { town: number; start: number; from: { x: number; y: number } }

export function LandingGlobe() {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const host = wrap.current, cv = canvas.current;
    const ctx = cv?.getContext("2d");
    if (!host || !cv || !ctx) return;

    const dots = buildDots();
    const towns = TOWNS.map(([lon, lat]) => unit(lon, lat));
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0, height = 0, radius = 0, cx = 0, cy = 0;
    let frame = 0, visible = false, next = 0, turn = 0, lastLon = HOME_LON * RAD;
    const began = performance.now();
    let flights: Flight[] = [];
    const landed = new Map<number, number>(); // town -> time it landed

    function size() {
      const rect = host!.getBoundingClientRect();
      const ratio = Math.min(2, window.devicePixelRatio || 1);
      width = rect.width; height = rect.height;
      cv!.width = Math.round(width * ratio); cv!.height = Math.round(height * ratio);
      ctx!.setTransform(ratio, 0, 0, ratio, 0, 0);
      // A dome on the box's lower edge. The islands fall where there are no words: between the text and the phone on
      // a wide screen, to the right of the headline on a small one.
      const wide = width >= 1024;
      radius = wide ? height * 0.9 : Math.min(width * 1.15, height * 1.25);
      cx = width * (wide ? 0.61 : 0.8); cy = height;
    }

    function project(p: { x: number; y: number; z: number }, lon0: number) {
      const cl = Math.cos(lon0), sl = Math.sin(lon0), cp = Math.cos(TILT * RAD), sp = Math.sin(TILT * RAD);
      const x1 = p.x * cl - p.z * sl, z1 = p.x * sl + p.z * cl; // turn about the axis
      const y2 = p.y * cp - z1 * sp, z2 = p.y * sp + z1 * cp; // tilt toward the viewer
      return { x: cx + x1 * radius, y: cy - y2 * radius, depth: z2 };
    }

    function draw(now: number) {
      const lon0 = (HOME_LON - (still ? 0 : SWAY * Math.sin(((now - began) / 1000 / SWAY_SECONDS) * Math.PI * 2))) * RAD;
      lastLon = lon0;
      ctx!.clearRect(0, 0, width, height);
      const wide = width >= 1024;
      const clamp = (v: number) => Math.max(0, Math.min(1, v));

      // The glow of the lit side.
      const glow = ctx!.createRadialGradient(cx, cy - radius * 0.86, radius * 0.05, cx, cy - radius * 0.5, radius * 0.72);
      glow.addColorStop(0, `rgba(255, 255, 255, ${wide ? 0.13 : 0.06})`);
      glow.addColorStop(1, "rgba(255, 255, 255, 0)");
      ctx!.fillStyle = glow;
      ctx!.beginPath(); ctx!.arc(cx, cy, radius, 0, Math.PI * 2); ctx!.fill();

      const land = Math.max(1.6, Math.min(2.8, radius * 0.42 * RAD * 0.5)); // half the gap between island dots
      for (const dot of dots) {
        const p = project(dot, lon0);
        if (p.depth <= 0.04 || p.y > height + 4 || p.x < -4 || p.x > width + 4) continue;
        // How lit a dot is: less toward the limb, the section's edges and the words.
        const words = wide ? 0.3 + 0.7 * clamp((p.x / width - 0.42) / 0.2) : 0.4;
        const lit = Math.min(1, p.depth * 2.2) * clamp((height - p.y) / 130) * clamp(p.y / 60) * words;
        if (dot.kind === 2) { if (p.y > height - 60) continue; ctx!.fillStyle = "#f7cf6a"; ctx!.fillRect(p.x - land / 2, p.y - land / 2, land, land); }
        else if (dot.kind === 1) { const s = 3 * lit; if (s < 0.7) continue; ctx!.fillStyle = "#f1b93b"; ctx!.fillRect(p.x - s / 2, p.y - s / 2, s, s); }
        else { ctx!.fillStyle = `rgba(255, 255, 255, ${0.28 * lit})`; ctx!.fillRect(p.x - 0.8, p.y - 0.8, 1.6, 1.6); }
      }

      for (const [town, at] of landed) {
        const age = now - at;
        if (age > HOLD_MS) { landed.delete(town); continue; }
        const p = project(towns[town], lon0);
        // The ping where it landed.
        const ring = Math.min(1, age / 900);
        ctx!.strokeStyle = `rgba(255, 255, 255, ${0.7 * (1 - ring)})`; ctx!.lineWidth = 1.5;
        ctx!.beginPath(); ctx!.arc(p.x, p.y, 4 + ring * 18, 0, Math.PI * 2); ctx!.stroke();
        ctx!.fillStyle = "#f1b93b"; ctx!.beginPath(); ctx!.arc(p.x, p.y, 3.2, 0, Math.PI * 2); ctx!.fill();
      }

      for (const flight of flights) {
        const t = Math.min(1, (now - flight.start) / FLIGHT_MS);
        const to = project(towns[flight.town], lon0);
        const eased = 1 - Math.pow(1 - t, 3);
        // A comet along a curve that arrives from above, with its tail fading behind it.
        const bend = { x: (flight.from.x + to.x) / 2 + (to.x - flight.from.x) * 0.25, y: Math.min(flight.from.y, to.y) - 70 };
        const at = (u: number) => ({
          x: (1 - u) * (1 - u) * flight.from.x + 2 * (1 - u) * u * bend.x + u * u * to.x,
          y: (1 - u) * (1 - u) * flight.from.y + 2 * (1 - u) * u * bend.y + u * u * to.y,
        });
        const tail = Math.max(0, eased - 0.42);
        ctx!.lineWidth = 1.6; ctx!.lineCap = "round";
        for (let i = 0; i < 18; i++) {
          const a = at(tail + ((eased - tail) * i) / 18), b = at(tail + ((eased - tail) * (i + 1)) / 18);
          ctx!.strokeStyle = `rgba(255, 255, 255, ${(i / 18) * 0.9 * (1 - Math.max(0, t - 0.9) * 10)})`;
          ctx!.beginPath(); ctx!.moveTo(a.x, a.y); ctx!.lineTo(b.x, b.y); ctx!.stroke();
        }
        if (t >= 1) landed.set(flight.town, now);
      }
      flights = flights.filter((f) => now - f.start < FLIGHT_MS);
    }

    function launch(now: number) {
      // Towns in turn, taking the next one in view and skipping any still lit.
      for (let tries = 0; tries < TOWNS.length; tries++) {
        const town = turn++ % TOWNS.length;
        if (landed.has(town) || flights.some((f) => f.town === town)) continue;
        const p = project(towns[town], lastLon);
        if (p.depth < 0.3 || p.x < 40 || p.x > width - 40 || p.y < 30 || p.y > height - 70) continue;
        flights.push({ town, start: now, from: { x: p.x + (p.x > width / 2 ? -1 : 1) * width * 0.22, y: -20 } });
        return;
      }
    }

    function tick(now: number) {
      if (!visible) return;
      if (now >= next && landed.size + flights.length < (width < 640 ? 1 : 3)) { launch(now); next = now + EVERY_MS; }
      draw(now);
      frame = requestAnimationFrame(tick);
    }

    size();
    const resize = new ResizeObserver(() => { size(); draw(performance.now()); });
    resize.observe(host);
    if (still) return () => resize.disconnect();
    const watch = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      cancelAnimationFrame(frame);
      if (visible) { next = performance.now() + 500; frame = requestAnimationFrame(tick); }
    }, { threshold: 0.1 });
    watch.observe(host);
    return () => { cancelAnimationFrame(frame); resize.disconnect(); watch.disconnect(); };
  }, []);

  return (
    <div ref={wrap} aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[22.5rem] lg:h-full">
      <canvas ref={canvas} className="absolute inset-0 size-full" />
    </div>
  );
}
