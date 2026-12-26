/*
 * 今季のページのスクリプトを、最小の DOM の代わりで ZIP 入力から表示まで動かす。
 * test_season_to_date.py の PageFlowTests が呼び、結果を JSON で受け取って確かめる。
 *
 *     node this_winter_dom.js <chillcast-this-winter.js> <ZIP の JSON のフォルダ> <ページにある id の JSON>
 */
"use strict";

const fs = require("fs");
const path = require("path");
const [script, zipFolder, idList] = process.argv.slice(2);

class Node {
  constructor(tag) {
    Object.assign(this, { tag, children: [], text: "", style: {}, dataset: {}, handlers: {},
      value: "", hidden: false, options: [], selectedIndex: 0 });
  }
  set textContent(value) { this.text = String(value); this.children = []; }
  get textContent() { return this.text + this.children.map((child) => child.textContent).join("|"); }
  appendChild(child) { this.children.push(child); return child; }
  setAttribute() {}
  addEventListener(name, handler) { this.handlers[name] = handler; }
  focus() {}
  scrollIntoView() {}
}

// ページに無い id は本物と同じく null を返す。
const nodes = {};
JSON.parse(idList).forEach((id) => { nodes[id] = new Node(id); });
const option = new Node("option");
option.dataset.hours = "800";
nodes["season-variety"].options = [new Node("option"), option];

// 実行日は 2026-12-26 に固定する。
const NOW = Date.UTC(2026, 11, 26, 12);
global.Date = class extends Date {
  constructor(...args) { if (args.length) super(...args); else super(NOW); }
  static now() { return NOW; }
};
global.document = {
  readyState: "complete",
  getElementById: (id) => nodes[id] || null,
  createElement: (tag) => new Node(tag)
};
global.window = {
  location: { href: "https://site.test/page/" },
  history: { replaceState(state, title, url) { window.location.href = "https://site.test" + url; } },
  matchMedia: () => ({ matches: true }),
  scrollY: 0
};
let position = null;
Object.defineProperty(globalThis, "navigator", { configurable: true, value: {
  geolocation: { getCurrentPosition(found, denied) { if (position) found({ coords: position }); else denied(); } }
} });

let zipOnline = true;
const requests = [];
const answers = [];
global.fetch = (address) => {
  if (address.startsWith("/assets/")) {
    if (!zipOnline) return Promise.reject(new TypeError("offline"));
    return Promise.resolve({ ok: true, json: async () =>
      JSON.parse(fs.readFileSync(path.join(zipFolder, path.basename(address)), "utf8")) });
  }
  const query = new URL(address).searchParams;
  requests.push([query.get("latitude"), query.get("longitude")]);
  return new Promise((resolve) => {
    answers.push((payload) => resolve({ ok: true, json: async () => payload }));
  });
};

// 過去の冬は 1 日 1〜10 時間、今季は perDay 時間が 5°C。12/23 は 10 時までしか無い。
function payload(perDay) {
  const T2M = {};
  for (let time = Date.UTC(2015, 8, 1); time <= Date.UTC(2026, 11, 23, 23); time += 3600000) {
    const moment = new Date(time);
    const winter = moment.getUTCFullYear() - (moment.getUTCMonth() >= 8 ? 0 : 1);
    const cold = moment.getUTCHours() < (winter === 2026 ? perDay : winter - 2015);
    T2M[moment.toISOString().slice(0, 13).replace(/[-T]/g, "")] =
      time > Date.UTC(2026, 11, 23, 10) ? -999 : (cold ? 5 : 14);
  }
  return { properties: { parameter: { T2M } }, header: { api: { version: "v2" } } };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 20));
const text = (id) => nodes["season-" + id].textContent;
const event = { preventDefault() {} };
const query = () => new URL(window.location.href).search;

async function submitZip(zip) {
  nodes["season-zip"].value = zip;
  nodes["season-zip-form"].handlers.submit(event);
  await settle();
}

async function submitPoint(latitude, longitude) {
  nodes["season-lat"].value = latitude;
  nodes["season-lon"].value = longitude;
  nodes["season-coords-form"].handlers.submit(event);
  await settle();
}

async function locate(coords) {
  position = coords;
  nodes["season-geo"].handlers.click();
  await settle();
}

async function main() {
  require(path.resolve(script));
  const seen = { urls: {} };

  // 先に始めた計算の応答が後から届いても、後の計算の表示を残す
  await submitZip("01001");
  await submitZip("31030");
  answers[1](payload(3));
  await settle();
  answers[0](payload(20));
  await settle();
  seen.requests = requests.slice();
  seen.urls.zip = query();
  seen.hidden = nodes["season-result"].hidden;
  for (const id of ["answer", "rank", "scope", "models", "chart-title"]) seen[id] = text(id);
  seen.bars = nodes["season-chart"].children.map((row) => [
    row.children[0].textContent, row.children[1].children[0].style.width, row.children[2].textContent
  ]);
  nodes["season-variety"].selectedIndex = 1;
  nodes["season-variety"].handlers.change();
  seen.need = text("need");

  // URL に ZIP を残すのは、ZIP で計算したときと、ZIP の表が読めなかったときだけ
  const steps = {
    malformed: () => submitZip("3103"),
    unknown: () => submitZip("31099"),
    denied: () => locate(null),
    located: () => locate({ latitude: 32.5538, longitude: -83.8874 }),
    badPoint: () => submitPoint("95", "0"),
    point: () => submitPoint("32.84", "-86.63")
  };
  for (const [name, run] of Object.entries(steps)) {
    await submitZip("31030");
    if (query() !== "?zip=31030") throw new Error(name + " の前に URL へ ZIP が入っていません");
    await run();
    seen.urls[name] = query();
  }
  seen.lastPoint = requests[requests.length - 1];
  zipOnline = false;
  await submitZip("01001");
  seen.urls.offline = query();
  seen.offline = text("status");
  zipOnline = true;

  // 南半球は NASA へ送らずに断る（座標と、アメリカ領サモアの ZIP）
  const before = requests.length;
  await submitPoint("-33.9", "18.4");
  seen.south = text("status");
  await submitZip("96799");
  seen.urls.south = query();
  seen.southRequests = requests.length - before;

  process.stdout.write(JSON.stringify(seen), () => process.exit(0));
}

main().catch((error) => { console.error(error); process.exit(1); });
