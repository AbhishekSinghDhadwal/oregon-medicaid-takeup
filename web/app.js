// the scrollytelling story. every number comes out of data.json, which the
// analysis writes from the same tables that make the paper, so the page
// cannot drift away from the published results.


const FIG = { w: 840, h: 720, m: { t: 72, r: 32, b: 62, l: 190 } };
// the drawing used to run to the very edge of the box, which on a phone put
// the title and the widest marks against the corners. keep a margin inside
// the view box instead, so every chart sits in from the sides and the top.
const PAD = { x: 30, t: 16 };
// the canvas is the same whatever the screen, so on a phone it is drawn at
// about a third size. the labels down the left are set larger there to stay
// readable, which means they need a wider margin to sit in.
function measureScreen() {
  const narrow = window.innerWidth <= 900;
  document.documentElement.classList.toggle("narrow", narrow);
  FIG.narrow = narrow;
  // the longest row label is 222 units at the wide size and 291 on a phone,
  // and it is set to the right of this margin, so the margin has to hold it
  FIG.m.l = narrow ? 300 : 220;
  // a line of comment under a chart starts where the chart does on a wide
  // screen. on a phone that margin is too deep to leave room for the words
  FIG.capX = narrow ? 0 : 220;
}
const viewbox = (h, l = 0, r = FIG.w) =>
  `${l - PAD.x} ${-PAD.t} ${r - l + PAD.x * 2} ${h + PAD.t}`;
const T = 680;
const EASE = d3.easeCubicOut;
const COL = {
  ink: "#14213d", navy: "#1f4e8c", steel: "#9aa4b2",
  light: "#d3ddee", faint: "#eef1f6", gray: "#6b7280", warm: "#b4552d",
};

let D = null;

// --------------------------------------------------------------- utilities

const money = (v, places = 0) =>
  (v < 0 ? "−$" : "$") + Math.abs(v).toLocaleString("en-US",
    { minimumFractionDigits: places, maximumFractionDigits: places });
const num = (v, places = 2) =>
  (v < 0 ? "−" : "") + Math.abs(v).toFixed(places);
const pp = (v, places = 1) => num(v, places) + " points";
const count = (v) => v.toLocaleString("en-US");
const pval = (p) => (p < 0.001 ? "less than 0.001" : p.toFixed(3));

// one svg per chapter, made once and then updated. every draw below joins its
// marks to data and transitions them, so moving from one step to the next
// moves the marks that are already on screen instead of replacing them.
function surface(id, kind, title, subtitle) {
  const host = d3.select(id);
  let svg = host.select("svg");
  if (svg.empty()) {
    svg = host.append("svg")
      .attr("viewBox", viewbox(FIG.h))
      .attr("preserveAspectRatio", "xMidYMid meet");
    svg.append("text").attr("class", "ttl").attr("x", 0).attr("y", 26);
    svg.append("text").attr("class", "sub").attr("x", 0).attr("y", 48);
    svg.append("g").attr("class", "plot");
  }
  svg.select("text.ttl").text(title);
  svg.select("text.sub").text(subtitle || "");
  const plot = svg.select("g.plot");
  // a different kind of chart cannot morph into this one, so start it clean
  if (plot.attr("data-kind") !== kind) {
    plot.selectAll("*").remove();
    plot.attr("data-kind", kind);
  }
  return plot;
}

// resizing the box moves the text under it, which can bring the next card to
// the middle of the screen and start the whole thing over. a chart that keeps
// resizing is in that loop, so it stops resizing and keeps its full height.
function moved(node) {
  const now = Date.now();
  node.fitMoves = (node.fitMoves || []).filter((t) => now - t < 4000);
  node.fitMoves.push(now);
  if (node.fitMoves.length > 6) node.fitStuck = true;
}

// not every step fills the canvas, and the empty strip under a short chart is
// what pushes the text off a phone screen. trim the view box to the marks the
// current step actually draws. marks arrive over the length of a transition,
// so measure on every frame while they move: the box grows the moment it has
// to, and only gives space back once everything has landed.
function fit(chapter) {
  const svg = d3.select(`.act[data-ch="${chapter}"] svg`);
  if (svg.empty()) return;
  const node = svg.node();
  const plot = svg.select("g.plot");
  const kind = plot.attr("data-kind");
  if (node.dataset.fitKind !== kind) {
    node.dataset.fitKind = kind;
    node.fitLift = null;
    node.fitLeft = null;
    node.fitRight = null;
    node.fitStuck = false;
    node.fitMoves = [];
  }
  node.fitWant = 0;
  // one grow and one shrink per step, however many frames they take
  const seen = { grow: false, shrink: false };
  const measure = (settled) => {
    const b = plot.node().getBBox();
    // mid transition a mark can report a wild position. ignore those
    if (!b.height || b.height > FIG.h * 2) return;
    // some charts start well down the canvas, which leaves a band of nothing
    // under the subtitle. lift the plot so it sits just beneath the text, and
    // only ever lift it less than before so nothing is pushed off the top.
    // a mark on its way in can read above the top margin, which is not a real
    // position, so leave the lift alone on those rounds
    if (b.y >= 0) {
      const want = Math.max(Math.round(b.y) - FIG.m.t, 0);
      const next = node.fitLift ? Math.min(node.fitLift, want) : want;
      if (next !== node.fitLift) {
        node.fitLift = next;
        plot.attr("transform", next ? `translate(0,${-next})` : null);
      }
    }
    // a chart that does not use the full width of the canvas leaves a strip
    // of nothing between it and the words beside it, so take the sides in as
    // well. this reads everything drawn and not just the plot, so the title
    // is in too, and only once the marks have landed: a mark on its way in
    // reports a position it never holds, and the sides would keep it
    // on a phone the canvas already fills the width and its height is what is
    // capped, so taking the sides in there only makes the drawing smaller
    if (settled && !FIG.narrow) {
      const all = node.getBBox();
      if (all.width && all.x > -400 && all.x + all.width < FIG.w + 400) {
        node.fitLeft = Math.min(0, Math.floor(all.x));
        node.fitRight = Math.max(node.fitLeft + 320, Math.ceil(all.x + all.width));
      }
    }
    const bottom = Math.ceil(b.y + b.height) - (node.fitLift || 0);
    // while marks are moving, marks on their way out still count, so keep the
    // tallest reading. once they have gone, the reading on its own is right
    node.fitWant = settled ? bottom : Math.max(node.fitWant, bottom);
    const h = Math.min(Math.max(node.fitWant + 24, 300), FIG.h);
    const l = FIG.narrow ? 0 : node.fitLeft ?? 0;
    const r = FIG.narrow ? FIG.w : node.fitRight ?? FIG.w;
    const parts = svg.attr("viewBox").split(" ").map(Number);
    const now = parts[3] - PAD.t;
    const sides = parts[0] !== l - PAD.x || parts[2] !== r - l + PAD.x * 2;
    if (h > now || sides) {
      // a mark is about to need the room, so take it at once
      svg.interrupt().attr("viewBox", viewbox(Math.max(h, now), l, r));
      if (!seen.grow) { seen.grow = true; moved(node); }
    } else if (settled && now - h >= 40 && !node.fitStuck) {
      // giving space back moves the text under the chart, so do it only when
      // it is worth a reader noticing, and only once the chart is still
      svg.transition().duration(340).ease(EASE)
        .attr("viewBox", viewbox(h, l, r));
      if (!seen.shrink) { seen.shrink = true; moved(node); }
    }
  };
  (node.fitTimers || []).forEach(clearTimeout);
  cancelAnimationFrame(node.fitRaf);
  const until = Date.now() + T + 120;
  const frame = () => {
    measure(false);
    if (Date.now() < until) node.fitRaf = requestAnimationFrame(frame);
  };
  frame();
  // one reading as the marks land, then two more in case a slow frame meant
  // the first one caught the chart still moving
  node.fitTimers = [
    setTimeout(() => measure(true), T + 420),
    setTimeout(() => measure(true), T + 1100),
    setTimeout(() => measure(true), T + 2200),
  ];
}

// a label wider than the box it sits in looks broken, and a label a point or
// two smaller does not. step the type down until it fits, and leave alone
// anything that already does.
function shrinkToFit(sel, room) {
  sel.each(function () {
    this.style.fontSize = null;
    const len = this.getComputedTextLength();
    if (len <= room) return;
    const base = parseFloat(getComputedStyle(this).fontSize);
    this.style.fontSize = `${Math.max(base * (room / len), base * 0.72)}px`;
  });
}

function tx(selection) {
  return selection.transition().duration(T).ease(EASE);
}

// a mark that has just entered has no position yet, so moving it with a
// transition makes it fly in from the top left across whatever it passes.
// place those straight away and only animate the ones already on screen.
function settle(sel, attrs) {
  sel.each(function () {
    const node = d3.select(this);
    const fresh = Object.keys(attrs).some((k) => node.attr(k) === null);
    const target = fresh ? node : tx(node);
    Object.entries(attrs).forEach(([k, v]) => target.attr(k, v));
  });
}

