// the scrollytelling story. every number comes out of data.json, which the
// analysis writes from the same tables that make the paper, so the page
// cannot drift away from the published results.

const FIG = { w: 760, h: 520, m: { t: 64, r: 28, b: 54, l: 160 } };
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

function panel(host, title, subtitle) {
  d3.select(host).selectAll("*").remove();
  const svg = d3.select(host).append("svg")
    .attr("viewBox", `0 0 ${FIG.w} ${FIG.h}`)
    .attr("preserveAspectRatio", "xMidYMid meet");
  svg.append("text").attr("class", "ttl").attr("x", 0).attr("y", 22).text(title);
  if (subtitle) {
    svg.append("text").attr("class", "sub").attr("x", 0).attr("y", 41)
      .text(subtitle);
  }
  return svg;
}

// one horizontal estimate with its confidence interval
function interval(g, x, y, row, colour, width = 4.5) {
  const band = g.append("g").attr("opacity", 0);
  band.append("line")
    .attr("x1", x(row.low)).attr("x2", x(row.high))
    .attr("y1", y).attr("y2", y)
    .attr("stroke", colour).attr("stroke-width", 1.4);
  [row.low, row.high].forEach((end) => {
    band.append("line")
      .attr("x1", x(end)).attr("x2", x(end))
      .attr("y1", y - 4).attr("y2", y + 4)
      .attr("stroke", colour).attr("stroke-width", 1.2);
  });
  band.append("circle")
    .attr("cx", x(row.estimate)).attr("cy", y).attr("r", width)
    .attr("fill", colour);
  band.transition().duration(500).attr("opacity", 1);
  return band;
}

function bottomAxis(svg, x, y, format, label) {
  const axis = svg.append("g").attr("class", "axis")
    .attr("transform", `translate(0,${y})`)
    .call(d3.axisBottom(x).ticks(6).tickFormat(format).tickSizeOuter(0));
  axis.selectAll("text").attr("class", "ax");
  if (label) {
    svg.append("text").attr("class", "ax")
      .attr("x", (x.range()[0] + x.range()[1]) / 2).attr("y", y + 38)
      .attr("text-anchor", "middle").text(label);
  }
  return axis;
}

function zeroLine(svg, x, top, bottom) {
  svg.append("line").attr("class", "zero")
    .attr("x1", x(0)).attr("x2", x(0)).attr("y1", top).attr("y2", bottom);
}

// ------------------------------------------------------------- chapter one

function drawList(state) {
  const svg = panel("#fig-list", "Everyone on the 2008 lottery list",
    "one dot stands for fifty people");
  const total = D.samples.public_use_roster;
  const per = 50;
  const dots = Math.round(total / per);
  const cols = 52;
  const cell = 13;
  const left = 36, top = 74;
  const groups = [
    { key: "all", n: total, colour: COL.light },
    { key: "mailed", n: D.samples.mailed_12m_survey, colour: COL.steel },
    { key: "returned", n: D.samples.respondents_positive_weight, colour: COL.navy },
  ];
  const stage = state.stage;
  const shown = groups[Math.min(stage, 2)];
  svg.append("g").selectAll("circle").data(d3.range(dots)).join("circle")
    .attr("cx", (i) => left + (i % cols) * cell)
    .attr("cy", (i) => top + Math.floor(i / cols) * cell)
    .attr("r", 4)
    .attr("fill", COL.faint)
    .transition().duration(420).delay((i) => (i % cols) * 3)
    .attr("fill", (i) => (i < Math.round(shown.n / per) ? shown.colour : COL.faint));

  const rows = Math.ceil(dots / cols);
  let y = top + rows * cell + 34;
  const lines = [
    [`${count(total)} people on the public use list`, COL.steel, 0],
    [`${count(D.samples.mailed_12m_survey)} were sent the one year survey`, COL.steel, 1],
    [`${count(D.samples.respondents_positive_weight)} sent it back and could be weighted`, COL.navy, 2],
  ];
  lines.forEach(([text, colour, at]) => {
    if (stage < at) return;
    const row = svg.append("g").attr("opacity", 0);
    row.append("circle").attr("cx", left + 4).attr("cy", y - 4).attr("r", 4)
      .attr("fill", at === stage ? colour : COL.light);
    row.append("text").attr("class", "lab").attr("x", left + 18).attr("y", y)
      .attr("fill", at === stage ? COL.ink : COL.gray).text(text);
    row.transition().duration(400).attr("opacity", 1);
    y += 22;
  });

  if (stage >= 2) {
    const arms = svg.append("g").attr("opacity", 0);
    arms.append("text").attr("class", "lab").attr("x", left).attr("y", y + 14)
      .attr("fill", COL.ink)
      .text(`${count(D.samples.selected)} of them had been drawn, `
        + `${count(D.samples.controls)} had not`);
    arms.transition().duration(400).attr("opacity", 1);
  }
}

