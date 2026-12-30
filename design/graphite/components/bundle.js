/* @ds-bundle: {"format":4,"namespace":"Jarvis","components":[{"name":"Icon"},{"name":"Sphere"},{"name":"StatusChip"},{"name":"SoundBars"},{"name":"Hud"},{"name":"MiniOrb"},{"name":"Button"},{"name":"CompactButton"},{"name":"IconButton"},{"name":"Input"},{"name":"Select"},{"name":"Tabs"},{"name":"Menu"},{"name":"Composer"},{"name":"ControlMode"},{"name":"Header"},{"name":"Footer"},{"name":"Panel"},{"name":"ConnectionTag"},{"name":"Card"},{"name":"Badge"},{"name":"SectionHeader"},{"name":"EmptyState"},{"name":"Spinner"},{"name":"Toast"},{"name":"SettingsSection"},{"name":"Gauge"},{"name":"TrendChart"},{"name":"DetailRows"},{"name":"ChatTurn"},{"name":"ActivityList"},{"name":"ConsoleLog"},{"name":"ConfirmBanner"},{"name":"CommandPalette"},{"name":"FileDrop"}]} */
var Jarvis = (() => {
  var K = Object.defineProperty;
  var bt = Object.getOwnPropertyDescriptor;
  var yt = Object.getOwnPropertyNames;
  var xt = Object.prototype.hasOwnProperty;
  var Ct = (e, t) => {
      for (var o in t) K(e, o, { get: t[o], enumerable: !0 });
    },
    wt = (e, t, o, r) => {
      if ((t && typeof t == "object") || typeof t == "function")
        for (let l of yt(t)) !xt.call(e, l) && l !== o && K(e, l, { get: () => t[l], enumerable: !(r = bt(t, l)) || r.enumerable });
      return e;
    };
  var jt = (e) => wt(K({}, "__esModule", { value: !0 }), e);
  var ae = {};
  Ct(ae, {
    ActivityList: () => te,
    Badge: () => Bt,
    Button: () => Mt,
    Card: () => Zt,
    ChatTurn: () => _t,
    CommandPalette: () => re,
    CompactButton: () => Rt,
    Composer: () => $t,
    ControlMode: () => ControlMode,
    ConfirmBanner: () => oe,
    ConnectionTag: () => Wt,
    ConsoleLog: () => ee,
    DetailRows: () => Ut,
    EmptyState: () => qt,
    FileDrop: () => ne,
    Footer: () => Ht,
    Gauge: () => Gt,
    Header: () => Et,
    Hud: () => Vt,
    Icon: () => A,
    IconButton: () => $,
    Input: () => Tt,
    Menu: () => Ot,
    MiniOrb: () => It,
    Panel: () => Pt,
    SectionHeader: () => Yt,
    Select: () => Lt,
    SettingRow: () => Xt,
    SettingsSection: () => Jt,
    SoundBars: () => gt,
    Sphere: () => At,
    Spinner: () => zt,
    StatusChip: () => vt,
    Tabs: () => Dt,
    Toast: () => Ft,
    TrendChart: () => Kt,
  });
  var O = Math.PI * 2,
    L = (e) => ((e = e.trim()), e.length === 4 && (e = "#" + [...e.slice(1)].map((t) => t + t).join("")), [1, 3, 5].map((t) => parseInt(e.slice(t, t + 2), 16)));
  /* ---- The sphere: a geodesic shell of glass round a core of light ---- */
  var SPHERE = (() => {
    // Splits every face of an icosahedron into n*n triangles and pushes the points onto the unit sphere.
    let geodesic = (n) => {
      let g = (1 + Math.sqrt(5)) / 2,
        v = [[-1, g, 0], [1, g, 0], [-1, -g, 0], [1, -g, 0], [0, -1, g], [0, 1, g], [0, -1, -g], [0, 1, -g], [g, 0, -1], [g, 0, 1], [-g, 0, -1], [-g, 0, 1]],
        f = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]],
        pts = [], seen = new Map(), edges = new Map();
      let add = (p) => {
        let l = Math.hypot(...p), q = p.map((x) => x / l), k = q.map((x) => Math.round(x * 1e4)).join();
        return seen.has(k) || seen.set(k, pts.push(q) - 1), seen.get(k);
      };
      for (let [a, b, c] of f) {
        let row = [];
        for (let i = 0; i <= n; i++) {
          row.push([]);
          for (let j = 0; j <= n - i; j++) row[i].push(add([0, 1, 2].map((d) => (v[a][d] * (n - i - j) + v[b][d] * i + v[c][d] * j) / n)));
        }
        let link = (p, q) => edges.set(Math.min(p, q) + "," + Math.max(p, q), [p, q]);
        for (let i = 0; i < n; i++) for (let j = 0; j < n - i; j++) link(row[i][j], row[i + 1][j]), link(row[i][j], row[i][j + 1]), link(row[i + 1][j], row[i][j + 1]);
      }
      return { pts, edges: [...edges.values()] };
    };
    let noise = (i, k) => { let s = Math.sin(i * k + 1.7) * 43758.5453; return s - Math.floor(s); };
    return {
      shell: geodesic(4), // 162 nodes, 480 wires
      inner: geodesic(3), // 92 nodes, 270 wires
      dust: Array.from({ length: 34 }, (_, i) => [noise(i, 12.99) * O, 1.04 + noise(i, 78.23) * 0.5, 0.7 + noise(i, 31.7) * 1.1, noise(i, 5.13)]),
    };
  })();
  var W = { listening: "LISTENING", thinking: "THINKING", speaking: "SPEAKING", muted: "MICROPHONE MUTED" };
  var ORBITS = [[-9, 1.34, 0.4, "wire", 158], [-52, 1.24, 0.6, "wire", 24], [40, 1.2, 0.52, "amber", 312]];
  var P = class {
    constructor(t = 2.4) {
      this.t = t; this.rot = 0.31; this.amp = 0; this.live = 0; this.tilt = [0, 0]; this.aim = [0, 0];
    }
    step(dt, state, level) {
      dt = Math.min(0.1, dt);
      this.live = Math.max(this.live * 0.86, level);
      this.amp += (this.live - this.amp) * 0.45;
      let k = 1 - Math.exp(-dt * 7);
      this.tilt = this.tilt.map((c, n) => c + (this.aim[n] - c) * k);
      this.t += dt;
      this.rot += dt * (0.12 + (state === "thinking" ? 0.6 : 0) + (state === "speaking" ? 0.28 : 0));
    }
    project(pts, cx, cy, r, rot, tip) {
      let a = Math.cos(rot), b = Math.sin(rot), c = Math.cos(tip), d = Math.sin(tip);
      return pts.map(([x, y, z]) => {
        let X = x * a + z * b, Z = z * a - x * b, Y = y * c - Z * d, D = y * d + Z * c, f = 4.2 / (4.2 - D);
        return [cx + X * r * f, cy + Y * r * f, D];
      });
    }
    // cx, cy: centre; r: radius of the shell. Everything stays inside 1.5 r.
    draw(c, cx, cy, r, state, pal) {
      let muted = state === "muted", thinking = state === "thinking", speaking = state === "speaking", T = this.t, amp = muted ? 0 : this.amp;
      let wire = L(muted ? pal.mutedC : speaking ? pal.white : pal.wire), warm = L(pal.warm), ice = L(pal.pri), white = L(pal.white);
      let paper = pal.light ? [255, 255, 255] : [255, 253, 248], core = thinking ? ice : warm;
      let col = (rgb, a) => `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
      let line = (x, y, u, v) => { c.beginPath(); c.moveTo(x, y); c.lineTo(u, v); c.stroke(); };
      let dot = (x, y, s) => { c.beginPath(); c.arc(x, y, s, 0, O); c.fill(); };
      let glow = (x, y, s, rgb, a) => {
        let g = c.createRadialGradient(x, y, 0, x, y, s);
        g.addColorStop(0, col(rgb, a)); g.addColorStop(0.35, col(rgb, a * 0.32)); g.addColorStop(1, col(rgb, 0));
        c.fillStyle = g; dot(x, y, s);
      };
      c.lineCap = "butt"; c.setLineDash([]);
      let R = r * (muted ? 0.9 : thinking ? 0.93 : 1 + 0.03 * amp), tip = 0.22 + this.tilt[1], rot = this.rot + this.tilt[0];
      if (!muted) glow(cx, cy, r * 1.5, L(pal.pri), pal.light ? 0.14 : 0.34);

      // 1. What lies behind: orbits, dust
      if (!muted && !thinking && !speaking) {
        c.lineWidth = 1;
        for (let [deg, rx, ry, key, at] of ORBITS) {
          let rgb = L(pal[key]), a = T * 0.22 + (at * Math.PI) / 180, ca = Math.cos(T_(deg)), sa = Math.sin(T_(deg));
          for (let i = 0; i < 48; i++) { // brightest just behind the satellite
            c.strokeStyle = col(rgb, 0.1 + 0.55 * Math.pow(1 - i / 48, 1.6));
            c.beginPath(); c.ellipse(cx, cy, r * rx, r * ry, T_(deg), a - ((i + 1.15) / 48) * O, a - (i / 48) * O); c.stroke();
          }
          let X = Math.cos(a) * r * rx, Y = Math.sin(a) * r * ry, x = cx + X * ca - Y * sa, y = cy + X * sa + Y * ca;
          glow(x, y, r * 0.075, rgb, 0.75); c.fillStyle = col(pal.light ? rgb : white, 1); dot(x, y, Math.max(1.6, r * 0.013));
        }
        for (let [a, d, s, k] of SPHERE.dust) {
          let b = a + T * 0.02 * (k - 0.5);
          c.fillStyle = col(k > 0.72 ? warm : wire, 0.25 + 0.5 * k); dot(cx + Math.cos(b) * d * r, cy + Math.sin(b) * d * r * 0.86, s * 0.8);
        }
      }

      // 2. The inner shell and the light in it
      let A = this.project(SPHERE.inner.pts, cx, cy, R * 0.55, -rot * 1.4, -tip);
      let web = (P2, E2, lo, hi, a) => {
        let path = new Path2D();
        for (let [i, j] of E2) { let z = (P2[i][2] + P2[j][2]) / 2; if (z >= lo && z < hi) path.moveTo(P2[i][0], P2[i][1]), path.lineTo(P2[j][0], P2[j][1]); }
        c.strokeStyle = col(wire, a); c.stroke(path);
      };
      let S = this.project(SPHERE.shell.pts, cx, cy, R, rot, tip), dim = muted ? 0.55 : 1;
      c.lineWidth = Math.max(0.6, r * 0.005);
      web(S, SPHERE.shell.edges, -2, -0.35, 0.13 * dim); web(S, SPHERE.shell.edges, -0.35, 0.05, 0.24 * dim);
      c.fillStyle = col(wire, 0.32 * dim);
      for (let [x, y, z] of S) z < -0.05 && dot(x, y, Math.max(0.9, r * 0.0085));
      if (!muted) {
        let q = r * (speaking ? 0.7 + 0.2 * amp : 0.62 + 0.12 * amp), g = c.createRadialGradient(cx, cy, 0, cx, cy, q), hot = speaking ? 0.16 : 0.06;
        g.addColorStop(0, col(paper, 1)); g.addColorStop(hot, col(paper, 0.96)); g.addColorStop(hot + 0.13, col(core, 0.82)); g.addColorStop(0.5, col(core, 0.27)); g.addColorStop(1, col(core, 0));
        c.fillStyle = g; dot(cx, cy, q);
      }
      c.lineWidth = Math.max(0.5, r * 0.0036);
      web(A, SPHERE.inner.edges, -2, 0, 0.12 * dim); web(A, SPHERE.inner.edges, 0, 2, (thinking ? 0.6 : 0.42) * dim);
      c.fillStyle = col(wire, 0.55 * dim); for (let [x, y, z] of A) z > 0 && dot(x, y, Math.max(0.8, r * 0.0065));

      // 3. The front of the shell
      c.lineWidth = Math.max(0.8, r * 0.0068);
      web(S, SPHERE.shell.edges, 0.05, 0.55, (0.6 + 0.2 * amp) * dim); web(S, SPHERE.shell.edges, 0.55, 2, (0.82 + 0.18 * amp) * dim);
      for (let [x, y, z] of S) {
        if (z < -0.05) continue;
        let s = Math.max(1.3, r * (0.0115 + 0.009 * z));
        if (!muted) glow(x, y, s * 5, L(pal.pri), 0.62);
        c.fillStyle = col(muted ? wire : pal.light ? wire : white, 0.95 * (muted ? 0.75 : 1)); dot(x, y, s);
      }

      // 4. The ring that says which state it is, also in a still picture
      let ring = r * 1.2;
      if (muted) {
        c.strokeStyle = col(wire, 0.75); c.lineWidth = 1.6; c.setLineDash([11, 10]); c.beginPath(); c.arc(cx, cy, ring, 0, O); c.stroke(); c.setLineDash([]);
        c.strokeStyle = col(wire, 1); c.lineWidth = Math.max(3, r * 0.026); c.lineCap = "round"; line(cx - r * 0.34, cy, cx + r * 0.34, cy);
      } else if (thinking) {
        c.strokeStyle = col(ice, 0.3); c.lineWidth = 1; c.beginPath(); c.arc(cx, cy, ring, 0, O); c.stroke(); c.lineCap = "round";
        for (let i = 0; i < 3; i++) {
          let a = T * 1.2 + (i * O) / 3, e = a + T_(46);
          c.strokeStyle = col(ice, 0.95); c.lineWidth = Math.max(2.2, r * 0.018); c.beginPath(); c.arc(cx, cy, ring, a, e); c.stroke();
          let x = cx + Math.cos(e) * ring, y = cy + Math.sin(e) * ring; glow(x, y, r * 0.09, ice, 0.8); c.fillStyle = col(white, 1); dot(x, y, Math.max(2.4, r * 0.02));
        }
      } else if (speaking) {
        c.lineCap = "round"; c.lineWidth = Math.max(1.6, r * 0.013);
        for (let i = 0; i < 72; i++) {
          let a = (i / 72) * O, h = r * (0.025 + (0.04 + 0.12 * amp) * Math.abs(Math.sin(a * 3 + T * 3.4) * Math.cos(a * 5 - T * 2)));
          c.strokeStyle = col(i % 2 ? warm : white, 0.9); line(cx + Math.cos(a) * ring, cy + Math.sin(a) * ring, cx + Math.cos(a) * (ring + h), cy + Math.sin(a) * (ring + h));
        }
      }
      c.lineCap = "butt";
    }
    // The two graduated arcs that frame the sphere in the window. They never move.
    arcs(c, cx, cy, r, pal, room) {
      let rgb = L(pal.borderB), stroke = (a, w) => { c.strokeStyle = `rgba(${rgb},${a})`; c.lineWidth = w; };
      for (let side of [0, Math.PI]) {
        let arc = (k, half) => { c.beginPath(); c.arc(cx, cy, r * k, side - T_(half), side + T_(half)); c.stroke(); };
        stroke(0.95, 1.2); arc(1.74, 44); stroke(0.7, 1.2); arc(1.86, 31);
        for (let d = -43; d <= 43; d += 1.25) {
          let i = Math.round((d + 43) / 1.25), long = i % 8 === 2, a = side + T_(d), q = r * 1.665, w = r * (long ? 0.075 : 0.026);
          stroke(long ? 1 : 0.7, long ? 1.2 : 1); c.beginPath(); c.moveTo(cx + Math.cos(a) * q, cy + Math.sin(a) * q); c.lineTo(cx + Math.cos(a) * (q - w), cy + Math.sin(a) * (q - w)); c.stroke();
        }
        stroke(0.8, 1.2);
        for (let d of [-31, 31]) { let a = side + T_(d); c.beginPath(); c.moveTo(cx + Math.cos(a) * r * 1.86, cy + Math.sin(a) * r * 1.86); c.lineTo(cx + Math.cos(a) * r * 1.79, cy + Math.sin(a) * r * 1.79); c.stroke(); }
        let x = cx + Math.cos(side) * r * 1.86, e = cx + Math.cos(side) * Math.min(r * 2.02, room); c.beginPath(); c.moveTo(x, cy); c.lineTo(e, cy); c.stroke();
      }
    }
  };
  var T_ = (d) => (d * Math.PI) / 180;
  var U = {
    "wifi": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M2.5 9.2a14 14 0 0 1 19 0M5.6 12.6a9.4 9.4 0 0 1 12.8 0M8.8 15.9a4.8 4.8 0 0 1 6.4 0\"/><path d=\"M12 19.2h.01\" stroke-width=\"2.4\"/></g>"],
    "waveform": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M4 10v4M8 7.5v9M12 4.5v15M16 7.5v9M20 10v4\"/></g>"],
    "chip": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"6\" y=\"6\" width=\"12\" height=\"12\" rx=\"2.5\"/><circle cx=\"12\" cy=\"12\" r=\"2.4\"/><path d=\"M9.5 3v3m5-3v3m-5 12v3m5-3v3M3 9.5h3m-3 5h3m12-5h3m-3 5h3\"/></g>"],
    "cube": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m12 3 8 4.5v9L12 21l-8-4.5v-9Z\"/><path d=\"m4.3 7.7 7.7 4.4 7.7-4.4M12 12.1V21\"/></g>"],
    "bolt": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M13 3 5 13.5h6L10.5 21 19 10.5h-6Z\"/></g>"],
    "clock": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M12 7v5l3 2\"/></g>"],
    "list": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M9 6h11M9 12h11M9 18h11\"/><path d=\"M4.5 6h.01M4.5 12h.01M4.5 18h.01\" stroke-width=\"2.4\"/></g>"],
    "lock": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"5\" y=\"10.5\" width=\"14\" height=\"10\" rx=\"2\"/><path d=\"M8 10.5V7.5a4 4 0 0 1 8 0v3\"/></g>"],
    "plus": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M12 5v14M5 12h14\"/></g>"],
    "copy": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"8\" y=\"8\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2\"/></g>"],
    "view": ["0 0 24 24", "<g fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"3\" y=\"4.5\" width=\"18\" height=\"15\" rx=\"2.5\"/><path d=\"M8.5 4.5v15M15.5 4.5v15\"/></g>"],
    "send-solid": ["0 0 24 24", "<path d=\"M3.2 4.2 21.5 12 3.2 19.8 6 13.2 14 12 6 10.8Z\" fill=\"currentColor\" stroke=\"currentColor\" stroke-width=\"1\" stroke-linejoin=\"round\"/>"],
    agent: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M12 3v3m-5 2h10a2 2 0 0 1 2 2v8H5v-8a2 2 0 0 1 2-2Z"/><path d="M9 12h.01M15 12h.01M9 16h6M3 11v4m18-4v4"/> </g>',
    ],
    attach: [
      "0 0 24 24",
      '<g > <path d="M8.5 12.5 14.8 6.2a3.2 3.2 0 0 1 4.5 4.5l-8.1 8.1a5 5 0 0 1-7.1-7.1l8.1-8.1" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/> </g>',
    ],
    audio: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"> <path d="M4 13v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="12" width="4" height="7" rx="2"/> <rect x="17" y="12" width="4" height="7" rx="2"/><path d="M17 19a5 5 0 0 1-5 3h-1"/> </g> </g>',
    ],
    chat: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M5 5.5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-5 3v-3a2 2 0 0 1-3-2v-8a2 2 0 0 1 2-2Z"/> <path d="M8 10h8m-8 4h5"/> </g> </g>',
    ],
    "chevron-down": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></g>',
    ],
    "chevron-left": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></g>',
    ],
    "chevron-right": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></g>',
    ],
    clear: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M10 11v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3"/></g>',
    ],
    close: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m6 6 12 12M18 6 6 18"/></g>',
    ],
    collapse: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3v6H3m18 0h-6V3M3 15h6v6m12-6h-6v6"/></g>',
    ],
    controls: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M4 6h6m4 0h6M4 12h2m4 0h10M4 18h9m4 0h3"/> <circle cx="12" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="15" cy="18" r="2"/> </g> </g>',
    ],
    customize: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M4 6h7m4 0h5M4 12h3m4 0h9M4 18h9m4 0h3"/> <circle cx="13" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="15" cy="18" r="2"/> </g> </g>',
    ],
    detach: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="13" height="15" rx="2"/><path d="M9 3h10a2 2 0 0 1 2 2v12M13 11l7-7m-5 0h5v5"/></g>',
    ],
    developer: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <rect x="3" y="4" width="18" height="16" rx="2"/><path d="m8 10-2 2 2 2m4 1 2-6m2 3 2 2-2 2"/> </g> </g>',
    ],
    "exit-fullscreen": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3v6H3m18 0h-6V3M3 15h6v6m12-6h-6v6"/><path d="M3 3l7 7m11-7-7 7m7 11-7-7m-11 7 7-7"/></g>',
    ],
    expand: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16m4-8h6m-3-3 3 3-3 3"/></g>',
    ],
    "fast-forward": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m4 5 7 7-7 7V5Zm9 0 7 7-7 7V5Z"/></g>',
    ],
    "file-plus": [
      "0 0 18 18",
      '<g fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"> <path d="M4 2.5h6l4 4v3"/> <path d="M10 2.5v4h4"/> <path d="M4 2.5v13h5"/> <path d="M12.5 11v5M10 13.5h5"/> </g>',
    ],
    files: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H10l2 2h6.5A2.5 2.5 0 0 1 21 9.5v8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/><path d="M3 10h18"/></g>',
    ],
    "folder-plus": [
      "0 0 18 18",
      '<g fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"> <path d="M2 5a2 2 0 0 1 2-2h3l2 2h5a2 2 0 0 1 2 2v2"/> <path d="M2 5v9a2 2 0 0 0 2 2h5"/> <path d="M2 8h14"/> <path d="M13 10v6M10 13h6"/> </g>',
    ],
    fullscreen: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 4H4v4M16 4h4v4M20 16v4h-4M4 16v4h4"/><path d="M4 4l6 6m10-6-6 6m6 10-6-6m-10 6 6-6"/></g>',
    ],
    goal: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><path d="m12 12 7-7m-3 0h3v3"/> </g>',
    ],
    "layout-panel": [
      "0 0 16 16",
      '<g fill="currentColor"><path d="M15 12.5C15 13.881 13.881 15 12.5 15H3.5C2.119 15 1 13.881 1 12.5V3.5C1 2.119 2.119 1 3.5 1H12.5C13.881 1 15 2.119 15 3.5V12.5ZM2 10H14V3.5C14 2.672 13.328 2 12.5 2H3.5C2.672 2 2 2.672 2 3.5V10Z"/></g>',
    ],
    "layout-sidebar-left": [
      "0 0 16 16",
      '<g fill="currentColor"><path d="M12.5 1C13.881 1 15 2.119 15 3.5V12.5C15 13.881 13.881 15 12.5 15H3.5C2.119 15 1 13.881 1 12.5V3.5C1 2.119 2.119 1 3.5 1H12.5ZM12.5 14C13.328 14 14 13.328 14 12.5V3.5C14 2.672 13.328 2 12.5 2H7V14H12.5Z"/></g>',
    ],
    "layout-sidebar-right": [
      "0 0 16 16",
      '<g fill="currentColor"><path d="M12.5 1C13.881 1 15 2.119 15 3.5V12.5C15 13.881 13.881 15 12.5 15H3.5C2.119 15 1 13.881 1 12.5V3.5C1 2.119 2.119 1 3.5 1H12.5ZM9 14V2H3.5C2.672 2 2 2.672 2 3.5V12.5C2 13.328 2.672 14 3.5 14H9Z"/></g>',
    ],
    memory: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M12 4a4 4 0 0 0-7 2.7A3.8 3.8 0 0 0 4 14a4 4 0 0 0 4 6h4V4Zm0 0a4 4 0 0 1 7 2.7A3.8 3.8 0 0 1 20 14a4 4 0 0 1-4 6h-4"/> <path d="M8 8v2m8-2v2M8 15v2m8-2v2m-4-8v3"/> </g> </g>',
    ],
    "microphone-muted": [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"> <path d="M9 9v3a3 3 0 0 0 5.1 2.1M15 9V6a3 3 0 0 0-5.7-1.3M5.5 11a6.5 6.5 0 0 0 11.1 4.6M12 17.5V21m-3 0h6M3 3l18 18"/> </g> </g>',
    ],
    microphone: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"> <rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21m-3 0h6"/> </g> </g>',
    ],
    "mini-window": [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 9h16M7 7h.01M10 7h.01"/> <path d="M9 13h6m-6 3h4"/> </g> </g>',
    ],
    pause: ["0 0 24 24", '<g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M8 5v14M16 5v14"/></g>'],
    plan: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M9 5h10M9 12h10M9 19h10"/><path d="m4 5 1 1 2-2m-3 8 1 1 2-2m-3 8 1 1 2-2"/> </g>',
    ],
    play: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m7 4 13 8-13 8V4Z"/></g>',
    ],
    plugins: [
      "0 0 24 24",
      '<g > <path d="M9 4a2.5 2.5 0 1 1 5 0v2h4a2 2 0 0 1 2 2v4h-2a2.5 2.5 0 1 0 0 5h2v2a2 2 0 0 1-2 2h-5v-2a2.5 2.5 0 1 0-5 0v2H6a2 2 0 0 1-2-2v-5h2a2.5 2.5 0 1 0 0-5H4V8a2 2 0 0 1 2-2h3V4Z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/> </g>',
    ],
    power: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"> <path d="M12 3v8"/><path d="M7 5.8a8 8 0 1 0 10 0"/> </g> </g>',
    ],
    providers: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5m-16 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/> <path d="M8 9h.01M16 9h.01"/> </g> </g>',
    ],
    record: ["0 0 24 24", '<g fill="none"> <circle cx="12" cy="12" r="7" fill="currentColor"/> </g>'],
    refresh: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 9A7 7 0 0 1 18 6l2 2M4 16l2 2a7 7 0 0 0 12.5-3"/></g>',
    ],
    "remote-control": [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <rect x="3" y="5" width="13" height="14" rx="2"/><path d="M7 9h5m-5 3h5m-5 3h2"/> <path d="M19 8v8m-3-4h6m-5-2 2-2 2 2m-4 4 2 2 2-2"/> </g> </g>',
    ],
    results: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M6 4h9l4 4v12H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z"/> <path d="M14 4v5h5M8 13h8m-8 4h8"/> </g> </g>',
    ],
    rewind: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 4 12l7 7V5Zm9 0-7 7 7 7V5Z"/></g>',
    ],
    send: [
      "0 0 24 24",
      '<g > <path d="M21 3 10.8 13.2M21 3l-6.5 18-3.7-7.8L3 9.5 21 3Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/> </g>',
    ],
    settings: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M12 8.6a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8Z"/> <path d="m19.1 13.8 1.1.9-1.4 2.4-1.4-.5a7.9 7.9 0 0 1-1.7 1l-.2 1.5h-2.8l-.3-1.5a7.9 7.9 0 0 1-1.7-1l-1.4.5-1.4-2.4 1.1-.9a7 7 0 0 1 0-2l-1.1-.9 1.4-2.4 1.4.5a7.9 7.9 0 0 1 1.7-1l.3-1.5h2.8l.2 1.5a7.9 7.9 0 0 1 1.7 1l1.4-.5 1.4 2.4-1.1.9a7 7 0 0 1 0 2Z" transform="translate(-1 -1)"/> </g> </g>',
    ],
    shortcut: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M13 5h6v6m0-6-9 9"/><path d="M17 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2h5"/> </g> </g>',
    ],
    "stop-all": [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"> <path d="M8.3 3h7.4L21 8.3v7.4L15.7 21H8.3L3 15.7V8.3Z"/><path d="m9 9 6 6m0-6-6 6"/> </g> </g>',
    ],
    stop: ["0 0 24 24", '<g > <rect x="5" y="5" width="14" height="14" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/> </g>'],
    system: [
      "0 0 24 24",
      '<g > <g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 16v-3m4 3V8m4 8v-5"/> </g> </g>',
    ],
    "terminal-new": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3m6 0h4"/><path d="M18 2v5m-2.5-2.5h5"/></g>',
    ],
    terminal: [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3m6 0h4"/></g>',
    ],
    "volume-off": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10v4h4l5 4V6l-5 4H4Z"/><path d="m17 9 5 6m0-6-5 6"/></g>',
    ],
    "volume-on": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10v4h4l5 4V6l-5 4H4Z"/><path d="M17 9a5 5 0 0 1 0 6m2-9a9 9 0 0 1 0 12"/></g>',
    ],
    "window-maximize": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <rect x="5" y="5" width="14" height="14" rx="2"/> </g>',
    ],
    "window-minimize": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"> <path d="M5 17h14"/> </g>',
    ],
    "window-restore": [
      "0 0 24 24",
      '<g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"> <path d="M8 8V5h11v11h-3"/> <rect x="5" y="8" width="11" height="11" rx="2"/> </g>',
    ],
  };
  var { useEffect: mt, useRef: Z, useState: E } = React,
    Q = (...e) => e.filter(Boolean).join(" ");
  function A({ name: e, size: t = 16, title: o }) {
    let r = U[e];
    return r
      ? React.createElement("svg", {
          className: "jv-icon",
          width: t,
          height: t,
          viewBox: r[0],
          role: o ? "img" : void 0,
          "aria-label": o,
          "aria-hidden": o ? void 0 : !0,
          dangerouslySetInnerHTML: { __html: r[1] },
        })
      : null;
  }
  A.names = Object.keys(U);
  var kt = "(prefers-reduced-motion: reduce)";
  function tt(e, t) {
    let o = Z(null);
    return (
      mt(() => {
        let r = o.current,
          l = r.getContext("2d"),
          c = matchMedia(kt),
          n = 0,
          i = 0,
          s = !1,
          h = () => {
            let p = getComputedStyle(r),
              v = (S) => p.getPropertyValue("--" + S).trim();
            return {
            ...Object.fromEntries(["pri", "white", "wire", "warm", "amber", "text"].map((k) => [k, v(k)])),
            priDim: v("pri-dim"),
            mutedC: v("muted-c"),
            borderB: v("border-b"),
            light: L(v("bg"))[0] > 128,
          };
          },
          a = (p) => {
            let v = r.clientWidth,
              S = r.clientHeight,
              w = devicePixelRatio || 1;
            !v ||
              !S ||
              ((r.width !== Math.round(v * w) || r.height !== Math.round(S * w)) &&
                ((r.width = Math.round(v * w)), (r.height = Math.round(S * w))),
              l.setTransform(w, 0, 0, w, 0, 0),
              l.clearRect(0, 0, v, S),
              e(l, v, S, p, h()));
          },
          k = (p) => {
            s || (p - i >= 32 && (a(i ? (p - i) / 1e3 : 0), (i = p)), (n = requestAnimationFrame(k)));
          },
          f = () => {
            cancelAnimationFrame(n), (i = 0), c.matches ? a(0) : (n = requestAnimationFrame(k));
          },
          C = new MutationObserver(() => c.matches && a(0));
        C.observe(document.documentElement, { attributes: !0 });
        let y = new ResizeObserver(() => c.matches && a(0));
        return (
          y.observe(r),
          a(0),
          f(),
          c.addEventListener("change", f),
          document.fonts && document.fonts.ready.then(() => !s && c.matches && a(0)),
          () => {
            (s = !0), cancelAnimationFrame(n), C.disconnect(), y.disconnect(), c.removeEventListener("change", f);
          }
        );
      }, t),
      o
    );
  }
  var B = (e, t) => (typeof e == "function" ? e(t) : e || 0),
    ft = (e) => ({
      onPointerMove: (t) => {
        let o = t.currentTarget.getBoundingClientRect();
        e.aim = [((t.clientX - o.x) / o.width - 0.5) * 0.56, ((t.clientY - o.y) / o.height - 0.5) * 0.32];
      },
      onPointerLeave: () => {
        e.aim = [0, 0];
      },
    });
  function et(e) {
    let t = Z(null);
    return t.current || ((t.current = new P()), (t.current.amp = t.current.live = B(e, 0))), t.current;
  }
  function At({ state = "listening", size = 220, level = 0, label }) {
    let ball = et(level),
      ref = tt((c, w, h, dt, pal) => {
        if (dt) ball.step(dt, state, B(level, ball.t));
        ball.draw(c, w / 2, h / 2, Math.min(w, h) / 3.05, state, pal);
      }, [state, level]);
    return React.createElement("canvas", { ref, className: "jv-sphere", style: { width: size, height: size }, role: "img", "aria-label": label || `JARVIS, ${W[state].toLowerCase()}`, ...ft(ball) });
  }
  function vt({ state = "listening", children }) {
    return React.createElement("span", { className: "jv-chip", "data-state": state, role: "status" }, React.createElement("i", null), children || W[state]);
  }
  function gt({ level = 0, state = "listening", muted = state === "muted" }) {
    let ball = et(level),
      ref = tt((c, w, h, dt, pal) => {
        if (dt) ball.step(dt, "listening", B(level, ball.t));
        let step = 5, n = Math.floor(w / step) | 1, mid = (n - 1) / 2, y = h / 2, T = ball.t, amp = ball.amp, x0 = w / 2 - mid * step;
        let up = muted ? pal.mutedC : state === "thinking" ? pal.pri : pal.wire, down = muted ? pal.mutedC : { listening: pal.amber, thinking: pal.priDim, speaking: pal.white }[state] || pal.amber;
        for (let i = 0; i < n; i++) {
          let d = Math.abs(i - mid) / mid, len = 1.2;
          if (!muted && d < 0.86) {
            let hump = Math.pow(Math.abs(Math.sin((d * 2.15 + 0.06) * Math.PI)), 1.5) * (1 - d * 0.55), grain = 0.62 + 0.38 * Math.sin(i * 2.4 + T * 5);
            len = Math.max(1.4, (h / 2 - 1) * Math.min(1, amp * 1.35) * Math.max(0.05, hump) * grain);
          }
          c.globalAlpha = muted ? (d < 0.86 ? 0.9 : 0.3) : Math.max(0.16, 1 - Math.pow(d, 2.2));
          c.fillStyle = up; c.fillRect(x0 + i * step - 1.4, y - len, 2.8, len);
          c.fillStyle = down; c.fillRect(x0 + i * step - 1.4, y, 2.8, len);
        }
        c.globalAlpha = 1;
      }, [level, state, muted]);
    return React.createElement("canvas", { ref, className: "jv-bars", "aria-hidden": "true" });
  }
  var HINT = { listening: "Listening... speak now or press [F4]", thinking: "Working on it. [ESC] interrupts", speaking: "Speaking. [ESC] interrupts", muted: "Press [F4] to turn the microphone on" };
  function Vt({ state = "listening", level = 0, name = "JARVIS", hint, height = 640, onToggleMute }) {
    let ball = et(level),
      foot = Z(null),
      ref = tt((c, w, h, dt, pal) => {
        if (dt) ball.step(dt, state, B(level, ball.t));
        let room = h - (foot.current ? foot.current.offsetHeight : 230), r = Math.max(40, Math.min(room / 2.72, w / 4.1)), y = room / 2 + r * 0.02;
        ball.arcs(c, w / 2, y, r, pal, w / 2 - 6);
        ball.draw(c, w / 2, y, r, state, pal);
      }, [state, level]);
    return React.createElement("section", { className: "jv-hud", style: { height }, "aria-label": "JARVIS status" },
      React.createElement("canvas", { ref, onDoubleClick: onToggleMute, ...ft(ball), role: "img", "aria-label": `JARVIS, ${W[state].toLowerCase()}` }),
      React.createElement("div", { className: "jv-hud-foot", ref: foot },
        React.createElement("strong", null, name),
        React.createElement(vt, { state }),
        React.createElement(gt, { level, state }),
        React.createElement("p", null, hint || HINT[state])));
  }
  function It({ name: e = "JARVIS", state: t = "Listening", muted: o = !1, onMute: r, onStop: l, onExpand: c }) {
    return React.createElement(
      "div",
      { className: "jv-mini" },
      React.createElement("span", { className: "jv-mini-orb" }),
      React.createElement("b", null, e),
      React.createElement("small", null, t),
      React.createElement("span", { className: "jv-grow" }),
      React.createElement($, {
        bare: !0,
        icon: o ? "microphone-muted" : "microphone",
        label: o ? "Unmute microphone" : "Mute microphone",
        tone: o ? "red" : void 0,
        onClick: r,
      }),
      React.createElement($, { bare: !0, icon: "stop", label: "Interrupt JARVIS", tone: "red", onClick: l }),
      React.createElement($, { bare: !0, icon: "expand", label: "Restore window", onClick: c }),
    );
  }
  function Mt({ variant: e = "secondary", icon: t, checked: o, children: r, ...l }) {
    return React.createElement(
      "button",
      { type: "button", className: Q("jv-btn", "jv-btn-" + e), "aria-pressed": o, ...l },
      t && React.createElement(A, { name: t }),
      r,
    );
  }
  function Rt({ selected: e, children: t, ...o }) {
    return React.createElement("button", { type: "button", className: "jv-cbtn", "aria-pressed": e, ...o }, t);
  }
  function $({ icon: e, label: t, active: o, tone: r, bare: l, size: c = 28, children: n, ...i }) {
    return React.createElement(
      "button",
      {
        type: "button",
        className: Q("jv-ibtn", l && "is-bare"),
        "data-tone": r,
        "aria-label": t,
        title: t,
        "aria-pressed": o,
        style: { width: c, height: c },
        ...i,
      },
      e ? React.createElement(A, { name: e, size: 16 }) : n,
    );
  }
  function Tt({ label: e, ...t }) {
    return React.createElement("input", { className: "jv-input", "aria-label": e || t.placeholder, ...t });
  }
  function Lt({ label: e, options: t = [], ...o }) {
    return React.createElement(
      "span",
      { className: "jv-select" },
      React.createElement(
        "select",
        { "aria-label": e, ...o },
        t.map((r) => {
          let [l, c] = Array.isArray(r) ? r : [r, r];
          return React.createElement("option", { key: l, value: l }, c);
        }),
      ),
      React.createElement("i", null, React.createElement(A, { name: "chevron-down", size: 12 })),
    );
  }
  function Dt({ items = [], value, onChange, kind = "pill", label = "Views" }) {
    let key = (x) => (typeof x == "string" ? x : x.label), list = items.map((x) => (typeof x == "string" ? { label: x } : x));
    let [own, setOwn] = E(value ?? (items[0] && key(items[0]))), now = onChange ? value : own, go = (x) => (onChange ? onChange(x) : setOwn(x));
    let onKeyDown = (ev) => {
      let d = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
      if (!d) return;
      let n = (list.findIndex((x) => x.label === now) + d + list.length) % list.length;
      go(list[n].label); ev.currentTarget.children[n].focus();
    };
    return React.createElement("div", { className: "jv-tabs jv-tabs-" + kind, role: "tablist", "aria-label": label, onKeyDown },
      list.map((x) => React.createElement("button", { type: "button", key: x.label, role: "tab", title: x.title, "aria-selected": x.label === now, tabIndex: x.label === now ? 0 : -1, onClick: () => go(x.label) }, x.icon && React.createElement(A, { name: x.icon, size: 15 }), x.label)));
  }
  function Ot({ items: e, label: t = "Menu" }) {
    return React.createElement(
      "div",
      { className: "jv-menu", role: "menu", "aria-label": t },
      e.map((o, r) =>
        o === "-"
          ? React.createElement("hr", { key: r })
          : React.createElement(
              "button",
              {
                type: "button",
                role: o.checked === void 0 ? "menuitem" : "menuitemradio",
                "aria-checked": o.checked,
                key: r,
                disabled: o.disabled,
                onClick: o.onClick,
              },
              o.icon && React.createElement(A, { name: o.icon }),
              o.label,
            ),
      ),
    );
  }
  function $t({ placeholder = "Message JARVIS...", goal, screenshot, muted, busy, recording, onSend, onAdd, onMute, onRecord, onStop, onClearGoal, onClearScreenshot }) {
    let [text, setText] = E(""), send = () => { text.trim() && (onSend && onSend(text.trim()), setText("")); };
    let small = (icon, label, props) => React.createElement("button", { type: "button", "aria-label": label, title: label, ...props }, React.createElement(A, { name: icon, size: 17 }));
    return React.createElement("div", { className: "jv-composer-wrap" },
      goal && React.createElement("div", { className: "jv-goal" }, React.createElement("span", null, "GOAL  ·  ", goal), React.createElement("button", { type: "button", "aria-label": "Remove active chat goal", onClick: onClearGoal }, "×")),
      screenshot && React.createElement("div", { className: "jv-goal is-shot" }, React.createElement("span", null, "Screenshot attached"), React.createElement("button", { type: "button", "aria-label": "Remove the pasted screenshot", onClick: onClearScreenshot }, "×")),
      React.createElement("form", { className: "jv-composer", onSubmit: (ev) => { ev.preventDefault(); send(); } },
        small(muted ? "microphone-muted" : "microphone", muted ? "Turn the microphone on [F4]" : "Mute the microphone [F4]", { "aria-pressed": !!muted, "data-tone": muted ? "muted" : void 0, onClick: onMute }),
        React.createElement("input", { value: text, onChange: (ev) => setText(ev.target.value), placeholder, "aria-label": "Message" }),
        small("plus", "Add a file, set a goal, or choose the current mode", { onClick: onAdd }),
        small("waveform", recording ? "Stop the lecture recording" : "Record a lecture", { "aria-pressed": !!recording, "data-tone": recording ? "red" : void 0, onClick: onRecord }),
        busy ? small("stop", "Interrupt JARVIS [ESC]", { className: "jv-send", "data-tone": "red", onClick: onStop })
          : React.createElement("button", { type: "submit", className: "jv-send", "aria-label": "Send message", title: "Send message · Enter" }, React.createElement(A, { name: "send-solid", size: 18 }))));
  }
  function ControlMode({ mode = "Ask first", onOpen, onStopAll }) {
    return React.createElement("div", { className: "jv-mode" },
      React.createElement("button", { type: "button", className: "jv-pill", "aria-haspopup": "menu", onClick: onOpen }, React.createElement(A, { name: "lock", size: 14 }), "Computer control: ", mode),
      React.createElement("button", { type: "button", className: "jv-stopall", "aria-label": "Stop everything", title: "Stop everything", onClick: onStopAll }, React.createElement(A, { name: "stop-all", size: 16 })));
  }
  function Et({ name = "JARVIS", version, online, connection, caption, time = "17:25:22", network = !0, mic, controls = !0, onWindow, children }) {
    return React.createElement("header", { className: "jv-header" },
      React.createElement("div", { className: "jv-side" },
        controls && React.createElement("div", { className: "jv-dots" }, [["Close JARVIS", "close"], ["Minimize window", "minimize"], ["Maximize window", "maximize"]].map(([l, k]) => React.createElement("button", { type: "button", key: k, "aria-label": l, title: l, "data-k": k, onClick: () => onWindow && onWindow(k) }))),
        React.createElement("div", { className: "jv-brand" }, React.createElement("strong", null, name), version && React.createElement("small", null, version)),
        online !== void 0 && React.createElement(Wt, { online }, connection)),
      caption && React.createElement("span", { className: "jv-caption" }, caption),
      React.createElement("div", { className: "jv-side is-end" },
        React.createElement("time", null, time),
        React.createElement("span", { className: "jv-net", role: "img", "aria-label": network ? "Network available" : "No network", "data-off": !network }, React.createElement(A, { name: "wifi", size: 17 })),
        mic && React.createElement("span", { className: "jv-pill is-mic", title: mic }, React.createElement(A, { name: "microphone", size: 13 }), React.createElement("span", null, "MIC: ", mic)),
        React.createElement("nav", { "aria-label": "Window" }, children)));
  }
  function Ht({ keys = [["F4", "Mute"], ["F11", "Fullscreen"], ["ESC", "Interrupt"], ["Ctrl+K", "Commands"]], status, statusOn = !0, children }) {
    return React.createElement("footer", { className: "jv-footer" },
      React.createElement("span", { className: "jv-voice", "data-on": !!statusOn }, status && React.createElement(React.Fragment, null, React.createElement("i", null), status)),
      React.createElement("span", null, keys.map(([k, v]) => `[${k}] ${v}`).join("  ·  ")),
      React.createElement("span", null, children));
  }
  function Pt({ title, trailing, tabs, tabsLabel, lit, foot, children }) {
    if (Array.isArray(tabs) && !React.isValidElement(tabs[0])) tabs = React.createElement(Dt, { items: tabs, label: tabsLabel });
    return React.createElement("section", { className: "jv-panel", "data-lit": lit },
      tabs && React.createElement("div", { className: "jv-panel-tabs" }, tabs),
      React.createElement("div", { className: "jv-panel-body" },
        title && React.createElement("div", { className: "jv-panel-head" }, React.createElement("h3", null, title), trailing), children),
      foot && React.createElement("div", { className: "jv-panel-foot" }, foot));
  }
  function Wt({ online, children }) {
    return React.createElement("span", { className: "jv-conn", "data-on": !!online }, React.createElement("i", null), online ? "CONNECTED" : "OFFLINE", children && React.createElement(React.Fragment, null, " · ", children));
  }
  function Zt({ title: e, description: t, children: o }) {
    return React.createElement(
      "section",
      { className: "jv-card" },
      e && React.createElement("h3", null, e),
      t && React.createElement("p", null, t),
      o,
    );
  }
  function Bt({ variant: e = "info", children: t }) {
    return React.createElement("span", { className: "jv-badge", "data-v": e }, t);
  }
  function Yt({ title: e, description: t, trailing: o }) {
    return React.createElement(
      "div",
      { className: "jv-sech" },
      React.createElement("div", null, React.createElement("h3", null, e), t && React.createElement("p", null, t)),
      o,
    );
  }
  function qt({ title: e = "Nothing here yet", description: t, mark: o = "—", actionText: r, onAction: l }) {
    return React.createElement(
      "div",
      { className: "jv-empty" },
      React.createElement("i", { "aria-hidden": "true" }, o),
      React.createElement("h3", null, e),
      t && React.createElement("p", null, t),
      r && React.createElement(Mt, { variant: "primary", onClick: l }, r),
    );
  }
  function zt({ size: e = 22, color: t }) {
    return React.createElement(
      "svg",
      { className: "jv-spin", width: e, height: e, viewBox: "0 0 22 22", role: "img", "aria-label": "Loading", style: t && { color: t } },
      React.createElement("circle", { cx: "11", cy: "11", r: "8" }),
      React.createElement("path", { d: "M11 3a8 8 0 1 1-7.73 10.07" }),
    );
  }
  function Ft({ level: e = "info", children: t, onDismiss: o }) {
    return React.createElement(
      "div",
      { className: "jv-toast", "data-v": e, role: e === "error" ? "alert" : "status" },
      React.createElement("span", null, t),
      React.createElement("button", { type: "button", "aria-label": "Dismiss notification", onClick: o }, "×"),
    );
  }
  function Jt({ title: e, description: t, children: o }) {
    return React.createElement(
      "section",
      { className: "jv-sset" },
      React.createElement("h3", null, e),
      t && React.createElement("p", null, t),
      o,
    );
  }
  function Xt({ title: e, description: t, children: o }) {
    return React.createElement(
      "div",
      { className: "jv-srow" },
      React.createElement("div", null, React.createElement("b", null, e), t && React.createElement("p", null, t)),
      o,
    );
  }
  var _ = (e, t) => (e > 85 ? "red" : e > 65 ? "acc" : t);
  function Gt({ label, value, text, detail, tone = "pri", open = value == null }) {
    let id = React.useId().replace(/:/g, ""), on = value != null, v = on ? Math.max(0, Math.min(100, value)) : 0, r = 43, C = 2 * Math.PI * r, span = open ? 0.74 : 1, start = open ? 90 : -90;
    let hot = on && _(v, null), mix = tone === "load" && !hot, ink = hot || (tone === "load" ? "warm" : tone);
    let a = T_(v * 3.6), x2 = 48 + r * Math.cos(a), y2 = 48 + r * Math.sin(a), shown = on ? text || v + "%" : "N/A";
    return React.createElement("figure", { className: "jv-gauge", "data-open": open, role: "img", "aria-label": `${label}: ${on ? shown : "not available"}${detail ? ", " + detail : ""}` },
      React.createElement("svg", { width: 96, height: 96, viewBox: "0 0 96 96", "aria-hidden": "true" },
        mix && React.createElement("linearGradient", { id, gradientUnits: "userSpaceOnUse", x1: 91, y1: 48, x2, y2 }, React.createElement("stop", { offset: 0, stopColor: "var(--pri)" }), React.createElement("stop", { offset: 0.75, stopColor: "var(--warm)" })),
        React.createElement("circle", { cx: 48, cy: 48, r, fill: "none", stroke: "var(--track)", strokeWidth: 6, strokeLinecap: "round", strokeDasharray: open ? `${C * span} ${C}` : void 0, transform: open ? "rotate(137 48 48)" : void 0 }),
        v > 0 && React.createElement("circle", { className: "arc", cx: 48, cy: 48, r, fill: "none", stroke: mix ? `url(#${id})` : `var(--${ink})`, strokeWidth: 6, strokeLinecap: "round", strokeDasharray: `${(C * v) / 100} ${C}`, transform: "rotate(-90 48 48)", style: { color: `var(--${ink})` } })),
      React.createElement("div", { "aria-hidden": "true" }, React.createElement("span", null, label), React.createElement("b", { "data-off": !on, "data-long": shown.length > 4 }, shown)),
      detail && React.createElement("figcaption", { "aria-hidden": "true" }, detail));
  }
  function Kt({ title = "LOAD HISTORY", series = [], width = 294, height = 82, from = "60s", mid = "30s" }) {
    let id = React.useId().replace(/:/g, "");
    if (!series[0] || series[0].values.length < 2) return null;
    let pt = (vals) => vals.map((y, i) => [1 + ((width - 6) * i) / (vals.length - 1), 4 + (height - 8) * (1 - y / 100)]);
    let curve = (p) => p.reduce((d, [x, y], i) => { if (!i) return `M${x} ${y}`; let [a, b] = p[i - 1], m = (a + x) / 2; return `${d}C${m} ${b} ${m} ${y} ${x} ${y}`; }, "");
    let one = pt(series[0].values), last = one[one.length - 1], now = series[0].values[one.length - 1], hot = _(now, null), avg = series[0].values.reduce((a, b) => a + b, 0) / one.length;
    return React.createElement("figure", { className: "jv-trend", role: "img", "aria-label": `${title}: ${series.map((s) => `${s.label} ${s.values[s.values.length - 1]}%`).join(", ")}, average ${avg.toFixed(0)}%` },
      React.createElement("figcaption", null, React.createElement("b", null, title), React.createElement("span", null, series.length > 1 ? series.map((s, i) => React.createElement("i", { key: i, "data-n": i }, s.label)) : "AVG: " + avg.toFixed(1) + "%")),
      React.createElement("svg", { viewBox: `0 0 ${width} ${height}`, width, height, "aria-hidden": "true" },
        React.createElement("defs", null,
          // The colour is the height: low load is ice, a higher one gold.
          React.createElement("linearGradient", { id, gradientUnits: "userSpaceOnUse", x1: 0, x2: 0, y1: height, y2: 0 }, ["pri", "pri", "warm", "warm"].map((k, i) => React.createElement("stop", { key: i, offset: [0, 0.38, 0.52, 1][i], stopColor: `var(--${hot || k})` }))),
          React.createElement("linearGradient", { id: id + "f", x1: 0, x2: 0, y1: 0, y2: 1 }, React.createElement("stop", { offset: 0, stopColor: "#fff", stopOpacity: 0.42 }), React.createElement("stop", { offset: 1, stopColor: "#fff", stopOpacity: 0.03 })),
          React.createElement("mask", { id: id + "m" }, React.createElement("rect", { width, height, fill: `url(#${id}f)` }))),
        React.createElement("path", { className: "grid", d: [0.25, 0.5, 0.75].map((k) => `M0 ${height * k}H${width}`).join("") + `M${width / 2} 0V${height}` }),
        React.createElement("rect", { className: "box", x: 0.5, y: 0.5, width: width - 1, height: height - 1 }),
        React.createElement("path", { d: `${curve(one)}L${last[0]} ${height - 1}L1 ${height - 1}Z`, fill: `url(#${id})`, mask: `url(#${id}m)` }),
        series[1] && React.createElement("path", { d: curve(pt(series[1].values)), fill: "none", stroke: `var(--${_(series[1].values[series[1].values.length - 1], "text-dim")})`, strokeWidth: 1.6, strokeDasharray: "4 3" }),
        React.createElement("path", { d: curve(one), fill: "none", stroke: `url(#${id})`, strokeWidth: 2, strokeLinecap: "round" }),
        React.createElement("circle", { cx: last[0], cy: last[1], r: 4, fill: `var(--${hot || (now > 45 ? "warm" : "pri")})` })),
      React.createElement("div", { "aria-hidden": "true" }, React.createElement("span", null, from), React.createElement("span", null, mid), React.createElement("span", null, "Now")));
  }
  function Ut({ title, rows = [] }) {
    return React.createElement("div", { className: "jv-rows" }, title && React.createElement("h3", null, title),
      React.createElement("dl", null, rows.map(([k, v, tone]) => React.createElement("div", { key: k, "data-tone": tone }, React.createElement("dt", null, k), React.createElement("dd", null, v)))));
  }
  function _t({ request, answer, time, fact, status, onCopy }) {
    let word = { waiting: "Waiting for JARVIS...", error: "No response recorded." }[status];
    return React.createElement("article", { className: "jv-turn" },
      React.createElement("div", { className: "you" }, React.createElement("p", null, request), React.createElement("footer", null, onCopy && React.createElement($, { bare: !0, size: 24, icon: "copy", label: "Copy message", onClick: onCopy }), time && React.createElement("time", null, time))),
      React.createElement("div", { className: "ai", "data-status": status }, React.createElement("p", null, answer || word), fact && React.createElement("span", { className: "jv-fact" }, fact)));
  }
  var Qt = { action: "ACTION", chat: "CHAT", system: "SYSTEM", warn: "WARN", error: "ERROR" };
  function te({ events: e }) {
    return React.createElement(
      "ol",
      { className: "jv-act" },
      e.length
        ? e.map((t, o) =>
            React.createElement(
              "li",
              { key: o, "data-cat": t.category },
              React.createElement("small", null, t.time, "  ", Qt[t.category]),
              t.message,
            ),
          )
        : React.createElement("li", { className: "none" }, "No activity recorded in this session."),
    );
  }
  function ee({ lines: e }) {
    let t = (o) =>
      /^\[stderr\]|err/i.test(o) ? "err" : /^you:/i.test(o) ? "you" : /^jarvis:/i.test(o) ? "ai" : /^file:/i.test(o) ? "file" : "sys";
    return React.createElement(
      "pre",
      { className: "jv-log", tabIndex: 0, "aria-label": "Console" },
      e.map((o, r) =>
        React.createElement(
          "span",
          { key: r, "data-k": t(o) },
          o +
            `
`,
        ),
      ),
    );
  }
  function oe({ title: e, detail: t, trust: o, onAnswer: r, onAllowLonger: l, armAfter: c = 600 }) {
    let [n, i] = E(c === 0);
    return (
      mt(() => {
        if (n) return;
        let s = setTimeout(() => i(!0), c);
        return () => clearTimeout(s);
      }, []),
      React.createElement(
        "div",
        { className: "jv-confirm", role: "alertdialog", "aria-label": e },
        React.createElement("header", null, "CONFIRM"),
        React.createElement("b", null, e),
        t && React.createElement("p", null, t),
        o &&
          React.createElement(
            React.Fragment,
            null,
            React.createElement("p", null, "Would cover ", o, ", for one hour at most."),
            React.createElement("button", { type: "button", className: "longer", disabled: !n, onClick: l }, "Allow until I lock or quit"),
          ),
        React.createElement(
          "div",
          null,
          React.createElement("button", { type: "button", className: "yes", disabled: !n, onClick: () => r && r(!0) }, "Confirm"),
          React.createElement("button", { type: "button", className: "no", onClick: () => r && r(!1) }, "Cancel"),
        ),
      )
    );
  }
  function re({ actions: e, onRun: t, defaultQuery: o = "" }) {
    let [r, l] = E(o),
      c = e.filter((n) => n.toLowerCase().includes(r.trim().toLowerCase())).slice(0, 8);
    return React.createElement(
      "div",
      { className: "jv-palette", role: "search" },
      React.createElement("header", null, "COMMAND PALETTE  •  Ctrl+K"),
      React.createElement("input", {
        value: r,
        onChange: (n) => l(n.target.value),
        placeholder: "Search actions or type a command…",
        "aria-label": "Search actions",
        onKeyDown: (n) => n.key === "Enter" && t && t(r),
      }),
      React.createElement(
        "div",
        null,
        c.map((n) => React.createElement("button", { type: "button", key: n, onClick: () => t && t(n) }, n)),
        !c.length && React.createElement("p", null, "No matching action — press Enter to send this as a request."),
      ),
      React.createElement("small", null, "ENTER sends typed text  •  ESC closes"),
    );
  }
  function ne({ file: e, onFiles: t, onClear: o }) {
    let [r, l] = E(!1),
      c = Z(null);
    return e
      ? React.createElement(
          "div",
          { className: "jv-drop is-file" },
          React.createElement(A, { name: "files", size: 24 }),
          React.createElement(
            "div",
            null,
            React.createElement("b", null, e.name),
            React.createElement("small", null, e.type, "  ·  ", e.size),
          ),
          React.createElement("button", { type: "button", "aria-label": "Remove file", onClick: o }, "×"),
        )
      : React.createElement(
          "button",
          {
            type: "button",
            className: Q("jv-drop", r && "is-over"),
            onClick: () => c.current.click(),
            onDragOver: (n) => {
              n.preventDefault(), l(!0);
            },
            onDragLeave: () => l(!1),
            onDrop: (n) => {
              n.preventDefault(), l(!1), t && t(n.dataTransfer.files);
            },
          },
          React.createElement(
            "svg",
            { width: "28", height: "20", viewBox: "0 0 28 20", "aria-hidden": "true" },
            React.createElement("path", { d: "M14 1v18M6 9l8-8 8 8M0 19h28", fill: "none", stroke: "currentColor", strokeWidth: "2" }),
          ),
          React.createElement("b", null, r ? "Release to load" : "Drop file here  or  Click to Browse"),
          React.createElement("small", null, "Images · Video · Audio · PDF · Docs · Code · Data"),
          React.createElement("input", { ref: c, type: "file", hidden: !0, onChange: (n) => t && t(n.target.files) }),
        );
  }
  return jt(ae);
})();
window.Jarvis = Jarvis;