function axisX(g, x, y, format, label, ticks = 6) {
  let axis = g.select("g.axis-x");
  if (axis.empty()) {
    axis = g.append("g").attr("class", "axis axis-x")
      .attr("transform", `translate(0,${y})`);
    g.append("text").attr("class", "ax axis-x-label").attr("text-anchor", "middle");
  }
  tx(axis).attr("transform", `translate(0,${y})`)
    .call(d3.axisBottom(x).ticks(ticks).tickFormat(format).tickSizeOuter(0));
  axis.selectAll("text").attr("class", "ax");
  g.select("text.axis-x-label")
    .attr("x", (x.range()[0] + x.range()[1]) / 2)
    .attr("y", y + 44)
    .text(label || "");
}

function axisY(g, y, left, format, ticks = 5) {
  let axis = g.select("g.axis-y");
  if (axis.empty()) {
    axis = g.append("g").attr("class", "axis axis-y")
      .attr("transform", `translate(${left},0)`);
  }
  tx(axis).attr("transform", `translate(${left},0)`)
    .call(d3.axisLeft(y).ticks(ticks).tickFormat(format));
  axis.selectAll("text").attr("class", "ax");
}

function zeroRule(g, x1, x2, y1, y2) {
  let line = g.select("line.zero");
  if (line.empty()) {
    line = g.append("line").attr("class", "zero")
      .attr("x1", x1).attr("x2", x2).attr("y1", y1).attr("y2", y2);
  }
  tx(line).attr("x1", x1).attr("x2", x2).attr("y1", y1).attr("y2", y2);
}

// a row of label, estimate and interval, joined on a key so that changing the
// data moves the existing rows and only genuinely new ones fade in
function intervalRows(g, data, key, place) {
  const rows = g.selectAll("g.row").data(data, key)
    .join(
      (enter) => {
        const row = enter.append("g").attr("class", "row").attr("opacity", 0);
        row.append("line").attr("class", "span");
        row.append("line").attr("class", "cap cap-low");
        row.append("line").attr("class", "cap cap-high");
        row.append("circle").attr("class", "dot").attr("r", 6);
        row.append("text").attr("class", "val").attr("text-anchor", "middle");
        row.append("text").attr("class", "lab").attr("text-anchor", "end");
        row.append("text").attr("class", "sub note").attr("text-anchor", "end");
        return row;
      },
      (update) => update,
      (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
    );
  tx(rows).attr("opacity", 1);
  rows.each(function (d) {
    const row = d3.select(this);
    const p = place(d);
    tx(row.select("line.span"))
      .attr("x1", p.low).attr("x2", p.high).attr("y1", p.y).attr("y2", p.y)
      .attr("stroke", p.colour).attr("stroke-width", 1.5);
    tx(row.select("line.cap-low"))
      .attr("x1", p.low).attr("x2", p.low)
      .attr("y1", p.y - 5).attr("y2", p.y + 5).attr("stroke", p.colour);
    tx(row.select("line.cap-high"))
      .attr("x1", p.high).attr("x2", p.high)
      .attr("y1", p.y - 5).attr("y2", p.y + 5).attr("stroke", p.colour);
    tx(row.select("circle.dot"))
      .attr("cx", p.at).attr("cy", p.y).attr("fill", p.colour);
    tx(row.select("text.val")).attr("x", p.at).attr("y", p.y - 16);
    row.select("text.val").text(p.value);
    const lift = p.note ? (FIG.narrow ? -9 : -3) : 5;
    tx(row.select("text.lab"))
      .attr("x", p.labelX).attr("y", p.y + lift)
      .attr("fill", p.labelInk || COL.ink);
    row.select("text.lab").text(p.label);
    tx(row.select("text.note")).attr("x", p.labelX)
      .attr("y", p.y + (FIG.narrow ? 20 : 14));
    row.select("text.note").text(p.note || "");
  });
  return rows;
}

// ------------------------------------------------------------- chapter one

function drawList(state) {
  const g = surface("#fig-list", "list", "Everyone on the 2008 lottery list",
    "one dot stands for fifty people");
  const total = D.samples.public_use_roster;
  const per = 50;
  const dots = Math.round(total / per);
  const cols = 54;
  const cell = 14;
  const left = 40, top = 110;
  const steps = [
    { n: total, colour: COL.light },
    { n: D.samples.mailed_12m_survey, colour: COL.steel },
    { n: D.samples.respondents_positive_weight, colour: COL.navy },
  ];
  const shown = steps[Math.min(state.stage, 2)];
  const cut = Math.round(shown.n / per);

  g.selectAll("circle.person").data(d3.range(dots)).join(
    (enter) => enter.append("circle").attr("class", "person")
      .attr("cx", (i) => left + (i % cols) * cell)
      .attr("cy", (i) => top + Math.floor(i / cols) * cell)
      .attr("r", 4.4).attr("fill", COL.faint),
  ).transition().duration(T).ease(EASE).delay((i) => (i % cols) * 6)
    .attr("fill", (i) => (i < cut ? shown.colour : COL.faint));

  const rows = Math.ceil(dots / cols);
  const lines = [
    { key: "all", at: 0, colour: COL.steel,
      text: `${count(total)} people on the public use list` },
    { key: "mailed", at: 1, colour: COL.steel,
      text: `${count(D.samples.mailed_12m_survey)} were sent the one year survey` },
    { key: "back", at: 2, colour: COL.navy,
      text: `${count(D.samples.respondents_positive_weight)} sent it back and could be weighted` },
    { key: "arms", at: 2, colour: null,
      text: `of those, ${count(D.samples.selected)} had been drawn and `
        + `${count(D.samples.controls)} had not` },
  ].filter((d) => d.at <= state.stage);

  const base = top + rows * cell + 40;
  g.selectAll("g.key").data(lines, (d) => d.key).join(
    (enter) => {
      const row = enter.append("g").attr("class", "key").attr("opacity", 0);
      row.append("circle").attr("r", 4.4).attr("cx", left + 4);
      row.append("text").attr("class", "lab").attr("x", left + 20);
      return row;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d, i) {
    const row = d3.select(this);
    const y = base + i * 26;
    tx(row).attr("opacity", 1);
    row.select("circle")
      .attr("fill", d.colour || "transparent")
      .attr("opacity", d.at === state.stage ? 1 : 0.45);
    settle(row.select("circle"), { cy: y - 4 });
    settle(row.select("text"), { y });
    row.select("text").attr("fill", d.at === state.stage ? COL.ink : COL.gray);
    row.select("text").text(d.text);
  });
}

// ------------------------------------------------------------- chapter two

function drawWinning(state) {
  const g = surface("#fig-winning", "winning", "What winning the draw actually did",
    "the lottery moved enrolment, and enrolment moved care and bills");
  const fs = D.first_stage;
  const mid = 300;
  // the labels are set larger on a phone, so the boxes that hold them are
  // wider there and the arrows between them give up the room
  const n = FIG.narrow;
  const boxes = [
    { key: "draw", x: n ? 6 : 20, y: mid - 36, w: n ? 200 : 170, h: 72, at: 0,
      label: "Drawn by lottery", sub: "random" },
    { key: "enrol", x: n ? 294 : 330, y: mid - 36, w: n ? 238 : 180, h: 72, at: 1,
      label: "Enrolled in Medicaid",
      sub: state.stage >= 1 ? `+${num(fs.estimate, 1)} points` : "not random" },
    { key: "visits", x: n ? 616 : 650, y: mid - 86, w: n ? 218 : 170, h: 64, at: 2,
      label: "Office visits", sub: "in the past six months" },
    { key: "bills", x: n ? 616 : 650, y: mid + 22, w: n ? 218 : 170, h: 64, at: 2,
      label: "Out of pocket bills", sub: "in the past six months" },
  ];

  g.selectAll("g.box").data(boxes, (d) => d.key).join(
    (enter) => {
      const box = enter.append("g").attr("class", "box").attr("opacity", 0);
      box.append("rect").attr("rx", 3);
      box.append("text").attr("class", "lab").attr("text-anchor", "middle")
        .style("font-weight", 600);
      box.append("text").attr("class", "sub").attr("text-anchor", "middle");
      return box;
    },
  ).each(function (d) {
    const box = d3.select(this);
    const live = state.stage >= d.at;
    tx(box).attr("opacity", live ? 1 : 0.3);
    box.select("rect")
      .attr("x", d.x).attr("y", d.y).attr("width", d.w).attr("height", d.h);
    tx(box.select("rect"))
      .attr("fill", live ? "#fff" : COL.faint)
      .attr("stroke", live ? COL.navy : COL.steel)
      .attr("stroke-width", live ? 1.6 : 1);
    box.select("text.lab")
      .attr("x", d.x + d.w / 2).attr("y", d.y + d.h / 2 + (n ? -8 : -4))
      .text(d.label);
    box.select("text.sub")
      .attr("x", d.x + d.w / 2).attr("y", d.y + d.h / 2 + (n ? 20 : 16))
      .text(d.sub);
    shrinkToFit(box.selectAll("text"), d.w - 18);
  });

  const arrows = [
    { key: "take", x1: n ? 206 : 190, y1: mid, x2: n ? 294 : 330, y2: mid, at: 1,
      label: state.stage >= 1 ? "take-up" : "" },
    { key: "up", x1: n ? 532 : 510, y1: mid - 12, x2: n ? 616 : 650,
      y2: mid - 54, at: 2, label: "" },
    { key: "down", x1: n ? 532 : 510, y1: mid + 12, x2: n ? 616 : 650,
      y2: mid + 54, at: 2, label: "" },
  ];
  g.selectAll("g.arrow").data(arrows, (d) => d.key).join(
    (enter) => {
      const arrow = enter.append("g").attr("class", "arrow").attr("opacity", 0);
      arrow.append("line");
      arrow.append("path");
      arrow.append("text").attr("class", "val").attr("text-anchor", "middle");
      return arrow;
    },
  ).each(function (d) {
    const arrow = d3.select(this);
    const live = state.stage >= d.at;
    tx(arrow).attr("opacity", live ? 1 : 0.25);
    arrow.select("line")
      .attr("x1", d.x1).attr("y1", d.y1).attr("x2", d.x2 - 10).attr("y2", d.y2);
    tx(arrow.select("line"))
      .attr("stroke", live ? COL.navy : COL.steel)
      .attr("stroke-width", live ? 1.8 : 1.2);
    arrow.select("path")
      .attr("d", `M${d.x2},${d.y2} L${d.x2 - 10},${d.y2 - 5} L${d.x2 - 10},${d.y2 + 5} Z`);
    tx(arrow.select("path")).attr("fill", live ? COL.navy : COL.steel);
    arrow.select("text")
      .attr("x", (d.x1 + d.x2) / 2).attr("y", d.y1 - (n ? 48 : 12))
      .attr("fill", live ? COL.ink : COL.gray).text(d.label);
  });

  const notes = state.stage >= 2
    ? ["Two ways to read any result",
      "• per person who was offered the chance to apply",
      "• per person who actually ended up enrolled",
      "the second is the first divided by take-up, so it is always larger"]
    : state.stage >= 1
      ? [`${num(fs.estimate, 2)} points, give or take ${num(fs.se, 2)}`]
      : [];
  g.selectAll("text.note").data(notes, (d) => d).join(
    (enter) => enter.append("text").attr("class", "note").attr("opacity", 0)
      .attr("x", 20).text((d) => d),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d, i) {
    const text = d3.select(this);
    const head = state.stage >= 2 && i === 0;
    text.attr("class", head ? "note lab" : "note sub")
      .style("font-weight", head ? 600 : null)
      .attr("fill", head ? COL.ink : null);
    tx(text).attr("opacity", 1);
    settle(text, { y: state.stage >= 2 ? 530 + i * 28 : mid + 80 });
  });
}