// ------------------------------------------------------------- chapter two

function drawWinning(state) {
  const svg = panel("#fig-winning", "What winning the draw actually did",
    "the lottery moved enrolment, and enrolment is what moved care and bills");
  const fs = D.first_stage;
  const box = (x, y, w, h, label, sub, active) => {
    const g = svg.append("g");
    g.append("rect").attr("x", x).attr("y", y).attr("width", w).attr("height", h)
      .attr("rx", 3)
      .attr("fill", active ? "#fff" : COL.faint)
      .attr("stroke", active ? COL.navy : COL.steel)
      .attr("stroke-width", active ? 1.6 : 1);
    g.append("text").attr("class", "lab").attr("x", x + w / 2).attr("y", y + h / 2 - 4)
      .attr("text-anchor", "middle").attr("fill", COL.ink)
      .style("font-weight", 600).text(label);
    if (sub) {
      g.append("text").attr("class", "sub").attr("x", x + w / 2)
        .attr("y", y + h / 2 + 14).attr("text-anchor", "middle").text(sub);
    }
    return g;
  };
  const arrow = (x1, y1, x2, y2, label, active) => {
    const g = svg.append("g").attr("opacity", active ? 1 : 0.25);
    g.append("line").attr("x1", x1).attr("y1", y1).attr("x2", x2 - 9).attr("y2", y2)
      .attr("stroke", active ? COL.navy : COL.steel)
      .attr("stroke-width", active ? 1.8 : 1.2);
    g.append("path")
      .attr("d", `M${x2},${y2} L${x2 - 9},${y2 - 4.5} L${x2 - 9},${y2 + 4.5} Z`)
      .attr("fill", active ? COL.navy : COL.steel);
    if (label) {
      g.append("text").attr("class", "val").attr("x", (x1 + x2) / 2).attr("y", y1 - 10)
        .attr("text-anchor", "middle").attr("fill", active ? COL.ink : COL.gray)
        .text(label);
    }
    return g;
  };
  const stage = state.stage;
  const mid = 210;
  box(10, mid - 32, 150, 64, "Drawn by lottery", "random", stage >= 0);
  box(300, mid - 32, 150, 64, "Enrolled in Medicaid",
    stage >= 1 ? `+${num(fs.estimate, 1)} points` : "not random", stage >= 1);
  box(590, mid - 76, 160, 60, "Office visits", "in the past year", stage >= 2);
  box(590, mid + 16, 160, 60, "Out of pocket bills", "in the past year", stage >= 2);
  arrow(160, mid, 300, mid, stage >= 1 ? "take-up" : "", stage >= 1);
  arrow(450, mid - 10, 590, mid - 46, "", stage >= 2);
  arrow(450, mid + 10, 590, mid + 46, "", stage >= 2);

  if (stage >= 1) {
    svg.append("text").attr("class", "sub").attr("x", 300).attr("y", mid + 64)
      .text(`${num(fs.estimate, 2)} points, give or take ${num(fs.se, 2)}`);
  }
  if (stage >= 2) {
    const note = svg.append("g").attr("opacity", 0);
    note.append("text").attr("class", "lab").attr("x", 10).attr("y", 400)
      .attr("fill", COL.ink).style("font-weight", 600)
      .text("Two ways to read any result");
    [
      "per person who was offered the chance to apply",
      "per person who actually ended up enrolled",
    ].forEach((text, i) => {
      note.append("text").attr("class", "sub").attr("x", 10).attr("y", 424 + i * 20)
        .text(`• ${text}`);
    });
    note.append("text").attr("class", "sub").attr("x", 10).attr("y", 478)
      .text("the second is the first divided by take-up, so it is always the larger of the two");
    note.transition().duration(450).attr("opacity", 1);
  }
}

// ----------------------------------------------------------- chapter three

