/*
 * 今季の chill hours を過去 10 冬の同じ日と比べるページのスクリプト。
 *
 * 気温の取得・欠測の規則・3 モデルの計算は chillcast-calculator.js のものを使う。
 * 先に chillcast-calculator.js を読み込むこと。同日比較の規則は
 * scripts/build-chillcast-pages.py の season_to_date と同じにする。
 */
(function () {
  "use strict";

  var core = typeof module !== "undefined" && module.exports
    ? require("./chillcast-calculator.js")
    : window.ChillCastCalculator;

  var DAY_MS = 86400000;
  var MIN_MEAN_FOR_PERCENT = 50;
  var ZIP_DATA_ROOT = "/assets/chillcast-zip/";
  var ZIP_SUGGESTIONS = 3;
  var MAX_REQUIREMENT = 3000;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  // ---- 同日比較 ----

  // データのある最も新しい冬の開始年。11/1 のデータが無いうちは直前の冬を返す。
  function latestWinter(dataEnd) {
    var year = new Date(dataEnd).getUTCFullYear();
    return dataEnd >= Date.UTC(year, 10, 1) ? year : year - 1;
  }

  // target の冬を cutoff で切ったとき、year の冬を切る日を返す。
  // cutoff が期間の末日なら相手も自分の末日まで数え、途中の 2/29 は平年なら 2/28 に寄せる。
  function sameDateEnd(kind, year, target, cutoff) {
    if (cutoff === core.seasonBounds("north", kind, target).end) {
      return core.seasonBounds("north", kind, year).end;
    }
    var date = new Date(cutoff);
    var calendarYear = date.getUTCFullYear() - target + year;
    var month = date.getUTCMonth();
    var moved = Date.UTC(calendarYear, month, date.getUTCDate());
    return new Date(moved).getUTCMonth() === month ? moved : moved - DAY_MS;
  }

  function seasonToDate(values, dataEnd) {
    var target = latestWinter(dataEnd);
    var chillEnd = Math.min(dataEnd, core.seasonBounds("north", "chill", target).end);
    var dynamicEnd = Math.min(dataEnd, core.seasonBounds("north", "dynamic", target).end);

    function through(kind, year, end) {
      var result = core.accumulate(values, {
        start: core.seasonBounds("north", kind, year).start,
        end: end
      });
      if (!result || !Number.isFinite(result.dynamic)) {
        throw new Error("NASA POWER has gaps in the " + core.seasonLabel("north", year) + " winter here.");
      }
      return result;
    }

    var winters = [];
    for (var year = target - core.SEASON_COUNT; year <= target; year++) {
      var chill = through("chill", year, sameDateEnd("chill", year, target, chillEnd));
      var dynamic = through("dynamic", year, sameDateEnd("dynamic", year, target, dynamicEnd));
      winters.push({
        label: core.seasonLabel("north", year),
        fortyFive: chill.fortyFive,
        utah: chill.utah,
        dynamic: dynamic.dynamic,
        // 木の必要量は 2 月末までの累計と比べる
        full: year === target
          ? null
          : through("chill", year, core.seasonBounds("north", "chill", year).end).fortyFive
      });
    }

    var past = winters.slice(0, -1);
    var current = winters[winters.length - 1];
    var means = {
      fortyFive: core.summarise(past, "fortyFive").mean,
      utah: core.summarise(past, "utah").mean,
      dynamic: core.summarise(past, "dynamic").mean
    };
    var average = Math.round(means.fortyFive);
    var difference = current.fortyFive - average;
    return {
      through: chillEnd,
      dynamicThrough: dynamicEnd,
      complete: chillEnd === core.seasonBounds("north", "chill", target).end,
      current: current,
      past: past,
      means: means,
      average: average,
      difference: difference,
      percent: means.fortyFive >= MIN_MEAN_FOR_PERCENT
        ? Math.round(Math.abs(difference) / average * 100)
        : null,
      wintersWithMore: past.filter(function (w) { return w.fortyFive > current.fortyFive; }).length,
      wintersWithLess: past.filter(function (w) { return w.fortyFive < current.fortyFive; }).length
    };
  }

  // ---- 文章 ----

  function hoursText(count) {
    return count + (count === 1 ? " chill hour" : " chill hours");
  }

  function answerText(season) {
    var gap = Math.abs(season.difference);
    var relation = gap === 0
      ? "the same as"
      : gap + (season.difference < 0 ? " fewer than" : " more than");
    if (season.complete) {
      return hoursText(season.current.fortyFive) + " in winter " + season.current.label + ", " +
        relation + " the average of the 10 winters before it";
    }
    return hoursText(season.current.fortyFive) + " so far, " + relation +
      " the average of the last 10 winters by this date";
  }

  function rankText(season) {
    var total = season.past.length;
    var more = season.wintersWithMore;
    var less = season.wintersWithLess;
    var same = total - more - less;
    var parts = [];
    if (more) parts.push(more + " had more chill");
    if (less) parts.push(less + " had less");
    if (same) parts.push(same + " had the same");
    if (!more && less) parts[0] = less + " had less chill";
    if (!more && !less) parts[0] = same + " had the same amount";
    var list = parts.length > 2
      ? parts[0] + ", " + parts[1] + ", and " + parts[2]
      : parts.join(" and ");
    var text = (season.complete ? "Of the 10 winters before it, " : "Of the last 10 winters, ") +
      list + (season.complete ? "." : " by this date.");
    if (season.percent) {
      text += (season.complete ? " It finished " : " This winter is ") + season.percent + "% " +
        (season.difference < 0 ? "below" : "above") + " average" + (season.complete ? "." : " so far.");
    }
    return text;
  }

  // 最終値の予測はしない。過去の冬の実績と、今の差だけを書く。
  function needText(season, requirement) {
    var reached = season.past.filter(function (w) { return w.full >= requirement; }).length;
    var total = season.current.fortyFive;
    var history = reached + " of the " + (season.complete ? "10 winters before it" : "last 10 winters") +
      " reached " + requirement + " hours here by the end of February.";
    var now;
    if (total >= requirement) {
      now = season.complete
        ? "Winter " + season.current.label + " reached it, with " + total + "."
        : "This winter has already reached it, with " + total + " so far.";
    } else if (season.complete) {
      now = "Winter " + season.current.label + " ended " + (requirement - total) + " hours short.";
    } else {
      now = "This winter needs " + (requirement - total) + " more.";
    }
    return now + " " + history;
  }

  function dateText(time, withYear) {
    var date = new Date(time);
    return MONTHS[date.getUTCMonth()] + " " + date.getUTCDate() +
      (withYear ? ", " + date.getUTCFullYear() : "");
  }

  function signed(value, digits) {
    var text = Math.abs(value).toFixed(digits);
    if (Number(text) === 0) return "same";
    return text + (value < 0 ? " fewer" : " more");
  }

  // ---- ZIP ----

  // 5 桁の文字列を返す。ZIP+4 は先頭 5 桁を使う。形が違えば null。
  function normaliseZip(text) {
    var match = /^([0-9]{5})(?:-?[0-9]{4})?$/.exec(String(text).trim());
    return match ? match[1] : null;
  }

  function lookupZip(shard, zip) {
    return Object.prototype.hasOwnProperty.call(shard, zip) ? shard[zip] : null;
  }

  // 先頭 3 桁（同じ郵便区）が同じで、番号の近いものを返す。
  function nearbyZips(shard, zip) {
    return Object.keys(shard).filter(function (code) {
      return code.slice(0, 3) === zip.slice(0, 3);
    }).sort(function (a, b) {
      return Math.abs(a - zip) - Math.abs(b - zip) || a - b;
    }).slice(0, ZIP_SUGGESTIONS);
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      latestWinter: latestWinter,
      sameDateEnd: sameDateEnd,
      seasonToDate: seasonToDate,
      answerText: answerText,
      rankText: rankText,
      needText: needText,
      normaliseZip: normaliseZip,
      lookupZip: lookupZip,
      nearbyZips: nearbyZips
    };
  }

  // ---- DOM ----

  function byId(id) {
    return document.getElementById(id);
  }

  function init() {
    if (!byId("season-zip-form")) return;

    var el = core.el;
    var status = byId("season-status");
    var suggestions = byId("season-suggestions");
    var result = byId("season-result");
    var zipField = byId("season-zip");
    var varietyField = byId("season-variety");
    var requirementField = byId("season-requirement");
    var loader = core.createLoader(function (busy) {
      result.setAttribute("aria-busy", String(busy));
    });
    // ZIP の表・位置情報・気温の取得をまたいで、最後に始めた計算だけを残す。
    var ticket = 0;
    var season = null;

    function setStatus(message, kind) {
      status.textContent = message || "";
      status.className = "chill-status" + (kind ? " chill-status--" + kind : "");
    }

    // 新しい計算を始め、まだ有効かどうかを返す関数を渡す。前の計算の ZIP が URL に
    // 残らないよう、ここで必ず書き換える。zip は ZIP で計算するときだけ渡す。
    function begin(zip) {
      var mine = ++ticket;
      rememberZip(zip);
      loader.cancel();
      season = null;
      result.hidden = true;
      suggestions.textContent = "";
      return function () { return mine === ticket; };
    }

    // 位置情報と座標は URL に載せない。
    function rememberZip(zip) {
      var url = new URL(window.location.href);
      if (zip) url.searchParams.set("zip", zip);
      else url.searchParams.delete("zip");
      window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    }

    function showNeed() {
      var output = byId("season-need");
      var raw = requirementField.value.trim();
      output.textContent = "";
      if (!season || raw === "") return;
      var requirement = Number(raw);
      if (!Number.isInteger(requirement) || requirement < 1 || requirement > MAX_REQUIREMENT) {
        output.textContent = "Enter a whole number of hours between 1 and " + MAX_REQUIREMENT + ".";
        return;
      }
      output.textContent = needText(season, requirement);
    }

    function chartRow(winter, isCurrent, scale, average) {
      var row = el("div", "season-bar" + (isCurrent ? " season-bar--current" : ""));
      row.appendChild(el("span", "season-bar__label", winter.label));
      var track = el("span", "season-bar__track");
      var fill = el("span", "season-bar__fill");
      fill.style.width = (winter.fortyFive / scale * 100) + "%";
      var mark = el("span", "season-bar__average");
      mark.style.left = (average / scale * 100) + "%";
      track.appendChild(fill);
      track.appendChild(mark);
      row.appendChild(track);
      row.appendChild(el("span", "season-bar__value", String(winter.fortyFive)));
      return row;
    }

    function renderChart() {
      var winters = [season.current].concat(season.past.slice().reverse());
      var scale = Math.max.apply(null, winters.map(function (w) { return w.fortyFive; })
        .concat(season.average, 1));
      var chart = byId("season-chart");
      chart.textContent = "";
      winters.forEach(function (winter, index) {
        chart.appendChild(chartRow(winter, index === 0, scale, season.average));
      });
      var byDate = season.complete ? "the end of February" : dateText(season.through, false);
      byId("season-chart-title").textContent = "Chill hours from Nov 1 to " + byDate + ", each winter";
      byId("season-chart-key").textContent = "The dark bar is " +
        (season.complete ? "winter " + season.current.label : "this winter") +
        ". The dashed line is the average of the other 10, " + season.average + " hours.";

      var headers = season.complete
        ? ["Winter", "Nov 1 to end of Feb"]
        : ["Winter", "Nov 1 to " + byDate, "Nov 1 to end of Feb"];
      var holder = byId("season-numbers");
      holder.textContent = "";
      holder.appendChild(core.table(headers, winters.map(function (winter) {
        var row = [winter.label, String(winter.fortyFive)];
        if (!season.complete) row.push(winter.full === null ? "in progress" : String(winter.full));
        return row;
      })));
    }

    function renderModels() {
      var holder = byId("season-models");
      holder.textContent = "";
      holder.appendChild(core.table(
        ["Model", season.complete ? "Winter " + season.current.label : "This winter", "10-winter average", "Difference"],
        [
          ["Utah units, " + dateText(core.seasonBounds("north", "chill", 2025).start, false) + " to " +
            dateText(season.through, false),
            season.current.utah.toFixed(1), season.means.utah.toFixed(1),
            signed(season.current.utah - season.means.utah, 1)],
          ["Dynamic portions, " + dateText(core.seasonBounds("north", "dynamic", 2025).start, false) + " to " +
            dateText(season.dynamicThrough, false),
            season.current.dynamic.toFixed(1), season.means.dynamic.toFixed(1),
            signed(season.current.dynamic - season.means.dynamic, 1)]
        ]
      ));
    }

    function render(label, latitude, longitude, reading) {
      season = reading.season;
      byId("season-answer").textContent = answerText(season);
      byId("season-rank").textContent = rankText(season);
      byId("season-scope").textContent = "Data through " + dateText(season.complete ? reading.dataEnd : season.through, true) +
        ", the last complete day NASA POWER has published. Estimated for " + label +
        " at " + latitude.toFixed(1) + ", " + longitude.toFixed(1) + "." +
        (season.complete
          ? " The next count starts on Nov 1. Until NASA POWER has data for it, this page shows the most recent winter."
          : "");
      renderChart();
      renderModels();
      showNeed();
      byId("season-version").textContent = "The data was obtained from the POWER Project's Hourly " +
        String(reading.version).replace(/^v/, "") + " version on " + core.today().slashed + ".";
      result.hidden = false;
    }

    function calculate(latitude, longitude, label, isCurrent, fromUser) {
      // 南半球は 11/1 起点の冬が無いので、NASA へ送る前に断る。
      if (latitude < 0) {
        rememberZip(null);
        setStatus("This page only counts winters that start in November, so it does not cover places south of the equator. " +
          "The chill hours by location calculator does.", "error");
        var link = el("a", null, "Open the calculator");
        link.href = "/chillcast/chill-hours/#calculator";
        suggestions.appendChild(link);
        return;
      }
      var lat = Math.round(latitude * 10) / 10;
      var lon = Math.round(longitude * 10) / 10;
      setStatus("Fetching hourly temperatures from NASA POWER for this winter and the last 10. This usually takes a few seconds.", "busy");
      loader.load(lat, lon, function (payload) {
        var temperatures = core.readTemperatures(payload);
        return {
          season: seasonToDate(temperatures.values, temperatures.dataEnd),
          dataEnd: temperatures.dataEnd,
          version: core.apiVersion(payload)
        };
      }, function (reading) {
        if (!isCurrent()) return;
        setStatus("");
        render(label, lat, lon, reading);
        var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        // 共有リンクで開いた直後は、読み始めている人の位置を動かさない。
        if (fromUser) byId("season-answer").focus({ preventScroll: true });
        if (fromUser || window.scrollY < 40) {
          byId("season-answer").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
        }
      }, function (error, timedOut) {
        if (!isCurrent()) return;
        setStatus(
          timedOut
            ? "NASA POWER did not answer within " + Math.round(core.FETCH_TIMEOUT_MS / 1000) +
              " seconds. Try again in a minute, or read the table of places below."
            : "Could not work out chill hours for this point. " + (error && error.message ? error.message : "") +
              " NASA POWER may be busy or offline. Try again in a minute, or read the table of places below.",
          "error"
        );
      });
    }

    function suggestZips(shard, zip) {
      var codes = nearbyZips(shard, zip);
      if (!codes.length) return;
      suggestions.appendChild(el("span", null, "Similar ZIP codes: "));
      codes.forEach(function (code) {
        var button = el("button", "season-chip", code);
        button.type = "button";
        button.addEventListener("click", function () {
          zipField.value = code;
          startZip(code, true);
        });
        suggestions.appendChild(button);
      });
    }

    function startZip(text, fromUser) {
      var zip = normaliseZip(text);
      var isCurrent = begin(zip);
      zipField.setAttribute("aria-invalid", String(!zip));
      if (!zip) {
        setStatus("Enter a 5-digit US ZIP code, such as 31030.", "error");
        return;
      }
      zipField.value = zip;
      setStatus("Looking up ZIP " + zip + "…", "busy");
      var controller = new AbortController();
      var timer = setTimeout(function () { controller.abort(); }, core.FETCH_TIMEOUT_MS);
      fetch(ZIP_DATA_ROOT + zip.charAt(0) + ".json", { signal: controller.signal })
        .then(function (response) {
          if (!response.ok) throw new Error("HTTP " + response.status);
          return response.json();
        })
        .then(function (shard) {
          clearTimeout(timer);
          if (!isCurrent()) return;
          var point = lookupZip(shard, zip);
          if (!point) {
            rememberZip(null);
            zipField.setAttribute("aria-invalid", "true");
            setStatus("ZIP " + zip + " is not in the Census Bureau's ZIP code areas. ZIP codes used only " +
              "for PO boxes are usually missing. Try a neighboring ZIP code, or enter coordinates above.", "error");
            suggestZips(shard, zip);
            return;
          }
          calculate(point[0], point[1], "ZIP " + zip, isCurrent, fromUser);
        })
        .catch(function () {
          clearTimeout(timer);
          if (!isCurrent()) return;
          // 通信の失敗なので、再読み込みでやり直せるよう ZIP は URL に残す。
          setStatus("The ZIP code list did not load. Check your connection and try again, or enter coordinates above.", "error");
        });
    }

    byId("season-zip-form").addEventListener("submit", function (event) {
      event.preventDefault();
      startZip(zipField.value, true);
    });

    byId("season-geo").addEventListener("click", function () {
      var isCurrent = begin(null);
      if (!navigator.geolocation) {
        setStatus("This browser does not offer location access. Enter a ZIP code or coordinates.", "error");
        return;
      }
      setStatus("Asking your browser for your location…", "busy");
      navigator.geolocation.getCurrentPosition(
        function (position) {
          if (!isCurrent()) return;
          calculate(position.coords.latitude, position.coords.longitude, "your location", isCurrent, true);
        },
        function () {
          if (!isCurrent()) return;
          setStatus("Your browser did not share a location. Enter a ZIP code or coordinates instead.", "error");
        },
        { enableHighAccuracy: false, timeout: 15000, maximumAge: 600000 }
      );
    });

    byId("season-coords-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var isCurrent = begin(null);
      var latText = byId("season-lat").value;
      var lonText = byId("season-lon").value;
      var latitude = Number(latText);
      var longitude = Number(lonText);
      if (latText === "" || lonText === "" || !(Math.abs(latitude) <= 90) || !(Math.abs(longitude) <= 180)) {
        setStatus("Enter a latitude between -90 and 90 and a longitude between -180 and 180.", "error");
        return;
      }
      calculate(latitude, longitude, "the point you entered", isCurrent, true);
    });

    varietyField.addEventListener("change", function () {
      var option = varietyField.options[varietyField.selectedIndex];
      if (option && option.dataset.hours) requirementField.value = option.dataset.hours;
      showNeed();
    });
    requirementField.addEventListener("input", function () {
      // 数字を直したら、品種の選択は外す
      varietyField.selectedIndex = 0;
      showNeed();
    });

    var shared = new URL(window.location.href).searchParams.get("zip");
    if (shared !== null) {
      zipField.value = shared.slice(0, 10);
      startZip(shared, false);
    }
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  }
})();