// ----------------------------------------------------------- chapter three

function drawAverage(state) {
  const which = state.perEnrollee ? "iv" : "itt";
  const g = surface("#fig-average", "average",
    state.perEnrollee ? "Per person who ended up enrolled"
      : "Per person offered the chance to apply",
    "dot is the estimate, line is the 95 per cent interval");
  const spending = state.unit === "dollars";
  const rows = D.average.filter((r) => state.rows.includes(r.outcome)
    && (spending ? r.unit === "dollars" : r.unit !== "dollars"));
  if (!rows.length) return;

  const values = rows.flatMap((r) => [r[which].low, r[which].high, 0]);
  const pad = (d3.max(values) - d3.min(values)) * 0.14;
  const x = d3.scaleLinear()
    .domain([d3.min(values) - pad, d3.max(values) + pad])
    .range([FIG.m.l, FIG.w - FIG.m.r]);
  const y = d3.scalePoint()
    .domain(rows.map((r) => r.outcome))
    .range([160, Math.min(160 + rows.length * 96, FIG.h - 150)])
    .padding(0.6);

  zeroRule(g, x(0), x(0), 120, y.range()[1] + 40);
  axisX(g, x, y.range()[1] + 62,
    spending ? ((v) => money(v)) : ((v) => num(v, v % 1 ? 2 : 0)),
    rows[0].unit === "points" ? "change in percentage points"
      : spending ? "change in dollars over six months"
        : "change in visits over six months");

  intervalRows(g, rows, (r) => r.outcome, (r) => ({
    y: y(r.outcome),
    at: x(r[which].estimate), low: x(r[which].low), high: x(r[which].high),
    colour: COL.navy, label: r.label, labelX: FIG.m.l - 16,
    note: `control group ${spending ? money(r.control_mean)
      : r.unit === "points" ? num(r.control_mean, 1) + " per 100"
        : num(r.control_mean)}`,
    value: spending ? money(r[which].estimate) : num(r[which].estimate),
  }));
}

// ------------------------------------------------------------ chapter four

function drawSnap(state) {
  const get = (outcome, estimand, group) =>
    D.snap.find((r) => r.outcome === outcome && r.estimand === estimand
      && r.group === group);
  const arms = [
    { group: "no_prior_SNAP", label: "No prior SNAP", colour: COL.steel },
    { group: "prior_SNAP", label: "Prior SNAP", colour: COL.navy },
  ];

  if (state.stage === 0) {
    const g = surface("#fig-snap", "snap-rows",
      "People already on food assistance, and everyone else",
      "office visits over six months");
    const rows = arms.map((a) => ({ ...a, ...get("doc_num_mod_12m", "ITT", a.group) }));
    const x = d3.scaleLinear().domain([-0.05, 0.62]).range([FIG.m.l, FIG.w - FIG.m.r]);
    const y = d3.scalePoint().domain(arms.map((a) => a.group))
      .range([250, 430]).padding(0.5);
    zeroRule(g, x(0), x(0), 200, 480);
    axisX(g, x, 500, (v) => num(v, 1), "extra visits per person offered the chance");
    intervalRows(g, rows, (r) => r.group, (r) => ({
      y: y(r.group), at: x(r.estimate), low: x(r.low), high: x(r.high),
      colour: r.colour, label: r.label, labelX: FIG.m.l - 16,
      value: num(r.estimate),
    }));
    const ratio = get("doc_num_mod_12m", "ITT", "prior_SNAP").estimate
      / get("doc_num_mod_12m", "ITT", "no_prior_SNAP").estimate;
    g.selectAll("text.closing").data([ratio]).join(
      (enter) => enter.append("text").attr("class", "closing sub")
        .attr("x", FIG.capX).attr("y", 590),
    ).text(`the two differ by a factor of about ${num(ratio, 1)}`);
    return;
  }

  const g = surface("#fig-snap", "snap-bars",
    "People already on food assistance, and everyone else",
    "a response is take-up multiplied by the effect on each person who enrols");
  const columns = [
    { key: "response", label: "Visits per person offered", estimand: "ITT",
      max: 0.62, format: (v) => num(v) },
    { key: "takeup", label: "Share who enrolled", estimand: "FS",
      max: 44, format: (v) => num(v, 1) + " pts" },
    { key: "effect", label: "Visits per person enrolled", estimand: "IV",
      max: 1.9, format: (v) => num(v) },
  ].filter((c) => state.stage >= 2 || c.key !== "effect");

  const panelWidth = 210;
  const bars = [];
  columns.forEach((col, i) => {
    arms.forEach((arm, j) => {
      const row = get("doc_num_mod_12m", col.estimand, arm.group);
      if (row) {
        bars.push({ key: `${col.key}-${arm.group}`, col, arm, row,
          left: 70 + i * (panelWidth + 26), top: 200 + j * 176 });
      }
    });
  });

  g.selectAll("text.head").data(columns, (d) => d.key).join(
    (enter) => enter.append("text").attr("class", "head sub").attr("opacity", 0)
      .attr("y", 152),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d, i) {
    tx(d3.select(this)).attr("opacity", 1).attr("x", 70 + i * (panelWidth + 26));
    d3.select(this).text(d.label);
  });

  g.selectAll("g.bar").data(bars, (d) => d.key).join(
    (enter) => {
      const bar = enter.append("g").attr("class", "bar").attr("opacity", 0);
      bar.append("rect").attr("height", 46).attr("width", 0);
      bar.append("text").attr("class", "val");
      bar.append("text").attr("class", "sub arm");
      return bar;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d) {
    const bar = d3.select(this);
    const x = d3.scaleLinear().domain([0, d.col.max]).range([0, panelWidth - 56]);
    tx(bar).attr("opacity", 1);
    tx(bar.select("rect"))
      .attr("x", d.left).attr("y", d.top)
      .attr("width", Math.max(x(d.row.estimate), 1))
      .attr("fill", d.arm.colour);
    tx(bar.select("text.val")).attr("x", d.left).attr("y", d.top - 12);
    bar.select("text.val").text(d.col.format(d.row.estimate));
    tx(bar.select("text.arm")).attr("x", d.left).attr("y", d.top + 68);
    bar.select("text.arm").text(d.arm.label);
  });

  const signs = state.stage >= 2
    ? [{ key: "eq", at: 70 + panelWidth - 18, text: "=" },
      { key: "times", at: 70 + (panelWidth + 26) + panelWidth - 18, text: "×" }]
    : [];
  g.selectAll("text.sign").data(signs, (d) => d.key).join(
    (enter) => enter.append("text").attr("class", "sign ttl").attr("opacity", 0)
      .attr("text-anchor", "middle").attr("fill", COL.gray).attr("y", 318),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d) {
    tx(d3.select(this)).attr("opacity", 1).attr("x", d.at);
    d3.select(this).text(d.text);
  });

  const tests = state.stage >= 2 ? [
    { key: "a", sharp: true,
      text: `take-up gap: p = ${pval(D.snap_tests.doc_num_mod_12m_ITT.holm)}` },
    { key: "b", sharp: false,
      text: `gap per enrolled person: p = `
        + `${pval(D.snap_tests.doc_num_mod_12m_IV.p)}, which is no evidence of a gap` },
  ] : [];
  g.selectAll("text.test").data(tests, (d) => d.key).join(
    (enter) => enter.append("text").attr("class", "test sub").attr("opacity", 0)
      .attr("x", 70),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d, i) {
    tx(d3.select(this)).attr("opacity", 1).attr("y", 580 + i * 28)
      .attr("fill", d.sharp ? COL.ink : COL.gray);
    d3.select(this).text(d.text);
  });
}