function drawAverage(state) {
  const which = state.perEnrollee ? "iv" : "itt";
  const title = state.perEnrollee
    ? "Per person who ended up enrolled"
    : "Per person offered the chance to apply";
  const svg = panel("#fig-average", title,
    "dot is the estimate, line is the 95 per cent interval");
  const visible = D.average.filter((r) => state.rows.includes(r.outcome));
  const spending = state.unit === "dollars";
  const rows = visible.filter((r) =>
    (spending ? r.unit === "dollars" : r.unit !== "dollars"));
  if (!rows.length) return;

  const values = rows.flatMap((r) => [r[which].low, r[which].high, 0]);
  const pad = (d3.max(values) - d3.min(values)) * 0.12;
  const x = d3.scaleLinear()
    .domain([d3.min(values) - pad, d3.max(values) + pad])
    .range([FIG.m.l, FIG.w - FIG.m.r]);
  const y = d3.scalePoint()
    .domain(rows.map((r) => r.outcome))
    .range([90, Math.min(90 + rows.length * 72, FIG.h - 110)])
    .padding(0.6);

  zeroLine(svg, x, 76, y.range()[1] + 30);
  bottomAxis(svg, x, y.range()[1] + 50,
    spending ? ((v) => money(v)) : ((v) => num(v, v % 1 ? 2 : 0)),
    rows[0].unit === "points" ? "change in percentage points"
      : spending ? "change in dollars over twelve months"
        : "change in visits over six months");

  rows.forEach((r) => {
    const at = y(r.outcome);
    svg.append("text").attr("class", "lab").attr("x", FIG.m.l - 14).attr("y", at - 5)
      .attr("text-anchor", "end").attr("fill", COL.ink).text(r.label);
    svg.append("text").attr("class", "sub").attr("x", FIG.m.l - 14).attr("y", at + 11)
      .attr("text-anchor", "end")
      .text(`control group ${spending ? money(r.control_mean)
        : r.unit === "points" ? num(r.control_mean, 1) + " per 100" : num(r.control_mean)}`);
    interval(svg, x, at, r[which], COL.navy);
    svg.append("text").attr("class", "val")
      .attr("x", x(r[which].estimate))
      .attr("y", at - 14).attr("text-anchor", "middle")
      .text(spending ? money(r[which].estimate) : num(r[which].estimate));
  });
}

// ------------------------------------------------------------ chapter four

