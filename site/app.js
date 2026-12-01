import { lineChart } from "./charts.js";

const $ = (id) => document.getElementById(id);
const get = (n) => fetch(`data/${n}.json`).then((r) => r.json());
const [meta, top, trending, newcomers, persistent, volume] = await Promise.all(["meta", "top", "trending", "newcomers", "persistent", "volume"].map(get));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const title = (a) => a.replace(/_/g, " ");
const link = (p, a) => `<a href="https://${p}.org/wiki/${encodeURIComponent(a)}" target="_blank" rel="noopener">${esc(title(a))}</a>`;
const n = (v) => Number(v).toLocaleString();
const LABEL = { "bn.wikipedia": "বাংলা উইকিপিডিয়া", "en.wikipedia": "English Wikipedia" };

const ageH = (Date.now() - Date.parse(meta.generated_at)) / 3.6e6;
$("fresh").innerHTML = `Last run ${meta.generated_at.slice(0, 16).replace("T", " ")} UTC ${ageH > 36 ? '<span class="badge b-bad">stale</span>' : '<span class="badge b-good">fresh</span>'}`;

function spark(series) {
  if (!series?.length) return "";
  const w = 90, h = 22, max = Math.max(...series), min = Math.min(...series);
  const pts = series.map((v, i) => `${((i / (series.length - 1)) * w).toFixed(1)},${(h - 2 - ((v - min) / (max - min || 1)) * (h - 4)).toFixed(1)}`).join(" ");
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="var(--accent)" stroke-width="1.5"/></svg>`;
}

function render(p) {
  document.querySelectorAll("#tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.p === p));
  const t = top.filter((r) => r.project === p), tr = trending.filter((r) => r.project === p);
  const vol = volume.filter((r) => r.project === p);
  $("day").textContent = vol.length ? `Data for ${vol.at(-1).day.slice(0, 10)} (UTC day)` : "";
  $("kpis").innerHTML = [
    [t[0] ? esc(title(t[0].article)) : "—", "most read article"],
    [t[0] ? n(t[0].views) : "—", "views of the #1 article"],
    [tr.length, "articles trending (robust z ≥ 3)"],
    [vol.length ? n(vol.at(-1).top_list_views) : "—", "views across the top list"],
  ].map(([b, s]) => `<div class="kpi"><b style="font-size:19px">${b}</b><span>${s}</span></div>`).join("");
  $("trending").innerHTML = `<thead><tr><th>article</th><th class="num">today</th><th class="num">baseline</th><th class="num">×</th><th class="num">z</th></tr></thead><tbody>${tr.map((r) => `<tr><td>${link(p, r.article)}</td><td class="num">${n(r.views_today)}</td><td class="num">${n(r.baseline)}</td><td class="num">${r.ratio}</td><td class="num">${r.robust_z}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">No unusual spikes today.</td></tr>'}</tbody>`;
  $("top").innerHTML = `<thead><tr><th>#</th><th>article</th><th class="num">views</th><th>15 days</th></tr></thead><tbody>${t.map((r) => `<tr><td>${r.article_rank}</td><td>${link(p, r.article)}</td><td class="num">${n(r.views)}</td><td>${spark(r.series)}</td></tr>`).join("")}</tbody>`;
  $("new").innerHTML = `<tbody>${newcomers.filter((r) => r.project === p).map((r) => `<tr><td>${link(p, r.article)}</td><td class="num">${n(r.views_today)}</td></tr>`).join("") || '<tr><td class="muted">None today.</td></tr>'}</tbody>`;
  $("persist").innerHTML = `<thead><tr><th>article</th><th class="num">days in top 100</th><th class="num">views (30 d)</th></tr></thead><tbody>${persistent.filter((r) => r.project === p).map((r) => `<tr><td>${link(p, r.article)}</td><td class="num">${r.days_in_top100}</td><td class="num">${n(r.views_30d)}</td></tr>`).join("")}</tbody>`;
  lineChart($("volume"), { series: [{ name: LABEL[p], points: vol.map((r) => [Date.parse(r.day), r.top_list_views]) }], yLabel: "views/day", height: 220 });
}
$("tabs").innerHTML = meta.projects.map((p) => `<button data-p="${p}">${LABEL[p] || p}</button>`).join("");
$("tabs").onclick = (e) => { if (e.target.dataset.p) { render(e.target.dataset.p); history.replaceState(null, "", `#${e.target.dataset.p}`); } };
render(meta.projects.includes(location.hash.slice(1)) ? location.hash.slice(1) : "bn.wikipedia");