// ------------------------------------------------------------ chapter five

const METHOD_LABEL = {
  interaction: "Linear interaction model",
  causal_forest: "Causal forest",
  dr_learner: "Doubly robust learner",
};

function drawMachine(state) {
  const outcome = state.outcome || "doc";
  const spending = outcome === "oop";
  const g = surface("#fig-machine", "machine",
    spending ? "Sorted by predicted spending effect"
      : "Sorted by predicted visit effect",
    "each method ranks the held out half, then we measure the real effect in each quarter");
  const methods = state.methods;
  const points = D.gates.filter((r) => r.outcome === outcome
    && methods.includes(r.method));
  if (!points.length) return;

  const values = points.flatMap((r) => [r.low, r.high, 0]);
  const y = d3.scaleLinear().domain(d3.extent(values)).nice()
    .range([FIG.h - 128, 104]);
  const width = (FIG.w - 86) / methods.length;
  const at = (method, quartile) => {
    const i = methods.indexOf(method);
    const left = 70 + i * width;
    return left + 30 + ((quartile - 1) / 3) * (width - 86);
  };

  axisY(g, y, 64, spending ? ((v) => money(v)) : ((v) => num(v, 1)));

  const frames = methods.map((method) => ({
    method,
    split: D.learner.find((r) => r.outcome === outcome && r.method === method
      && r.split === "A"),
    left: 70 + methods.indexOf(method) * width,
  }));

  g.selectAll("g.frame").data(frames, (d) => d.method).join(
    (enter) => {
      const frame = enter.append("g").attr("class", "frame").attr("opacity", 0);
      frame.append("text").attr("class", "sub name").attr("fill", COL.ink);
      frame.append("line").attr("class", "zero");
      frame.append("text").attr("class", "ax axis-note").attr("text-anchor", "middle");
      frame.append("text").attr("class", "sub pval");
      frame.append("text").attr("class", "sub gap");
      return frame;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d) {
    const frame = d3.select(this);
    tx(frame).attr("opacity", 1);
    tx(frame.select("text.name")).attr("x", d.left).attr("y", 90);
    frame.select("text.name").text(METHOD_LABEL[d.method]);
    tx(frame.select("line.zero"))
      .attr("x1", d.left).attr("x2", d.left + width - 40)
      .attr("y1", y(0)).attr("y2", y(0));
    tx(frame.select("text.axis-note"))
      .attr("x", d.left + (width - 40) / 2).attr("y", FIG.h - 78);
    frame.select("text.axis-note").text("quarter of predicted effect");
    tx(frame.select("text.pval")).attr("x", d.left).attr("y", FIG.h - 44)
      .attr("fill", d.split && d.split.holm < 0.05 ? COL.ink : COL.gray);
    frame.select("text.pval")
      .text(d.split ? `adjusted p = ${d.split.holm.toFixed(3)}` : "");
    tx(frame.select("text.gap")).attr("x", d.left).attr("y", FIG.h - 22);
    frame.select("text.gap").text(d.split
      ? `top minus bottom ${spending ? money(d.split.gap) : num(d.split.gap)}` : "");
  });

  const paths = methods.map((method) => ({
    method,
    line: points.filter((r) => r.method === method)
      .sort((a, b) => a.quartile - b.quartile),
  }));
  const line = d3.line().x((r) => at(r.method, r.quartile)).y((r) => y(r.estimate));
  g.selectAll("path.trend").data(paths, (d) => d.method).join(
    (enter) => enter.append("path").attr("class", "trend").attr("opacity", 0)
      .attr("fill", "none").attr("stroke", COL.light).attr("stroke-width", 1.6),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d) {
    tx(d3.select(this)).attr("opacity", 1).attr("d", line(d.line));
  });

  g.selectAll("g.gate").data(points, (r) => `${r.method}-${r.quartile}`).join(
    (enter) => {
      const gate = enter.append("g").attr("class", "gate").attr("opacity", 0);
      gate.append("line");
      gate.append("circle").attr("r", 5);
      gate.append("text").attr("class", "ax").attr("text-anchor", "middle");
      return gate;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (r) {
    const gate = d3.select(this);
    const px = at(r.method, r.quartile);
    tx(gate).attr("opacity", 1);
    tx(gate.select("line"))
      .attr("x1", px).attr("x2", px).attr("y1", y(r.low)).attr("y2", y(r.high))
      .attr("stroke", COL.steel).attr("stroke-width", 1.4);
    tx(gate.select("circle")).attr("cx", px).attr("cy", y(r.estimate))
      .attr("fill", COL.navy);
    tx(gate.select("text")).attr("x", px).attr("y", FIG.h - 100);
    gate.select("text").text(r.quartile);
  });
}

// ------------------------------------------------------------- chapter six

function drawSplits(state) {
  const g = surface("#fig-splits", "splits",
    "The same method, three different coin flips",
    "top quarter minus bottom quarter, office visits, linear interaction model");
  const all = D.learner
    .filter((r) => r.outcome === "doc" && r.method === "interaction")
    .sort((a, b) => a.split.localeCompare(b.split));
  const rows = all.slice(0, state.shown);
  const values = all.flatMap((r) => [r.gap_low, r.gap_high, 0]);
  const x = d3.scaleLinear().domain(d3.extent(values)).nice()
    .range([FIG.m.l, FIG.w - FIG.m.r]);
  const y = d3.scalePoint().domain(["A", "B", "C"]).range([230, 460]).padding(0.6);
  const names = { A: "First split", B: "Second split", C: "Third split" };

  zeroRule(g, x(0), x(0), 180, 510);
  axisX(g, x, 530, (v) => num(v, 1), "difference in visits");
  intervalRows(g, rows, (r) => r.split, (r) => ({
    y: y(r.split), at: x(r.gap), low: x(r.gap_low), high: x(r.gap_high),
    colour: r.holm < 0.05 ? COL.navy : COL.steel,
    label: names[r.split], labelX: FIG.m.l - 16,
    labelInk: COL.ink,
    note: `adjusted p = ${r.holm.toFixed(3)}`,
    value: num(r.gap),
  }));

  const closing = state.shown === 3
    ? ["the households are the same, only the half we train on changes"] : [];
  g.selectAll("text.closing").data(closing, (d) => d).join(
    (enter) => enter.append("text").attr("class", "closing sub").attr("opacity", 0)
      .attr("x", FIG.capX).attr("y", 614).text((d) => d),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).call((s) => tx(s).attr("opacity", 1));
}

// ----------------------------------------------------------- chapter seven