function drawSnap(state) {
  const svg = panel("#fig-snap", "People already on food assistance, and everyone else",
    "office visits over six months");
  const get = (outcome, estimand, group) =>
    D.snap.find((r) => r.outcome === outcome && r.estimand === estimand
      && r.group === group);
  const arms = [
    { group: "no_prior_SNAP", label: "No prior SNAP", colour: COL.steel },
    { group: "prior_SNAP", label: "Prior SNAP", colour: COL.navy },
  ];
  const stage = state.stage;

  if (stage === 0) {
    const rows = arms.map((a) => ({ ...a, ...get("doc_num_mod_12m", "ITT", a.group) }));
    const x = d3.scaleLinear().domain([-0.05, 0.62]).range([FIG.m.l, FIG.w - FIG.m.r]);
    const y = d3.scalePoint().domain(arms.map((a) => a.group)).range([150, 290]).padding(0.5);
    zeroLine(svg, x, 120, 330);
    bottomAxis(svg, x, 350, (v) => num(v, 1), "extra visits per person offered the chance");
    rows.forEach((r) => {
      svg.append("text").attr("class", "lab").attr("x", FIG.m.l - 14).attr("y", y(r.group) + 4)
        .attr("text-anchor", "end").attr("fill", COL.ink).text(r.label);
      interval(svg, x, y(r.group), r, r.colour);
      svg.append("text").attr("class", "val").attr("x", x(r.estimate)).attr("y", y(r.group) - 14)
        .attr("text-anchor", "middle").text(num(r.estimate));
    });
    svg.append("text").attr("class", "sub").attr("x", FIG.m.l).attr("y", 420)
      .text(`the two differ by a factor of about ${num(
        get("doc_num_mod_12m", "ITT", "prior_SNAP").estimate
        / get("doc_num_mod_12m", "ITT", "no_prior_SNAP").estimate, 1)}`);
    return;
  }

  // the response splits into take-up times effect per enrolled person
  const cols = [
    { key: "response", label: "Visits per person offered", estimand: "ITT",
      outcome: "doc_num_mod_12m", format: (v) => num(v), max: 0.62 },
    { key: "takeup", label: "Share who enrolled", estimand: "FS",
      outcome: "doc_num_mod_12m", format: (v) => num(v, 1) + " pts", max: 44 },
    { key: "effect", label: "Visits per person enrolled", estimand: "IV",
      outcome: "doc_num_mod_12m", format: (v) => num(v), max: 1.9 },
  ];
  const panelWidth = 190;
  cols.forEach((col, i) => {
    if (stage < 2 && col.key === "effect") return;
    const left = 60 + i * (panelWidth + 20);
    const x = d3.scaleLinear().domain([0, col.max]).range([0, panelWidth - 50]);
    svg.append("text").attr("class", "sub").attr("x", left).attr("y", 90)
      .text(col.label);
    arms.forEach((a, j) => {
      const row = get(col.outcome, col.estimand, a.group);
      if (!row) return;
      const top = 120 + j * 92;
      svg.append("rect").attr("x", left).attr("y", top).attr("height", 26)
        .attr("fill", a.colour).attr("width", 0)
        .transition().duration(600).attr("width", Math.max(x(row.estimate), 1));
      svg.append("text").attr("class", "val").attr("x", left).attr("y", top - 7)
        .text(col.format(row.estimate));
      svg.append("text").attr("class", "sub").attr("x", left).attr("y", top + 42)
        .text(a.label);
    });
    if (i < cols.length - 1 && stage >= 2) {
      svg.append("text").attr("class", "ttl").attr("x", left + panelWidth - 34)
        .attr("y", 190).attr("text-anchor", "middle").attr("fill", COL.gray)
        .text(i === 0 ? "=" : "×");
    }
  });

  if (stage >= 2) {
    const tests = [
      ["take-up gap", D.snap_tests.doc_num_mod_12m_ITT.holm, true],
      ["gap per enrolled person", D.snap_tests.doc_num_mod_12m_IV.p, false],
    ];
    svg.append("text").attr("class", "lab").attr("x", 60).attr("y", 380)
      .attr("fill", COL.ink).style("font-weight", 600)
      .text("How sure can we be about each gap");
    tests.forEach(([label, p, sharp], i) => {
      svg.append("text").attr("class", "sub").attr("x", 60).attr("y", 406 + i * 22)
        .attr("fill", sharp ? COL.ink : COL.gray)
        .text(`${label}: p = ${pval(p)}${sharp ? "" : ", which is no evidence of a gap"}`);
    });
  }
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
  const svg = panel("#fig-machine",
    spending ? "Sorted by predicted spending effect"
      : "Sorted by predicted visit effect",
    "each method ranks the held out half, then we measure the real effect in each quarter");
  const methods = state.methods;
  const rows = D.gates.filter((r) => r.outcome === outcome && methods.includes(r.method));
  if (!rows.length) return;
  const values = rows.flatMap((r) => [r.low, r.high, 0]);
  const y = d3.scaleLinear()
    .domain([d3.min(values), d3.max(values)]).nice()
    .range([FIG.h - 120, 86]);
  const width = (FIG.w - 70) / methods.length;

  methods.forEach((method, i) => {
    const left = 54 + i * width;
    const x = d3.scalePoint().domain([1, 2, 3, 4])
      .range([left + 22, left + width - 40]).padding(0.4);
    const own = rows.filter((r) => r.method === method);
    const split = D.learner.find((r) => r.outcome === outcome
      && r.method === method && r.split === "A");

    svg.append("text").attr("class", "sub").attr("x", left).attr("y", 72)
      .attr("fill", COL.ink).text(METHOD_LABEL[method]);
    svg.append("line").attr("class", "zero")
      .attr("x1", left).attr("x2", left + width - 30)
      .attr("y1", y(0)).attr("y2", y(0));

    const line = d3.line().x((r) => x(r.quartile)).y((r) => y(r.estimate));
    svg.append("path").datum(own.slice().sort((a, b) => a.quartile - b.quartile))
      .attr("fill", "none").attr("stroke", COL.light).attr("stroke-width", 1.4)
      .attr("d", line);
    own.forEach((r) => {
      const at = x(r.quartile);
      svg.append("line").attr("x1", at).attr("x2", at)
        .attr("y1", y(r.low)).attr("y2", y(r.high))
        .attr("stroke", COL.steel).attr("stroke-width", 1.2);
      svg.append("circle").attr("cx", at).attr("cy", y(r.estimate)).attr("r", 4)
        .attr("fill", COL.navy);
      svg.append("text").attr("class", "ax").attr("x", at).attr("y", FIG.h - 96)
        .attr("text-anchor", "middle").text(r.quartile);
    });
    svg.append("text").attr("class", "ax").attr("x", left + (width - 30) / 2)
      .attr("y", FIG.h - 74).attr("text-anchor", "middle")
      .text("quarter of predicted effect");
    if (split) {
      svg.append("text").attr("class", "sub").attr("x", left).attr("y", FIG.h - 40)
        .attr("fill", split.holm < 0.05 ? COL.ink : COL.gray)
        .text(`adjusted p = ${split.holm.toFixed(3)}`);
      svg.append("text").attr("class", "sub").attr("x", left).attr("y", FIG.h - 22)
        .text(`top minus bottom ${spending ? money(split.gap) : num(split.gap)}`);
    }
  });

  const axis = svg.append("g").attr("class", "axis")
    .attr("transform", "translate(50,0)")
    .call(d3.axisLeft(y).ticks(5)
      .tickFormat(spending ? ((v) => money(v)) : ((v) => num(v, 1))));
  axis.selectAll("text").attr("class", "ax");
}

