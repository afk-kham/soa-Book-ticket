/**
 * Trang Phim đang chiếu (#/now-showing):
 * Chỉ hiển thị phim có ít nhất 1 suất chiếu sắp tới từ Showtime Service.
 */
(function () {
  "use strict";

  window.SOA_PAGES = window.SOA_PAGES || {};

  var VALID_AGES = { ALL: 1, P: 1, T13: 1, T16: 1, T18: 1 };
  var VALID_SORTS = { today: 1, newest: 1, az: 1, duration: 1 };
  var VALID_VIEWS = { grid: 1, list: 1 };
  var PAGE_SIZE = 24;

  function parseHashQuery() {
    var h = location.hash || "";
    var qIdx = h.indexOf("?");
    var out = {};
    if (qIdx < 0) return out;
    var sp = new URLSearchParams(h.slice(qIdx + 1));
    sp.forEach(function (v, k) { out[k] = v; });
    return out;
  }

  function buildSevenDays(ctx) {
    var list = [];
    var base = new Date();
    base.setHours(0, 0, 0, 0);
    for (var i = 0; i < 7; i++) {
      list.push(ctx.ymd(new Date(base.getTime() + i * 86400000)));
    }
    return list;
  }

  async function fetchAvailabilityBatched(ctx, ids) {
    if (!ids || !ids.length) return {};
    var map = {};
    var chunks = [];
    for (var i = 0; i < ids.length; i += 100) chunks.push(ids.slice(i, i + 100));
    var resList = await Promise.all(chunks.map(function (c) {
      return ctx.soft("booking", "/api/booking/availability?showtimeIds=" + c.join(","), null);
    }));
    resList.forEach(function (res) {
      if (Array.isArray(res)) {
        res.forEach(function (item) {
          map[item.showtimeId] = Math.max(0, ctx.TOTAL_SEATS - Number(item.taken || 0));
        });
      }
    });
    return map;
  }

  window.SOA_PAGES.nowShowing = async function (ctx) {
    var alive = ctx.current();
    var days = buildSevenDays(ctx);
    var todayStr = days[0];
    var tomorrowStr = days[1];

    function readStateFromHash() {
      var p = parseHashQuery();
      return {
        q: typeof p.q === "string" ? p.q.slice(0, 80) : "",
        genre: typeof p.genre === "string" ? p.genre : "",
        age: VALID_AGES[p.age] ? p.age : "ALL",
        cinema: typeof p.cinema === "string" ? p.cinema : "ALL",
        day: (p.day === "ALL" || days.indexOf(p.day) >= 0) ? p.day : "ALL",
        sort: VALID_SORTS[p.sort] ? p.sort : "today",
        view: VALID_VIEWS[p.view] ? p.view : "grid",
        limit: PAGE_SIZE
      };
    }

    var state = readStateFromHash();

    function syncUrl(push) {
      var sp = new URLSearchParams();
      if (state.q.trim()) sp.set("q", state.q.trim());
      if (state.genre) sp.set("genre", state.genre);
      if (state.age !== "ALL") sp.set("age", state.age);
      if (state.cinema !== "ALL") sp.set("cinema", state.cinema);
      if (state.day !== "ALL") sp.set("day", state.day);
      if (state.sort !== "today") sp.set("sort", state.sort);
      if (state.view !== "grid") sp.set("view", state.view);
      var qs = sp.toString();
      var targetHash = "#/now-showing" + (qs ? "?" + qs : "");
      if (location.hash !== targetHash && window.history) {
        if (push && window.history.pushState) window.history.pushState(null, "", targetHash);
        else if (window.history.replaceState) window.history.replaceState(null, "", targetHash);
      }
    }

    ctx.show(
      '<div class="ns-page">' +
      '<nav aria-label="Breadcrumb" class="mb-2">' +
      '<ol class="breadcrumb small mb-0">' +
      '<li class="breadcrumb-item"><a href="#/">Trang chủ</a></li>' +
      '<li class="breadcrumb-item active" aria-current="page">Phim đang chiếu</li>' +
      "</ol>" +
      "</nav>" +
      '<div class="section-head mb-4 d-flex flex-wrap justify-content-between align-items-end gap-3">' +
      '<div>' +
      '<h1 class="section-title mb-1">Phim đang chiếu</h1>' +
      '<p class="text-secondary mb-0" id="nsSummary">Đang tải danh sách phim và suất chiếu...</p>' +
      "</div>" +
      '<div class="btn-group" role="group" aria-label="Kiểu hiển thị">' +
      '<button type="button" class="btn btn-sm btn-primary" data-ns-view="grid"><i class="bi bi-grid-3x3-gap me-1"></i>Lưới</button>' +
      '<button type="button" class="btn btn-sm btn-outline-light" data-ns-view="list"><i class="bi bi-list-ul me-1"></i>Danh sách</button>' +
      "</div>" +
      "</div>" +
      '<div id="nsBody">' +
      '<div class="skel mb-3" style="height:64px;border-radius:14px"></div>' +
      '<div class="grid movies-grid">' +
      '<div class="skel" style="height:360px;border-radius:16px"></div>'.repeat(4) +
      "</div>" +
      "</div>" +
      "</div>"
    );

    var nowShowingMovies = [];
    var allUpcomingSts = [];
    var stsByMovie = {};
    var freeMap = {};
    var hiddenCount = 0;
    var loadErr = null;
    var stSoftFailed = false;

    async function load() {
      loadErr = null;
      stSoftFailed = false;
      var res = await Promise.all([
        ctx.call("movie", "GET", "/api/movies").catch(function (e) { loadErr = e; return null; }),
        ctx.soft("showtime", "/api/showtimes?upcoming=1", null)
      ]);
      if (!alive()) return;

      var rawMovies = res[0];
      var rawSts = res[1];
      if (!rawMovies) {
        ctx.$("#nsBody").innerHTML = ctx.errorBox(loadErr);
        ctx.bindRetry(load);
        return;
      }

      var enriched = ctx.enrichMovies(rawMovies);
      if (rawSts === null) {
        stSoftFailed = true;
        allUpcomingSts = [];
        nowShowingMovies = [];
        hiddenCount = enriched.length;
      } else {
        allUpcomingSts = (rawSts || []).filter(ctx.upcoming).sort(function (a, b) {
          return String(a.time).localeCompare(String(b.time));
        });
        stsByMovie = {};
        allUpcomingSts.forEach(function (s) {
          if (!stsByMovie[s.movieId]) stsByMovie[s.movieId] = [];
          stsByMovie[s.movieId].push(s);
        });
        nowShowingMovies = enriched.filter(function (m) {
          return stsByMovie[m.id] && stsByMovie[m.id].length > 0;
        });
        hiddenCount = enriched.length - nowShowingMovies.length;
      }

      if (state.genre) {
        var validGenre = nowShowingMovies.some(function (m) {
          return (m.genres && m.genres.indexOf(state.genre) >= 0) || m.genre === state.genre;
        });
        if (!validGenre) state.genre = "";
      }

      var cinemasAll = [];
      allUpcomingSts.forEach(function (s) {
        if (s.cinema && cinemasAll.indexOf(s.cinema) < 0) cinemasAll.push(s.cinema);
      });
      if (state.cinema !== "ALL" && cinemasAll.indexOf(state.cinema) < 0) state.cinema = "ALL";

      var todayTotal = allUpcomingSts.filter(function (s) { return ctx.when(s.time).date === todayStr; }).length;
      var sumEl = ctx.$("#nsSummary");
      if (sumEl) {
        sumEl.textContent = stSoftFailed
          ? "Lịch chiếu đang tạm gián đoạn, vui lòng thử lại sau ít phút."
          : nowShowingMovies.length + " phim · " + todayTotal + " suất hôm nay · " + cinemasAll.length + " cụm rạp";
      }

      renderShell(cinemasAll);
      renderList();

      if (state.view === "list") ensureListAvailability();
    }

    function movieShowtimesFiltered(movieId) {
      var list = stsByMovie[movieId] || [];
      return list.filter(function (s) {
        if (state.cinema !== "ALL" && s.cinema !== state.cinema) return false;
        if (state.day !== "ALL" && ctx.when(s.time).date !== state.day) return false;
        return true;
      });
    }

    function getFilteredMovies() {
      var q = state.q.trim().toLowerCase();
      var list = nowShowingMovies.filter(function (m) {
        if (state.age !== "ALL" && m.ageRating !== state.age) return false;
        if (state.genre) {
          var gs = m.genres && m.genres.length ? m.genres : (m.genre ? [m.genre] : []);
          if (gs.indexOf(state.genre) < 0) return false;
        }
        if (q) {
          var hay = (m.title + " " + (m.titleVi || "")).toLowerCase();
          if (hay.indexOf(q) < 0) return false;
        }
        var sts = movieShowtimesFiltered(m.id);
        return sts.length > 0;
      });

      list.sort(function (a, b) {
        if (state.sort === "az") return String(a.title).localeCompare(String(b.title), "vi");
        if (state.sort === "duration") return Number(b.duration || 0) - Number(a.duration || 0);
        if (state.sort === "newest") {
          var ca = String(a.createdAt || ""), cb = String(b.createdAt || "");
          if (ca !== cb) return cb.localeCompare(ca);
          return Number(b.id) - Number(a.id);
        }
        // Mặc định: nhiều suất hôm nay nhất
        var ta = (stsByMovie[a.id] || []).filter(function (s) { return ctx.when(s.time).date === todayStr; }).length;
        var tb = (stsByMovie[b.id] || []).filter(function (s) { return ctx.when(s.time).date === todayStr; }).length;
        if (tb !== ta) return tb - ta;
        return (stsByMovie[b.id] || []).length - (stsByMovie[a.id] || []).length;
      });
      return list;
    }

    async function ensureListAvailability() {
      if (!alive() || state.view !== "list") return;
      var list = getFilteredMovies().slice(0, state.limit);
      var ids = [];
      list.forEach(function (m) {
        movieShowtimesFiltered(m.id).slice(0, 3).forEach(function (s) {
          if (!freeMap.hasOwnProperty(s.id) && ids.indexOf(s.id) < 0) ids.push(s.id);
        });
      });
      if (!ids.length) return;
      var res = await fetchAvailabilityBatched(ctx, ids);
      if (!alive()) return;
      Object.keys(res).forEach(function (k) { freeMap[k] = res[k]; });
      renderList();
    }

    function formatNearestLabel(s) {
      if (!s) return "";
      var w = ctx.when(s.time);
      var dayWord = w.date === todayStr ? "hôm nay" : w.date === tomorrowStr ? "ngày mai" : w.dm;
      return "Suất gần nhất: " + w.hm + " " + dayWord;
    }

    function renderShell(cinemasAll) {
      var body = ctx.$("#nsBody");
      if (!body) return;
      if (stSoftFailed) {
        body.innerHTML = ctx.stateBox("🎞️", "Chưa tải được lịch chiếu", "Hệ thống suất chiếu đang tạm gián đoạn. Vui lòng thử lại sau ít phút.",
          '<button type="button" class="btn btn-primary mt-3" data-retry>Thử lại</button>');
        ctx.bindRetry(load);
        return;
      }

      var genreCounts = {}, genreOrder = [];
      nowShowingMovies.forEach(function (m) {
        var gs = m.genres && m.genres.length ? m.genres : (m.genre ? [m.genre] : []);
        gs.forEach(function (g) {
          if (!g) return;
          if (!genreCounts[g]) { genreCounts[g] = 0; genreOrder.push(g); }
          genreCounts[g]++;
        });
      });

      body.innerHTML =
        '<div class="soa-date-tabs mb-3" role="tablist" aria-label="Chọn ngày chiếu">' +
        '<button type="button" class="soa-date-tab' + (state.day === "ALL" ? " active" : "") + '" data-ns-day="ALL" role="tab" aria-selected="' + (state.day === "ALL") + '"><small>7 ngày</small><b>Tất cả</b></button>' +
        days.map(function (d) {
          var w = ctx.when(d + " 00:00");
          return '<button type="button" class="soa-date-tab' + (d === state.day ? " active" : "") + '" data-ns-day="' + d + '" role="tab" aria-selected="' + (d === state.day) + '">' +
            "<small>" + ctx.dayLabel(d) + "</small><b>" + w.dm + "</b></button>";
        }).join("") +
        "</div>" +

        '<div class="ns-controls-row mb-3">' +
        '<div class="soa-search">' +
        '<i class="bi bi-search soa-search-icon"></i>' +
        '<input type="search" class="soa-search-input" id="nsSearch" placeholder="Tìm phim đang chiếu..." value="' + ctx.esc(state.q) + '" aria-label="Tìm phim">' +
        "</div>" +
        '<div class="d-flex flex-wrap align-items-center gap-2">' +
        '<div class="ns-age-chips" role="group" aria-label="Lọc theo độ tuổi">' +
        ["ALL", "P", "T13", "T16", "T18"].map(function (a) {
          return '<button type="button" class="sched-chip' + (state.age === a ? " active" : "") + '" data-ns-age="' + a + '">' + (a === "ALL" ? "Mọi lứa tuổi" : a) + "</button>";
        }).join("") +
        "</div>" +
        '<select id="nsSort" class="form-select form-select-sm sched-genre-select" aria-label="Sắp xếp">' +
        '<option value="today"' + (state.sort === "today" ? " selected" : "") + '>Nhiều suất hôm nay nhất</option>' +
        '<option value="newest"' + (state.sort === "newest" ? " selected" : "") + '>Mới thêm</option>' +
        '<option value="az"' + (state.sort === "az" ? " selected" : "") + '>Tên A–Z</option>' +
        '<option value="duration"' + (state.sort === "duration" ? " selected" : "") + '>Thời lượng</option>' +
        "</select>" +
        '<button type="button" class="btn btn-outline-secondary btn-sm" id="nsClearBtn">Xóa bộ lọc</button>' +
        "</div>" +
        "</div>" +

        '<div class="sched-cinema-chips mb-3" role="group" aria-label="Lọc theo cụm rạp">' +
        '<button type="button" class="sched-chip' + (state.cinema === "ALL" ? " active" : "") + '" data-ns-cinema="ALL">Tất cả rạp</button>' +
        cinemasAll.map(function (c) {
          return '<button type="button" class="sched-chip' + (state.cinema === c ? " active" : "") + '" data-ns-cinema="' + ctx.esc(c) + '">' + ctx.esc(c) + "</button>";
        }).join("") +
        "</div>" +

        '<div class="genres-scroll mb-3" role="group" aria-label="Lọc theo thể loại">' +
        '<button type="button" class="genre' + (!state.genre ? " on" : "") + '" data-ns-genre="">Tất cả (' + nowShowingMovies.length + ")</button>" +
        genreOrder.map(function (g) {
          return '<button type="button" class="genre' + (state.genre === g ? " on" : "") + '" data-ns-genre="' + ctx.esc(g) + '">' + ctx.esc(g) + " (" + genreCounts[g] + ")</button>";
        }).join("") +
        "</div>" +

        '<div class="small text-secondary mb-3" id="nsLiveCount" aria-live="polite"></div>' +
        '<div id="nsList"></div>';

      ctx.$$("[data-ns-view]").forEach(function (b) {
        var v = b.getAttribute("data-ns-view");
        b.className = "btn btn-sm " + (state.view === v ? "btn-primary" : "btn-outline-light");
        b.onclick = function () {
          state.view = v;
          ctx.$$("[data-ns-view]").forEach(function (x) {
            x.className = "btn btn-sm " + (x.getAttribute("data-ns-view") === state.view ? "btn-primary" : "btn-outline-light");
          });
          syncUrl(true);
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      });

      ctx.$$("[data-ns-day]").forEach(function (b) {
        b.onclick = function () {
          state.day = b.getAttribute("data-ns-day");
          state.limit = PAGE_SIZE;
          ctx.$$("[data-ns-day]").forEach(function (x) {
            var act = x.getAttribute("data-ns-day") === state.day;
            x.classList.toggle("active", act);
            x.setAttribute("aria-selected", act ? "true" : "false");
          });
          syncUrl(true);
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      });

      ctx.$$("[data-ns-age]").forEach(function (b) {
        b.onclick = function () {
          state.age = b.getAttribute("data-ns-age");
          state.limit = PAGE_SIZE;
          ctx.$$("[data-ns-age]").forEach(function (x) {
            x.classList.toggle("active", x.getAttribute("data-ns-age") === state.age);
          });
          syncUrl(true);
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      });

      ctx.$$("[data-ns-cinema]").forEach(function (b) {
        b.onclick = function () {
          state.cinema = b.getAttribute("data-ns-cinema");
          state.limit = PAGE_SIZE;
          ctx.$$("[data-ns-cinema]").forEach(function (x) {
            x.classList.toggle("active", x.getAttribute("data-ns-cinema") === state.cinema);
          });
          syncUrl(true);
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      });

      ctx.$$("[data-ns-genre]").forEach(function (b) {
        b.onclick = function () {
          state.genre = b.getAttribute("data-ns-genre");
          state.limit = PAGE_SIZE;
          ctx.$$("[data-ns-genre]").forEach(function (x) {
            x.classList.toggle("on", x.getAttribute("data-ns-genre") === state.genre);
          });
          syncUrl(true);
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      });

      var sortEl = ctx.$("#nsSort");
      if (sortEl) {
        sortEl.onchange = function () {
          state.sort = sortEl.value;
          syncUrl(true);
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      }

      var searchEl = ctx.$("#nsSearch");
      if (searchEl) {
        searchEl.oninput = function () {
          state.q = searchEl.value;
          state.limit = PAGE_SIZE;
          syncUrl(false);
          renderList();
        };
      }

      var clearBtn = ctx.$("#nsClearBtn");
      if (clearBtn) clearBtn.onclick = resetFilters;
    }

    function resetFilters() {
      state.q = "";
      state.genre = "";
      state.age = "ALL";
      state.cinema = "ALL";
      state.day = "ALL";
      state.sort = "today";
      state.limit = PAGE_SIZE;
      syncUrl(true);
      var cinemasAll = [];
      allUpcomingSts.forEach(function (s) {
        if (s.cinema && cinemasAll.indexOf(s.cinema) < 0) cinemasAll.push(s.cinema);
      });
      renderShell(cinemasAll);
      renderList();
      if (state.view === "list") ensureListAvailability();
    }

    function renderList() {
      var listEl = ctx.$("#nsList");
      var liveEl = ctx.$("#nsLiveCount");
      if (!listEl) return;

      var fullList = getFilteredMovies();
      if (liveEl) {
        liveEl.textContent = "Đang hiển thị " + fullList.length + " phim phù hợp";
      }

      if (!fullList.length) {
        listEl.innerHTML = ctx.stateBox(
          "🔍",
          "Không tìm thấy phim phù hợp",
          "Thử điều chỉnh từ khóa, thể loại, cụm rạp hoặc chọn lại ngày chiếu.",
          '<button type="button" class="btn btn-primary mt-3" id="nsEmptyReset">Xóa bộ lọc</button>'
        );
        var er = ctx.$("#nsEmptyReset");
        if (er) er.onclick = resetFilters;
        return;
      }

      var visible = fullList.slice(0, state.limit);
      var html = "";

      if (state.view === "grid") {
        html = '<div class="grid movies-grid">' + visible.map(function (m) {
          var sts = movieShowtimesFiltered(m.id);
          var todayCount = sts.filter(function (s) { return ctx.when(s.time).date === todayStr; }).length;
          var nearest = sts[0];
          var showtimeText = todayCount > 0
            ? "Hôm nay còn " + todayCount + " suất"
            : "Có suất từ " + ctx.when(nearest.time).dm;
          var showtimeClass = todayCount > 0 ? "today" : "soon";
          return ctx.renderMovieCard(m, {
            showtimeText: showtimeText,
            showtimeClass: showtimeClass,
            extraSub: formatNearestLabel(nearest)
          });
        }).join("") + "</div>";
      } else {
        html = '<div class="d-flex flex-column gap-3">' + visible.map(function (m) {
          var sts = movieShowtimesFiltered(m.id);
          var todayCount = sts.filter(function (s) { return ctx.when(s.time).date === todayStr; }).length;
          var nearest = sts[0];
          var chips = sts.slice(0, 3).map(function (s) {
            var f = freeMap.hasOwnProperty(s.id) ? freeMap[s.id] : null;
            var out = f === 0;
            var seatStr = f === null ? "" : out ? '<em class="seats out">Hết vé</em>' : '<em class="seats' + (f <= 10 ? " low" : "") + '">Còn ' + f + " ghế</em>";
            return '<button type="button" class="time-btn' + (out ? " is-disabled" : "") + '" data-ns-book="' + m.id + "/" + s.id + '"' + (out ? " disabled" : "") + ">" +
              '<b class="show-hm">' + ctx.when(s.time).hm + " · " + ctx.when(s.time).dm + "</b>" +
              '<span class="show-sub">' + ctx.esc(s.cinema) + " · Phòng " + ctx.esc(s.room) + " · " + ctx.money(s.price) + "</span>" +
              seatStr +
              "</button>";
          }).join("");

          return '<article class="ns-list-card">' +
            ctx.poster(m, "schedule-poster") +
            '<div class="ns-list-body">' +
            '<div class="d-flex align-items-center gap-2 flex-wrap mb-1">' +
            '<a href="#/movie/' + m.id + '" class="sched-movie-title">' + ctx.esc(m.title) + "</a>" +
            (m.ageRating ? ctx.ageBadge(m.ageRating) : "") +
            '<span class="mcard-showtimes ' + (todayCount > 0 ? "today" : "soon") + ' mb-0"><span class="showtime-dot"></span><span>' +
            (todayCount > 0 ? "Hôm nay còn " + todayCount + " suất" : "Có suất từ " + ctx.when(nearest.time).dm) +
            "</span></span>" +
            "</div>" +
            '<div class="text-secondary small mb-2">' + ctx.esc(m.genre) + " · " + ctx.shortDuration(m.duration) + " · " + formatNearestLabel(nearest) + "</div>" +
            '<div class="times-grid mb-2">' + chips + "</div>" +
            '<div class="d-flex flex-wrap gap-2 mt-2">' +
            '<a class="btn btn-primary btn-sm px-3" href="#/movie/' + m.id + '">Xem tất cả suất &amp; Đặt vé</a>' +
            (m.youtubeId ? '<button type="button" class="btn btn-outline-light btn-sm px-3 mcard-trailer-btn" data-trailer-id="' + ctx.esc(m.youtubeId) + '" data-trailer-title="' + ctx.esc(m.title) + '"><i class="bi bi-play-circle-fill text-danger me-1"></i>Xem trailer</button>' : "") +
            "</div>" +
            "</div>" +
            "</article>";
        }).join("") + "</div>";
      }

      if (fullList.length > visible.length) {
        html += '<div class="text-center mt-4"><button type="button" class="btn btn-outline-warning px-4" id="nsMoreBtn">Xem thêm (' + (fullList.length - visible.length) + " phim)</button></div>";
      }

      listEl.innerHTML = html;

      ctx.$$("#nsList .mcard-trailer-btn").forEach(function (btn) {
        btn.onclick = function (ev) {
          ev.preventDefault();
          ev.stopPropagation();
          ctx.openTrailer(btn.getAttribute("data-trailer-title"), btn.getAttribute("data-trailer-id"));
        };
      });

      ctx.$$("#nsList [data-ns-book]").forEach(function (btn) {
        btn.onclick = function () {
          location.hash = "#/book/" + btn.getAttribute("data-ns-book");
        };
      });

      var moreBtn = ctx.$("#nsMoreBtn");
      if (moreBtn) {
        moreBtn.onclick = function () {
          state.limit += PAGE_SIZE;
          renderList();
          if (state.view === "list") ensureListAvailability();
        };
      }
    }

    await load();
  };
})();