function drawPower(state) {
  const g = surface("#fig-power", "power",
    "How often the method finds an effect gap that really is there",
    "a thousand simulations on the real lottery, real households and real take-up");
  const rows = D.power.filter((r) => state.forms.includes(r.form));
  const x = d3.scaleBand()
    .domain(D.power.map((r) => `${r.form}-${r.sd}`))
    .range([110, FIG.w - FIG.m.r]).padding(0.42);
  const y = d3.scaleLinear().domain([0, 100]).range([FIG.h - 128, 116]);
  const names = { constant: "no real gap", linear: "straight line", nonlinear: "curved" };

  axisY(g, y, 96, (v) => v + "%");
  zeroRule(g, 96, FIG.w - FIG.m.r, y(5), y(5));

  g.selectAll("g.legend").data([0]).join(
    (enter) => {
      const key = enter.append("g").attr("class", "legend")
        .attr("transform", "translate(96,92)");
      key.append("line").attr("class", "zero").attr("x1", 0).attr("x2", 20);
      key.append("text").attr("class", "sub").attr("x", 28).attr("y", 4)
        .text("5 per cent, what the test finds when there is nothing to find");
      return key;
    },
  );

  g.selectAll("g.col").data(rows, (r) => `${r.form}-${r.sd}`).join(
    (enter) => {
      const col = enter.append("g").attr("class", "col").attr("opacity", 0);
      col.append("rect").attr("y", y(0)).attr("height", 0);
      col.append("text").attr("class", "val").attr("text-anchor", "middle");
      col.append("text").attr("class", "ax size").attr("text-anchor", "middle");
      col.append("text").attr("class", "sub shape").attr("text-anchor", "middle");
      return col;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (r) {
    const col = d3.select(this);
    const key = `${r.form}-${r.sd}`;
    const centre = x(key) + x.bandwidth() / 2;
    tx(col).attr("opacity", 1);
    tx(col.select("rect"))
      .attr("x", x(key)).attr("width", x.bandwidth())
      .attr("y", y(r.rejection)).attr("height", y(0) - y(r.rejection))
      .attr("fill", r.sd === 0 ? COL.steel : COL.navy);
    tx(col.select("text.val")).attr("x", centre).attr("y", y(r.rejection) - 11);
    col.select("text.val").text(num(r.rejection, 1) + "%");
    tx(col.select("text.size")).attr("x", centre).attr("y", FIG.h - 100);
    col.select("text.size").text(r.sd === 0 ? "none" : `${num(r.sd, 2)} visits`);
    tx(col.select("text.shape")).attr("x", centre).attr("y", FIG.h - 78);
    col.select("text.shape").text(names[r.form]);
  });

  g.selectAll("text.axis-x-label").data([0]).join(
    (enter) => enter.append("text").attr("class", "ax axis-x-label")
      .attr("text-anchor", "middle")
      .attr("x", (110 + FIG.w - FIG.m.r) / 2).attr("y", FIG.h - 40)
      .text("size of the effect gap we planted in the data"),
  );
}

// ----------------------------------------------------------- chapter eight

function drawMissing(state) {
  if (state.view === "coding") {
    const g = surface("#fig-missing", "coding", "Four ways to handle the blank answers",
      "change in out of pocket spending per person offered the chance");
    const rows = D.coding;
    const values = rows.flatMap((r) => [r.low, r.high, 0]);
    const x = d3.scaleLinear().domain(d3.extent(values)).nice()
      .range([FIG.m.l + 80, FIG.w - FIG.m.r]);
    const y = d3.scalePoint().domain(rows.map((r) => r.rule))
      .range([210, 490]).padding(0.6);
    zeroRule(g, x(0), x(0), 170, 525);
    axisX(g, x, 545, (v) => money(v), "change in dollars");
    intervalRows(g, rows, (r) => r.rule, (r) => ({
      y: y(r.rule), at: x(r.estimate), low: x(r.low), high: x(r.high),
      colour: r === rows[0] ? COL.navy : COL.steel,
      label: r.rule, labelX: FIG.m.l + 64,
      labelInk: r === rows[0] ? COL.ink : COL.gray,
      value: money(r.estimate),
    }));
    g.selectAll("text.closing").data([0]).join(
      (enter) => enter.append("text").attr("class", "closing sub")
        .attr("x", FIG.narrow ? FIG.capX : FIG.m.l + 64).attr("y", 625)
        .text("all four keep the saving, and all four keep a wide interval"),
    );
    return;
  }

  const key = state.subset === "nonresponse"
    ? "survey_nonresponse|positive_weight_sample"
    : "respondent_total_amount_missing|respondents";
  const slope = D.delta_slope[key];
  const tip = D.tipping.find((r) => (state.subset === "nonresponse"
    ? r.subset === "survey_nonresponse"
    : r.subset === "respondent_total_amount_missing"));
  const g = surface("#fig-missing", "delta",
    state.subset === "nonresponse"
      ? "If the people who never answered spent more"
      : "If the people who left the total blank spent more",
    "drag the handle to change what we assume about them");

  const maxDelta = state.subset === "nonresponse" ? 120 : 1400;
  const x = d3.scaleLinear().domain([0, maxDelta]).range([120, FIG.w - FIG.m.r]);
  const at = (delta, part) => slope[part][0] * delta + slope[part][1];
  const sample = d3.range(0, maxDelta + 1, maxDelta / 120);
  const span = sample.flatMap((d) => [at(d, "low"), at(d, "high")]);
  const y = d3.scaleLinear().domain(d3.extent(span)).nice().range([FIG.h - 136, 118]);

  axisY(g, y, 104, (v) => money(v), 6);
  axisX(g, x, FIG.h - 118, (v) => money(v),
    "extra dollars we assume the missing selected people spent");

  const area = d3.area().x((d) => x(d)).y0((d) => y(at(d, "low")))
    .y1((d) => y(at(d, "high")));
  const path = d3.line().x((d) => x(d)).y((d) => y(at(d, "estimate")));
  g.selectAll("path.band").data([sample]).join(
    (enter) => enter.append("path").attr("class", "band").attr("fill", COL.faint),
  ).call((s) => tx(s).attr("d", area));
  g.selectAll("path.mid").data([sample]).join(
    (enter) => enter.append("path").attr("class", "mid").attr("fill", "none")
      .attr("stroke", COL.navy).attr("stroke-width", 2),
  ).call((s) => tx(s).attr("d", path));
  zeroRule(g, x(0), x(maxDelta), y(0), y(0));

  const marks = [
    { key: "upper", v: tip.zero_upper, label: "interval touches zero here", ink: COL.gray },
    { key: "point", v: tip.zero_point, label: "saving gone here", ink: COL.ink },
  ].filter((m) => m.v != null && m.v <= maxDelta);
  g.selectAll("g.mark").data(marks, (m) => m.key).join(
    (enter) => {
      const mark = enter.append("g").attr("class", "mark").attr("opacity", 0);
      mark.append("line").attr("stroke", COL.steel).attr("stroke-dasharray", "2 4");
      mark.append("text").attr("class", "sub");
      return mark;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (m) {
    const mark = d3.select(this);
    tx(mark).attr("opacity", 1);
    tx(mark.select("line"))
      .attr("x1", x(m.v)).attr("x2", x(m.v)).attr("y1", 118).attr("y2", FIG.h - 136);
    tx(mark.select("text")).attr("x", x(m.v) + 8).attr("y", 138).attr("fill", m.ink);
    mark.select("text").text(`${money(m.v)}, ${m.label}`);
  });

  const marker = g.selectAll("circle.handle-dot").data([0]).join(
    (enter) => enter.append("circle").attr("class", "handle-dot").attr("r", 6)
      .attr("fill", "#fff").attr("stroke", COL.navy).attr("stroke-width", 2.4),
  );
  const readout = g.selectAll("text.readout").data([0]).join(
    (enter) => enter.append("text").attr("class", "readout val")
      .attr("x", 104).attr("y", 86),
  );
  const place = (delta) => {
    const value = at(delta, "estimate");
    marker.attr("cx", x(delta)).attr("cy", y(value));
    readout.text(`assume ${money(delta)} more: estimate ${money(value, 2)}`
      + (at(delta, "high") > 0 ? ", interval now crosses zero" : ""));
  };
  place(state.delta || 0);
  d3.select("#fig-missing").select("svg").node().__place = place;
}


// ------------------------------------------------------------ chapter nine

// the chain from an offer to an outcome. the chapter walks along it saying
// where the lottery gives a sharp answer and where it does not.
function drawPolicy(state) {
  const g = surface("#fig-policy", "policy", "Where the lottery answers sharply",
    "and where it leaves the question open");
  // four boxes side by side have no room on a phone, so there the chain runs
  // down the figure instead of across it
  const n = FIG.narrow;
  const w = n ? 500 : 130, h = n ? 68 : 86;
  const step = n ? 100 : 210;
  const top = n ? 160 : 200;
  const stages = [
    { key: "offer", label: "Offered the", label2: "chance to apply" },
    { key: "apply", label: "Completes the", label2: "application" },
    { key: "enrol", label: "Enrolled in", label2: "Medicaid" },
    { key: "use", label: "Care used,", label2: "bills paid" },
  ].map((d, i) => ({ ...d,
    x: n ? 170 : 40 + i * step,
    y: n ? top + i * step : top }));
  const focus = state.focus || [];

  g.selectAll("g.stage").data(stages, (d) => d.key).join(
    (enter) => {
      const box = enter.append("g").attr("class", "stage");
      box.append("rect").attr("rx", 3).attr("width", w).attr("height", h)
        .attr("fill", "#fff");
      box.append("text").attr("class", "lab").attr("text-anchor", "middle")
        .style("font-weight", 600);
      box.append("text").attr("class", "lab second").attr("text-anchor", "middle")
        .style("font-weight", 600);
      return box;
    },
  ).each(function (d) {
    const box = d3.select(this);
    const live = focus.includes(d.key);
    box.select("rect").attr("x", d.x).attr("y", d.y)
      .attr("width", w).attr("height", h);
    tx(box.select("rect"))
      .attr("stroke", live ? COL.navy : COL.steel)
      .attr("stroke-width", live ? 1.8 : 1);
    box.select("text.lab").attr("x", d.x + w / 2)
      .attr("y", d.y + (n ? 28 : 37)).text(d.label);
    box.select("text.second").attr("x", d.x + w / 2)
      .attr("y", d.y + (n ? 54 : 57)).text(d.label2);
    shrinkToFit(box.selectAll("text"), w - 18);
    tx(box.selectAll("text")).attr("fill", live ? COL.ink : COL.gray);
  });

  const links = [
    { key: "a", from: 0, to: 1 },
    { key: "b", from: 1, to: 2 },
    { key: "c", from: 2, to: 3 },
  ];
  g.selectAll("g.link").data(links, (d) => d.key).join(
    (enter) => {
      const link = enter.append("g").attr("class", "link");
      link.append("line");
      link.append("path");
      return link;
    },
  ).each(function (d) {
    const link = d3.select(this);
    const from = stages[d.from], to = stages[d.to];
    const live = focus.includes(from.key) && focus.includes(to.key);
    // down the page on a phone, across it on a wide screen
    const x1 = n ? from.x + w / 2 : from.x + w;
    const x2 = n ? x1 : to.x;
    const y1 = n ? from.y + h + 6 : from.y + h / 2;
    const y2 = n ? to.y : from.y + h / 2;
    link.select("line").attr("x1", n ? x1 : x1 + 6).attr("y1", y1)
      .attr("x2", n ? x2 : x2 - 10).attr("y2", n ? y2 - 10 : y2);
    link.select("path").attr("d", n
      ? `M${x2},${y2} L${x2 - 5},${y2 - 10} L${x2 + 5},${y2 - 10} Z`
      : `M${x2},${y2} L${x2 - 10},${y2 - 5} L${x2 - 10},${y2 + 5} Z`);
    tx(link.select("line")).attr("stroke", live ? COL.navy : COL.steel)
      .attr("stroke-width", live ? 1.8 : 1.2);
    tx(link.select("path")).attr("fill", live ? COL.navy : COL.steel);
  });

  // the band marks the stretch of the chain the current step is about
  const band = state.band;
  g.selectAll("rect.band").data(band ? [band] : [], (d) => d.key).join(
    (enter) => enter.append("rect").attr("class", "band").attr("opacity", 0)
      .attr("rx", 3).attr("fill", COL.faint),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d) {
    const from = stages.find((s) => s.key === d.from);
    const to = stages.find((s) => s.key === d.to);
    tx(d3.select(this)).attr("opacity", 1)
      .attr("x", (n ? from.x : from.x) - 16)
      .attr("width", (n ? w : to.x + w - from.x) + 32)
      .attr("y", (n ? from.y : top) - (n ? 12 : 40))
      .attr("height", n ? to.y + h - from.y + 24 : h + 80);
  }).lower();

  const caption = state.caption || "";
  g.selectAll("text.caption").data([caption], (d) => d).join(
    (enter) => enter.append("text").attr("class", "caption sub").attr("opacity", 0)
      .attr("x", n ? FIG.capX : 40).attr("y", n ? 120 : 150)
      .attr("fill", COL.ink).text((d) => d),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).call((s) => tx(s).attr("opacity", 1));

  const notes = state.notes || [];
  g.selectAll("g.point").data(notes, (d) => d.t).join(
    (enter) => {
      const row = enter.append("g").attr("class", "point").attr("opacity", 0);
      row.append("circle").attr("r", 3).attr("cx", n ? 8 : 46);
      row.append("text").attr("class", "lab").attr("x", n ? 26 : 62);
      return row;
    },
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).each(function (d, i) {
    const row = d3.select(this);
    const y = (n ? 580 : 400) + i * (n ? 42 : 38);
    tx(row).attr("opacity", 1);
    settle(row.select("circle"), { cy: y - 5 });
    row.select("circle").attr("fill", d.firm === false ? COL.steel : COL.navy);
    settle(row.select("text"), { y });
    row.select("text").attr("fill", d.firm === false ? COL.gray : COL.ink).text(d.t);
  });

  const foot = state.foot || "";
  g.selectAll("text.foot").data([foot], (d) => d).join(
    (enter) => enter.append("text").attr("class", "foot sub").attr("opacity", 0)
      .attr("x", n ? FIG.capX : 40).attr("y", n ? 706 : 672).text((d) => d),
    (update) => update,
    (exit) => exit.call((s) => tx(s).attr("opacity", 0).remove()),
  ).call((s) => tx(s).attr("opacity", 1));
}

// --------------------------------------------------------------- the story

const ACTS = {
  list: {
    label: "The list",
    draw: drawList,
    steps: [
      { h: "Far more people wanted in than there was room for",
        p: `Oregon had closed its adult Medicaid programme to new enrolment in 2004. When it
            reopened a limited number of places in 2008, it asked people to put their names on a
            list and then drew from that list at random. The public use files cover
            <b>${count(0)}</b> people.`,
        run: (s) => { s.stage = 0; } },
      { h: "Most of them were sent a survey a year later",
        p: `A year after the draw the study mailed a long survey about care, bills and health.
            It went to <b>${count(0)}</b> people, with the same questions for people who had been
            drawn and people who had not.`,
        run: (s) => { s.stage = 1; } },
      { h: "Just under a third of the list answered",
        p: `The answers that could be weighted back to the mailing came from
            <b>${count(0)}</b> people. Because the draw was random, the two arms of that group
            look alike on everything we can measure from the lottery list.`,
        note: "All the figures on this page use survey weights and cluster standard errors on household, because the lottery drew households rather than individuals.",
        run: (s) => { s.stage = 2; } },
    ],
  },

  winning: {
    label: "What winning meant",
    draw: drawWinning,
    steps: [
      { h: "Winning did not come with a card in the post",
        p: `Being drawn gave the household the right to <i>apply</i>. People still had to send
            back a form, prove their income and finish the paperwork. Plenty of them never did.`,
        run: (s) => { s.stage = 0; } },
      { h: "It raised enrolment by about thirty points",
        p: `Among survey respondents, being drawn raised the chance of being enrolled in the
            programme by <b>${pp(0)}</b>. Everything else on this page has to be read against
            that number.`,
        run: (s) => { s.stage = 1; } },
      { h: "So every result has two readings",
        p: `One is the effect of being offered the chance, averaged over everybody who was drawn,
            including the many who never enrolled. The other is the effect on the people who
            actually enrolled. The second is the first scaled up by take-up.`,
        note: "Economists call the first an intention to treat effect and the second a local average treatment effect. We use the lottery as an instrument for enrolment.",
        run: (s) => { s.stage = 2; } },
    ],
  },

  average: {
    label: "What changed",
    draw: drawAverage,
    steps: [
      { h: "People used more care",
        p: `Being offered the chance to apply added <b>${num(0)}</b> office visits over six
            months, against a control group average of <b>${num(0)}</b>.`,
        run: (s) => {
          s.rows = ["doc_num_mod_12m"]; s.unit = "visits"; s.perEnrollee = false;
        } },
      { h: "Per enrolled person it is about one more visit",
        p: `Scaling that up by take-up gives <b>${num(0)}</b> extra visits for each person who
            actually enrolled. Roughly one more trip to a doctor in half a year.`,
        run: (s) => { s.perEnrollee = true; } },
      { h: "Their own spending fell",
        p: `Out of pocket spending over six months fell by <b>${money(0)}</b> per person offered
            the chance, and by <b>${money(0)}</b> per enrolled person. The interval is wide, and
            the last chapter of this page is about how fragile that number turns out to be.`,
        run: (s) => {
          s.rows = ["oop_clean"]; s.unit = "dollars"; s.perEnrollee = false;
        } },
      { h: "And the financial pressure eased",
        p: `Fewer people reported borrowing money or skipping other bills to pay for care, and
            fewer reported owing money to a provider. More said their medical needs were met.`,
        run: (s) => {
          s.rows = ["cost_any_oop_12m", "cost_borrow_12m", "cost_any_owe_12m",
            "needmet_med_cor_12m"];
          s.unit = "points"; s.perEnrollee = false;
        } },
    ],
  },

  snap: {
    label: "Who responded",
    draw: drawSnap,
    steps: [
      { h: "One group responded about three times as much",
        p: `Split the sample by whether someone was already receiving food assistance before the
            draw. People who were show <b>${num(0)}</b> extra visits, people who were not show
            <b>${num(0)}</b>.`,
        run: (s) => { s.stage = 0; } },
      { h: "A response is take-up times effect",
        p: `That gap can come from two places. Either more of them enrolled, or enrolling did
            more for them. The response is simply one multiplied by the other, so we can look at
            each piece on its own.`,
        run: (s) => { s.stage = 1; } },
      { h: "Most of the gap is take-up",
        p: `The food assistance group enrolled at nearly twice the rate. Once enrolled, the two
            groups look much more alike, and the difference between them is not something the
            data can pin down.`,
        note: "The take-up gap survives a multiplicity adjustment across the twelve subgroup tests we run, three characteristics by four outcomes. The gap per enrolled person does not come close.",
        run: (s) => { s.stage = 2; } },
    ],
  },

  machine: {
    label: "Letting a machine look",
    draw: drawMachine,
    steps: [
      { h: "Instead of picking groups, let a method pick them",
        p: `We gave three methods the same fifteen things we knew about people before the draw,
            trained each on a random half of the households, and asked it to rank the other half
            by how much it thought the lottery would help them.`,
        run: (s) => { s.outcome = "doc"; s.methods = ["interaction"]; } },
      { h: "The simple model found a pattern",
        p: `The linear interaction model's quarters line up: the quarter it expected to respond
            least shows the least, the quarter it expected to respond most shows the most. The
            difference is <b>${num(0)}</b> visits, and it survives adjustment.`,
        run: (s) => { s.methods = ["interaction"]; } },
      { h: "The two forests found nothing",
        p: `The same exercise with a causal forest and with a doubly robust learner gives flat
            lines and large p values. All three saw the same data, and only the
            simplest one found anything.`,
        run: (s) => { s.methods = ["interaction", "causal_forest", "dr_learner"]; } },
      { h: "For spending, nothing at all",
        p: `No method separates people by how much their spending changes. The quarters sit on
            top of each other with intervals hundreds of dollars wide.`,
        run: (s) => { s.outcome = "oop"; } },
    ],
  },

  splits: {
    label: "Testing the finding",
    draw: drawSplits,
    steps: [
      { h: "The split is itself a coin flip",
        p: `Which households train the model and which test it was decided at random. If the
            pattern is real it should not care much which flip we got.`,
        run: (s) => { s.shown = 1; } },
      { h: "A second flip",
        p: `Repeating the whole exercise with a different random split cuts the difference to
            <b>${num(0)}</b> visits and the adjusted p value goes to one.`,
        run: (s) => { s.shown = 2; } },
      { h: "And a third",
        p: `The third split sits in between and is also far from significant. The honest reading
            is that we found a pattern in one draw of the cards and could not find it again.`,
        note: "We report the first split as the primary analysis because it was fixed before we looked, and we report the other two in full rather than choosing between them.",
        run: (s) => { s.shown = 3; } },
    ],
  },

  power: {
    label: "What we could have seen",
    draw: drawPower,
    steps: [
      { h: "Maybe the methods are not the problem",
        p: `A flat result can mean there is nothing there, or it can mean the study is too small
            to see it. To tell those apart we planted effect gaps of a known size in the real
            data and ran the whole pipeline a thousand times on each.`,
        run: (s) => { s.forms = ["constant"]; } },
      { h: "A moderate gap is found about four times in ten",
        p: `With a real spread in effects of 0.15 visits, the test picks it up
            <b>${num(0, 1)}</b> per cent of the time. Six times out of ten a real pattern of
            that size goes unseen.`,
        run: (s) => { s.forms = ["constant", "linear", "nonlinear"]; } },
      { h: "It takes a large gap before detection is reliable",
        p: `Double the spread and detection rises above nine in ten. So the flat results rule
            out large differences in effect and say very little about moderate ones.`,
        note: "The simulations keep the real lottery, the real households and the real take-up, and only replace the outcome. The intervals cover the planted gap about 94 per cent of the time, so the machinery is working.",
        run: (s) => { s.forms = ["constant", "linear", "nonlinear"]; } },
    ],
  },

  missing: {
    label: "The soft spot",
    draw: drawMissing,
    steps: [
      { h: "A thousand people skipped the spending question",
        p: `Of the people who answered the survey, <b>${count(0)}</b> left the out of pocket
            total blank, and <b>${count(0)}</b> of those had just said they spent something. A
            blank is not a zero.`,
        run: (s) => { s.view = "coding"; } },
      { h: "Reasonable coding rules all point the same way",
        p: `Dropping the partial answers, capping the very large totals instead of dropping them,
            or reading blanks as zero all leave a saving somewhere between
            <b>${money(0)}</b> and <b>${money(0)}</b>.`,
        run: (s) => { s.view = "coding"; } },
      { h: "Now assume those people spent more than our model thinks",
        p: `This is the same estimate, recomputed while we assume the blank answers hide extra
            spending among the people who were drawn. Drag the handle. The saving holds until the
            assumption reaches roughly <b>${money(0)}</b>.`,
        slider: { subset: "blank", max: 1400, step: 10 },
        run: (s) => { s.view = "delta"; s.subset = "blank"; s.delta = 0; } },
      { h: "The people who never answered are the real worry",
        p: `Thousands of people never returned the survey at all. Here the same exercise bites
            much faster: about <b>${money(0)}</b> of hidden spending removes the saving, and
            about <b>${money(0)}</b> is enough for the interval to touch zero.`,
        slider: { subset: "nonresponse", max: 120, step: 1 },
        note: "This is a pattern mixture sensitivity analysis. The adjusted estimate is a straight line in the assumed departure, which is why one threshold describes the whole picture.",
        run: (s) => { s.view = "delta"; s.subset = "nonresponse"; s.delta = 0; } },
      { h: "Which is why we lead with take-up",
        p: `The visit results hold up under every one of these checks. The spending result does
            not, and our conclusion says so.`,
        run: (s) => { s.view = "delta"; s.subset = "nonresponse"; s.delta = 0; } },
    ],
  },
  policy: {
    label: "What it means",
    draw: drawPolicy,
    steps: [
      { h: "Insurance can raise visits for two different reasons",
        p: `Coverage lowers the price at the point of care, and it lowers the cash a household
            needs on hand to get treated. Both push visits up, and the same person can respond
            to both. The lottery moved coverage and nothing else, so it cannot tell us how much
            of the rise came from which.`,
        run: (s) => { s.focus = ["enrol", "use"]; s.band = { key: "use", from: "enrol", to: "use" };
          s.caption = "The lottery moved coverage only.";
          s.notes = [{ t: "A lower price at the point of care raises demand" },
            { t: "Lower cash up front makes care possible for a tight household" },
            { t: "Nothing here separates the two", firm: false }];
          s.foot = ""; } },
      { h: "The groups part company at the application",
        p: `Adults who had been on SNAP enrolled at nearly twice the rate, and that gap is
            measured sharply. Once enrolled, the two groups look much alike, and the difference
            between them is not something this data can pin down
            (<b>${pval(0)}</b>).`,
        run: (s) => { s.focus = ["offer", "apply", "enrol"];
          s.band = { key: "apply", from: "offer", to: "enrol" };
          s.caption = "This is the stretch where the groups differ.";
          s.notes = [{ t: "Take-up gap: measured sharply" },
            { t: "Effect per enrolled person: too imprecise to call", firm: false }];
          s.foot = ""; } },
      { h: "So the lever is the application, not the insurance",
        p: `If an offer reaches some eligible adults less well than others, raising their
            enrolment changes who ends up benefiting, even when the insurance itself is
            identical. Simpler application forms, help filling them in and targeted outreach are
            the usual candidates.`,
        note: "Our design does not vary any of those levers, so this is where the evidence points, not something it tests. Prior SNAP is a marker of experience, eligibility and need rather than a cause.",
        run: (s) => { s.focus = ["offer", "apply"];
          s.band = { key: "apply", from: "offer", to: "apply" };
          s.caption = "Candidate levers all sit before enrolment.";
          s.notes = [{ t: "Simpler applications" }, { t: "Help completing them" },
            { t: "Outreach aimed at groups that enrol least" },
            { t: "None of these is varied by the lottery", firm: false }];
          s.foot = ""; } },
      { h: "What this experiment cannot settle",
        p: `One state, adults on a waiting list, in 2008, before the ACA expansion. The outcomes
            are first-year answers to a mailed survey. And the lottery offered the right to
            apply, so every number here is the effect of an offer rather than of insurance
            itself.`,
        run: (s) => { s.focus = [];
          s.band = null;
          s.caption = "Limits that travel with every number on this page.";
          s.notes = [{ t: "Oregon, 2008, before the ACA Medicaid expansion", firm: false },
            { t: "First-year outcomes, self-reported by mail", firm: false },
            { t: "Imprecise group contrasts do not rule out real differences", firm: false },
            { t: "The estimates cannot rank groups by welfare gain", firm: false }];
          s.foot = ""; } },
      { h: "Where we would look next",
        p: `The experiment identifies who enrols far more sharply than who benefits. The useful
            next step is to follow the application itself and find where each group drops out of
            it.`,
        run: (s) => { s.focus = ["offer", "apply"];
          s.band = { key: "apply", from: "offer", to: "apply" };
          s.caption = "Sharp on who enrols. Open on who benefits.";
          s.notes = [{ t: "Trace where each group exits the application process" }];
          s.foot = "Finkelstein, Hendren and Luttmer (2019) take up the welfare question directly."; } },
    ],
  },
};

// prose that needs live numbers is filled in once the data has loaded
function fillProse() {
  const s = D.samples;
  const avg = (key) => D.average.find((r) => r.outcome === key);
  const snapRow = (outcome, estimand, group) =>
    D.snap.find((r) => r.outcome === outcome && r.estimand === estimand
      && r.group === group);
  const lean = D.learner.find((r) => r.outcome === "doc"
    && r.method === "interaction" && r.split === "A");
  const second = D.learner.find((r) => r.outcome === "doc"
    && r.method === "interaction" && r.split === "B");
  const blank = D.tipping.find((r) => r.subset === "respondent_total_amount_missing");
  const never = D.tipping.find((r) => r.subset === "survey_nonresponse");
  const coding = D.coding.map((r) => r.estimate);

  const fill = {
    list: [[count(s.public_use_roster)], [count(s.mailed_12m_survey)],
      [count(s.respondents_positive_weight)]],
    winning: [[], [pp(D.first_stage.estimate)], []],
    average: [
      [num(avg("doc_num_mod_12m").itt.estimate), num(avg("doc_num_mod_12m").control_mean)],
      [num(avg("doc_num_mod_12m").iv.estimate)],
      [money(avg("oop_clean").itt.estimate, 2), money(avg("oop_clean").iv.estimate, 2)],
      [],
    ],
    snap: [
      [num(snapRow("doc_num_mod_12m", "ITT", "prior_SNAP").estimate),
        num(snapRow("doc_num_mod_12m", "ITT", "no_prior_SNAP").estimate)],
      [], [],
    ],
    machine: [[], [num(lean.gap)], [], []],
    splits: [[], [num(second.gap)], []],
    power: [[], [num(D.power.find((r) => r.form === "linear" && r.sd === 0.15).rejection, 1)], []],
    missing: [
      [count(s.oop_total_missing), count(s.oop_missing_but_reported_spending)],
      [money(Math.max(...coding.map(Math.abs))), money(Math.min(...coding.map(Math.abs)))],
      [money(blank.zero_point)],
      [money(never.zero_point), money(never.zero_upper)],
      [],
    ],
    policy: [[], [pval(D.snap_tests.doc_num_mod_12m_IV.p)], [], [], []],
  };

  Object.entries(fill).forEach(([chapter, perStep]) => {
    ACTS[chapter].steps.forEach((step, i) => {
      const values = perStep[i] || [];
      let at = 0;
      step.p = step.p.replace(/<b>[^<]*<\/b>/g, (match) =>
        at < values.length ? `<b>${values[at++]}</b>` : match);
    });
  });
}

// --------------------------------------------------------------- the scroll

const STATE = {};
let cards = [];
let current = null;

function build() {
  Object.entries(ACTS).forEach(([chapter, act]) => {
    STATE[chapter] = {};
    const host = d3.select(`[data-steps="${chapter}"]`);
    act.steps.forEach((step, i) => {
      const card = host.append("div").attr("class", "card")
        .attr("data-ch", chapter).attr("data-step", i);
      card.append("h2").text(step.h);
      card.append("p").html(step.p);
      if (step.note) card.append("p").attr("class", "note").text(step.note);
      if (step.slider) {
        const wrap = card.append("div");
        wrap.append("input").attr("type", "range").attr("class", "handle")
          .attr("min", 0).attr("max", step.slider.max)
          .attr("step", step.slider.step).attr("value", 0)
          .attr("aria-label", "extra dollars assumed")
          .on("input", function () {
            const state = STATE.missing;
            state.delta = +this.value;
            const node = document.querySelector("#fig-missing svg");
            if (node && node.__place) node.__place(state.delta);
          });
      }
      cards.push({ chapter, index: i, node: card.node() });
    });
  });
}

// the label at the top of the page names the chapter in view. it also opens
// the list of all of them, so a reader can leave for any chapter without
// scrolling through the ones in between.
function buildMenu() {
  const label = document.getElementById("raillabel");
  const menu = document.getElementById("railmenu");
  const close = () => {
    menu.hidden = true;
    label.setAttribute("aria-expanded", "false");
  };
  Object.entries(ACTS).forEach(([chapter, act], i) => {
    const item = document.createElement("button");
    item.type = "button";
    item.dataset.ch = chapter;
    const n = document.createElement("span");
    n.className = "num";
    n.textContent = i + 1;
    item.append(n, document.createTextNode(act.label));
    item.addEventListener("click", () => {
      close();
      const card = cards.find((c) => c.chapter === chapter && c.index === 0);
      // land the first card of the chapter where the page reads it as current
      const top = card.node.getBoundingClientRect().top + window.scrollY
        - window.innerHeight * 0.45 + 40;
      window.scrollTo({ top, behavior: "smooth" });
    });
    menu.appendChild(item);
  });
  label.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = menu.hidden;
    menu.hidden = !open;
    label.setAttribute("aria-expanded", open ? "true" : "false");
  });
  document.addEventListener("click", (event) => {
    if (!menu.hidden && !menu.contains(event.target)) close();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
}

function activate(entry) {
  if (current && current.chapter === entry.chapter && current.index === entry.index) return;
  cards.forEach((c) => c.node.classList.toggle("on",
    c.chapter === entry.chapter && c.index === entry.index));
  const act = ACTS[entry.chapter];
  const state = STATE[entry.chapter];
  // run every step up to this one so the state is the same whichever way the
  // reader arrived
  for (let i = 0; i <= entry.index; i += 1) act.steps[i].run(state);
  act.draw(state);
  fit(entry.chapter);
  document.getElementById("raillabel").firstChild.nodeValue = act.label;
  document.querySelectorAll("#railmenu button").forEach((b) => {
    b.setAttribute("aria-current", b.dataset.ch === entry.chapter ? "true" : "false");
  });
  current = entry;
}

function onScroll() {
  const target = window.innerHeight * 0.45;
  let best = null;
  let bestDistance = Infinity;
  cards.forEach((c) => {
    const box = c.node.getBoundingClientRect();
    if (box.bottom < 0 || box.top > window.innerHeight) return;
    const distance = Math.abs(box.top + 40 - target);
    if (distance < bestDistance) { bestDistance = distance; best = c; }
  });
  if (best) activate(best);

  const height = document.body.scrollHeight - window.innerHeight;
  const done = height > 0 ? Math.min(window.scrollY / height, 1) : 0;
  d3.select("#railfill").style("width", `${done * 100}%`);
  d3.select(".rail").classed("on", window.scrollY > window.innerHeight * 0.5);
}

let resizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    measureScreen();
    if (!D) return;
    if (!current) { drawCover(); return; }
    drawCover();
    // the labels down the left take a different width on the other side of
    // the breakpoint, so every chart is measured again from scratch
    document.querySelectorAll(".act svg").forEach((node) => {
      delete node.dataset.fitKind;
      node.setAttribute("viewBox", viewbox(FIG.h));
    });
    const held = current;
    current = null;
    activate(held);
  }, 180);
});