// ------------------------------------------------------------- chapter six

function drawSplits(state) {
  const svg = panel("#fig-splits", "The same method, three different coin flips",
    "top quarter minus bottom quarter, office visits, linear interaction model");
  const rows = D.learner
    .filter((r) => r.outcome === "doc" && r.method === "interaction")
    .sort((a, b) => a.split.localeCompare(b.split))
    .slice(0, state.shown);
  const all = D.learner.filter((r) => r.outcome === "doc" && r.method === "interaction");
  const values = all.flatMap((r) => [r.gap_low, r.gap_high, 0]);
  const x = d3.scaleLinear().domain(d3.extent(values)).nice()
    .range([FIG.m.l, FIG.w - FIG.m.r]);
  const y = d3.scalePoint().domain(["A", "B", "C"]).range([140, 320]).padding(0.6);
  zeroLine(svg, x, 110, 350);
  bottomAxis(svg, x, 370, (v) => num(v, 1), "difference in visits");
  const names = { A: "First split", B: "Second split", C: "Third split" };
  rows.forEach((r) => {
    const at = y(r.split);
    svg.append("text").attr("class", "lab").attr("x", FIG.m.l - 14).attr("y", at + 4)
      .attr("text-anchor", "end").attr("fill", COL.ink).text(names[r.split]);
    interval(svg, x, at,
      { estimate: r.gap, low: r.gap_low, high: r.gap_high },
      r.holm < 0.05 ? COL.navy : COL.steel);
    svg.append("text").attr("class", "val").attr("x", x(r.gap)).attr("y", at - 14)
      .attr("text-anchor", "middle").text(num(r.gap));
    svg.append("text").attr("class", "sub").attr("x", FIG.m.l - 14).attr("y", at + 22)
      .attr("text-anchor", "end")
      .attr("fill", r.holm < 0.05 ? COL.ink : COL.gray)
      .text(`adjusted p = ${r.holm.toFixed(3)}`);
  });
  if (state.shown === 3) {
    svg.append("text").attr("class", "sub").attr("x", FIG.m.l).attr("y", 440)
      .text("the households are the same, only the half we train on changes");
  }
}

// ----------------------------------------------------------- chapter seven

function drawPower(state) {
  const svg = panel("#fig-power",
    "How often the method finds an effect gap that really is there",
    "a thousand simulations on the real lottery, real households and real take-up");
  const rows = D.power.filter((r) => state.forms.includes(r.form));
  const x = d3.scaleBand()
    .domain(rows.map((r) => `${r.form}-${r.sd}`))
    .range([FIG.m.l - 60, FIG.w - FIG.m.r]).padding(0.45);
  const y = d3.scaleLinear().domain([0, 100]).range([FIG.h - 110, 90]);
  const axis = svg.append("g").attr("class", "axis")
    .attr("transform", `translate(${FIG.m.l - 76},0)`)
    .call(d3.axisLeft(y).ticks(5).tickFormat((v) => v + "%"));
  axis.selectAll("text").attr("class", "ax");
  svg.append("line").attr("class", "zero")
    .attr("x1", FIG.m.l - 76).attr("x2", FIG.w - FIG.m.r)
    .attr("y1", y(5)).attr("y2", y(5));
  // the bars reach across the five per cent line, so the note for it sits
  // up by the title with its own dash rather than on the line itself
  const key = svg.append("g").attr("transform", `translate(${FIG.m.l - 76},72)`);
  key.append("line").attr("x1", 0).attr("x2", 18).attr("class", "zero");
  key.append("text").attr("class", "sub").attr("x", 26).attr("y", 4)
    .text("5 per cent, what the test finds when there is nothing to find");

  const names = { constant: "no real gap", linear: "straight line", nonlinear: "curved" };
  rows.forEach((r) => {
    const key = `${r.form}-${r.sd}`;
    svg.append("rect").attr("x", x(key)).attr("width", x.bandwidth())
      .attr("y", y(0)).attr("height", 0)
      .attr("fill", r.sd === 0 ? COL.steel : COL.navy)
      .transition().duration(600)
      .attr("y", y(r.rejection)).attr("height", y(0) - y(r.rejection));
    svg.append("text").attr("class", "val")
      .attr("x", x(key) + x.bandwidth() / 2).attr("y", y(r.rejection) - 9)
      .attr("text-anchor", "middle").text(num(r.rejection, 1) + "%");
    svg.append("text").attr("class", "ax")
      .attr("x", x(key) + x.bandwidth() / 2).attr("y", FIG.h - 88)
      .attr("text-anchor", "middle")
      .text(r.sd === 0 ? "none" : `${num(r.sd, 2)} SD`);
    svg.append("text").attr("class", "sub")
      .attr("x", x(key) + x.bandwidth() / 2).attr("y", FIG.h - 70)
      .attr("text-anchor", "middle").text(names[r.form]);
  });
  svg.append("text").attr("class", "ax")
    .attr("x", (FIG.m.l - 76 + FIG.w - FIG.m.r) / 2).attr("y", FIG.h - 36)
    .attr("text-anchor", "middle")
    .text("size of the effect gap we planted in the data");
}

// ----------------------------------------------------------- chapter eight