// the cover picture: the whole waiting list, with the share who ended up
// enrolled lighting up across it. same unit as the first chapter, one dot for
// fifty people, so the reader already knows how to read it when they arrive
// the three numbers the paper leads with, on the cover so the page opens with
// something to read rather than only a title
function fillHeadline() {
  const visits = D.average.find((r) => r.outcome === "doc_num_mod_12m");
  const spend = D.average.find((r) => r.outcome === "oop_clean");
  const items = [
    { k: "Take-up", v: num(D.first_stage.estimate, 1) + " points",
      p: "the rise in Medicaid enrolment among those drawn" },
    { k: "Office visits", v: "+" + num(visits.iv.estimate),
      p: "over six months, per person who enrolled because of the draw" },
    { k: "Out of pocket", v: "\u2212" + money(Math.abs(spend.iv.estimate)),
      p: "over six months, for the same group" },
  ];
  d3.select("#headline").selectAll("div").data(items).join("div")
    .html((d) => `<dt>${d.k}</dt><dd>${d.v}</dd><p>${d.p}</p>`);
}

function drawCover() {
  const host = d3.select("#coverart");
  const width = host.node().getBoundingClientRect().width || 900;
  const per = 50;
  const dots = Math.round(D.samples.public_use_roster / per);
  // beside the title the block should be about square rather than a thin
  // strip, so the column count comes from the shape we want, not the pixels
  const twoUp = window.matchMedia("(min-width: 60rem)").matches;
  const cols = Math.max(Math.round(Math.sqrt(dots / (twoUp ? 1 : 0.5))), 24);
  const cell = width / cols;
  const rows = Math.ceil(dots / cols);
  const height = rows * cell + 6;
  const share = D.first_stage.estimate / 100;
  const slow = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  host.selectAll("*").remove();
  const svg = host.append("svg")
    .attr("viewBox", `0 0 ${width} ${height}`)
    .attr("preserveAspectRatio", "xMidYMid meet");
  // scattered by a fixed integer hash rather than Math.random, so every
  // reader sees the same picture and the pattern does not band against the
  // number of columns the way an even step or a sine does
  const scatter = (n) => {
    let a = (n + 0x9e3779b9) >>> 0;
    a = Math.imul(a ^ (a >>> 16), 0x21f0aaad) >>> 0;
    a = Math.imul(a ^ (a >>> 15), 0x735a2d97) >>> 0;
    a = (a ^ (a >>> 15)) >>> 0;
    return a / 4294967296;
  };
  // order the dots by the hash and light exactly the right number of them, so
  // the picture shows the take-up rate the caption quotes rather than roughly
  const lit = new Set(d3.range(dots)
    .sort((a, b) => scatter(a) - scatter(b))
    .slice(0, Math.round(dots * share)));
  svg.append("g").selectAll("circle").data(d3.range(dots)).join("circle")
    .attr("cx", (i) => 4 + (i % cols) * cell)
    .attr("cy", (i) => 4 + Math.floor(i / cols) * cell)
    .attr("r", cell * 0.33)
    .attr("fill", COL.light)
    .transition().duration(slow ? 0 : 700)
    .delay((i) => (slow ? 0 : 400 + (i % cols) * 9))
    .attr("fill", (i) => (lit.has(i) ? COL.navy : COL.light));

  d3.select("#covercaption")
    .text(`${count(D.samples.public_use_roster)} people on the list, one dot for fifty. `
      + `The lottery raised the chance of being enrolled by `
      + `${num(D.first_stage.estimate, 1)} points.`);
}

d3.json("data.json").then((loaded) => {
  D = loaded;
  measureScreen();
  fillProse();
  drawCover();
  fillHeadline();
  build();
  buildMenu();
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();
  activate(cards[0]);
}).catch((error) => {
  document.querySelector("main").innerHTML =
    '<p style="padding:4rem 1.5rem">The data file could not be loaded. '
    + 'Run <code>./oregon figures</code> to write web/data.json.</p>';
  console.error(error);
});