function drawMissing(state) {
  if (state.view === "coding") {
    const svg = panel("#fig-missing", "Four ways to handle the blank answers",
      "change in out of pocket spending per person offered the chance");
    const rows = D.coding;
    const values = rows.flatMap((r) => [r.low, r.high, 0]);
    const x = d3.scaleLinear().domain(d3.extent(values)).nice()
      .range([FIG.m.l + 70, FIG.w - FIG.m.r]);
    const y = d3.scalePoint().domain(rows.map((r) => r.rule))
      .range([130, 330]).padding(0.6);
    zeroLine(svg, x, 100, 360);
    bottomAxis(svg, x, 380, (v) => money(v), "change in dollars");
    rows.forEach((r, i) => {
      const at = y(r.rule);
      svg.append("text").attr("class", "lab").attr("x", FIG.m.l + 56).attr("y", at + 4)
        .attr("text-anchor", "end").attr("fill", i === 0 ? COL.ink : COL.gray)
        .text(r.rule);
      interval(svg, x, at, r, i === 0 ? COL.navy : COL.steel);
      svg.append("text").attr("class", "val").attr("x", x(r.estimate)).attr("y", at - 14)
        .attr("text-anchor", "middle").text(money(r.estimate));
    });
    svg.append("text").attr("class", "sub").attr("x", FIG.m.l + 56).attr("y", 440)
      .text("all four keep the saving, and all four keep a wide interval");
    return;
  }

  const key = state.subset === "nonresponse"
    ? "survey_nonresponse|positive_weight_sample"
    : "respondent_total_amount_missing|respondents";
  const line = D.delta_slope[key];
  const tip = D.tipping.find((r) => state.subset === "nonresponse"
    ? r.subset === "survey_nonresponse"
    : r.subset === "respondent_total_amount_missing");
  const svg = panel("#fig-missing",
    state.subset === "nonresponse"
      ? "If the people who never answered spent more"
      : "If the people who left the total blank spent more",
    "drag the handle to change what we assume about them");
  const maxDelta = state.subset === "nonresponse" ? 120 : 1400;
  const x = d3.scaleLinear().domain([0, maxDelta]).range([FIG.m.l - 60, FIG.w - FIG.m.r]);
  const at = (delta, part) => line[part][0] * delta + line[part][1];
  const ys = d3.range(0, maxDelta + 1, maxDelta / 60)
    .flatMap((d) => [at(d, "low"), at(d, "high")]);
  const y = d3.scaleLinear().domain(d3.extent(ys)).nice().range([FIG.h - 120, 90]);

  const axis = svg.append("g").attr("class", "axis")
    .attr("transform", `translate(${FIG.m.l - 76},0)`)
    .call(d3.axisLeft(y).ticks(6).tickFormat((v) => money(v)));
  axis.selectAll("text").attr("class", "ax");
  bottomAxis(svg, x, FIG.h - 104, (v) => money(v),
    "extra dollars we assume the missing selected people spent");

  const grid = d3.range(0, maxDelta + 1, maxDelta / 120);
  svg.append("path")
    .datum(grid)
    .attr("fill", COL.faint)
    .attr("d", d3.area().x((d) => x(d)).y0((d) => y(at(d, "low")))
      .y1((d) => y(at(d, "high"))));
  svg.append("path").datum(grid).attr("fill", "none")
    .attr("stroke", COL.navy).attr("stroke-width", 1.8)
    .attr("d", d3.line().x((d) => x(d)).y((d) => y(at(d, "estimate"))));
  svg.append("line").attr("class", "zero")
    .attr("x1", x(0)).attr("x2", x(maxDelta)).attr("y1", y(0)).attr("y2", y(0));

  [["zero_upper", "interval touches zero here", COL.gray],
   ["zero_point", "saving gone here", COL.ink]].forEach(([field, label, colour]) => {
    const v = tip[field];
    if (v == null || v > maxDelta) return;
    svg.append("line").attr("x1", x(v)).attr("x2", x(v))
      .attr("y1", 90).attr("y2", FIG.h - 120)
      .attr("stroke", COL.steel).attr("stroke-dasharray", "2 4");
    svg.append("text").attr("class", "sub").attr("x", x(v) + 6).attr("y", 108)
      .attr("fill", colour).text(`${money(v)}, ${label}`);
  });

  const marker = svg.append("g");
  const readout = svg.append("text").attr("class", "val").attr("x", FIG.m.l - 60)
    .attr("y", 62);
  const place = (delta) => {
    const value = at(delta, "estimate");
    marker.selectAll("*").remove();
    marker.append("circle").attr("cx", x(delta)).attr("cy", y(value)).attr("r", 5.5)
      .attr("fill", "#fff").attr("stroke", COL.navy).attr("stroke-width", 2);
    readout.text(`assume ${money(delta)} more: estimate ${money(value, 2)}`
      + (at(delta, "high") > 0 ? ", interval now crosses zero" : ""));
  };
  place(state.delta || 0);
  svg.node().__place = place;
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
      { h: "Just under a quarter of the list answered",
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
        p: `Out of pocket spending over the year fell by <b>${money(0)}</b> per person offered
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
        note: "The take-up gap survives a multiplicity adjustment across the six subgroup splits we test. The gap per enrolled person does not come close.",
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
        p: `With a real spread in effects of 0.15 standard deviations, the test picks it up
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
  d3.select("#raillabel").text(act.label);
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
    if (!D) return;
    if (!current) { drawCover(); return; }
    drawCover();
    const held = current;
    current = null;
    activate(held);
  }, 180);
});

// the cover picture: the whole waiting list, with the share who ended up
// enrolled lighting up across it. same unit as the first chapter, one dot for
// fifty people, so the reader already knows how to read it when they arrive
function drawCover() {
  const host = d3.select("#coverart");
  const width = host.node().getBoundingClientRect().width || 900;
  const per = 50;
  const dots = Math.round(D.samples.public_use_roster / per);
  const cell = width > 760 ? 9 : 7;
  const cols = Math.max(Math.floor((width - 4) / cell), 20);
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
  fillProse();
  drawCover();
  build();
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();
  activate(cards[0]);
}).catch((error) => {
  document.querySelector("main").innerHTML =
    '<p style="padding:4rem 1.5rem">The data file could not be loaded. '
    + 'Run <code>./oregon figures</code> to write web/data.json.</p>';
  console.error(error);
});
