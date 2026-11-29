/**
 * Trang Lịch chiếu (#/schedule): xem lịch chiếu 7 ngày theo phim hoặc theo rạp.
 */
(function () {
  "use strict";

  window.SOA_PAGES = window.SOA_PAGES || {};

  function buildSevenDays(ctx) {
    var list = [];
    var base = new Date();
    base.setHours(0, 0, 0, 0);
    for (var i = 0; i < 7; i++) {
      var d = new Date(base.getTime() + i * 86400000);
      list.push(ctx.ymd(d));
    }
    return list;
  }

  async function fetchAvailabilityBatched(ctx, showtimeIds) {
    if (!showtimeIds || !showtimeIds.length) return {};
    var map = {};
    var chunkSize = 100;
    var chunks = [];
    for (var i = 0; i < showtimeIds.length; i += chunkSize) {
      chunks.push(showtimeIds.slice(i, i + chunkSize));
    }
    var responses = await Promise.all(chunks.map(function (chunk) {
      return ctx.soft("booking", "/api/booking/availability?showtimeIds=" + chunk.join(","), null);
    }));
    responses.forEach(function (res) {
      if (Array.isArray(res)) {
        res.forEach(function (item) {
          map[item.showtimeId] = Math.max(0, ctx.TOTAL_SEATS - Number(item.taken || 0));
        });
      }
    });
    return map;
  }

  window.SOA_PAGES.schedule = async function (ctx) {
    var alive = ctx.current();
    var days = buildSevenDays(ctx);
    var state = {
      day: days[0],
      cinema: "ALL",
      genre: "ALL",
      query: "",
      mode: "movie" // "movie" | "cinema"
    };

    ctx.show(
      '<div class="sched-page">' +
      '<div class="section-head mb-4 d-flex flex-wrap justify-content-between align-items-end gap-3">' +
      '<div>' +
      '<h1 class="section-title mb-1">Lịch chiếu</h1>' +
      '<p class="text-secondary mb-0">Chọn ngày, cụm rạp và suất chiếu phù hợp để đặt vé nhanh</p>' +
      '</div>' +
      '<div class="btn-group sched-mode-group" role="group" aria-label="Chế độ xem lịch chiếu">' +
      '<button type="button" class="btn btn-sm btn-primary" data-mode="movie"><i class="bi bi-film me-1"></i>Theo phim</button>' +
      '<button type="button" class="btn btn-sm btn-outline-light" data-mode="cinema"><i class="bi bi-geo-alt me-1"></i>Theo rạp</button>' +
      '</div>' +
      '</div>' +
      '<div id="sched-body">' +
      '<div class="skel mb-3" style="height:68px;border-radius:14px"></div>' +
      '<div class="skel mb-3" style="height:180px;border-radius:16px"></div>' +
      '<div class="skel" style="height:180px;border-radius:16px"></div>' +
      '</div>' +
      '</div>'
    );

    var movies = [];
    var movieMap = {};
    var showtimes = [];
    var freeMap = {};
    var fetchedDays = {};
    var stErr = null;
    var mvSoftFailed = false;

    async function loadDayAvailability(day, force) {
      if (!alive() || stErr || !showtimes.length) return;
      if (!force && fetchedDays[day]) return;
      var ids = showtimes.filter(function (s) {
        return ctx.when(s.time).date === day && ctx.upcoming(s);
      }).map(function (s) { return s.id; });
      fetchedDays[day] = true;
      if (!ids.length) return;
      var updated = await fetchAvailabilityBatched(ctx, ids);
      if (!alive()) return;
      Object.keys(updated).forEach(function (k) { freeMap[k] = updated[k]; });
      renderListOnly();
    }

    async function loadAll() {
      stErr = null;
      mvSoftFailed = false;
      var results = await Promise.all([
        ctx.call("showtime", "GET", "/api/showtimes?upcoming=1").catch(function (e) { stErr = e; return null; }),
        ctx.soft("movie", "/api/movies", null)
      ]);
      if (!alive()) return;

      if (results[1] === null) {
        mvSoftFailed = true;
        movies = [];
      } else {
        movies = ctx.enrichMovies(results[1]);
      }
      movieMap = ctx.byId(movies);

      if (stErr && !results[0]) {
        render();
        return;
      }

      showtimes = (results[0] || []).slice().sort(function (a, b) {
        return String(a.time).localeCompare(String(b.time));
      });

      var hasToday = showtimes.some(function (s) { return ctx.when(s.time).date === state.day && ctx.upcoming(s); });
      if (!hasToday) {
        var firstDayWithShow = days.filter(function (d) {
          return showtimes.some(function (s) { return ctx.when(s.time).date === d && ctx.upcoming(s); });
        })[0];
        if (firstDayWithShow) state.day = firstDayWithShow;
      }

      render();
      await loadDayAvailability(state.day, true);
    }

    async function refreshAvailability() {
      await loadDayAvailability(state.day, true);
    }

    function filteredShowtimes() {
      var q = state.query.trim().toLowerCase();
      return showtimes.filter(function (s) {
        if (ctx.when(s.time).date !== state.day) return false;
        if (state.cinema !== "ALL" && s.cinema !== state.cinema) return false;
        var mv = movieMap[s.movieId];
        if (state.genre !== "ALL") {
          var gList = mv && mv.genres && mv.genres.length ? mv.genres : (mv && mv.genre ? [mv.genre] : []);
          if (gList.indexOf(state.genre) < 0) return false;
        }
        if (q) {
          var title = mv ? (mv.title + " " + (mv.titleVi || "")).toLowerCase() : "";
          if (title.indexOf(q) < 0) return false;
        }
        return true;
      });
    }

    function renderChip(s) {
      var isPast = !ctx.upcoming(s);
      var f = freeMap.hasOwnProperty(s.id) ? freeMap[s.id] : null;
      var isOut = f === 0;
      var disabled = isPast || isOut;
      var seatText = isPast
        ? '<em class="seats out">Đã qua giờ</em>'
        : f === null
          ? ""
          : isOut
            ? '<em class="seats out">Hết vé</em>'
            : '<em class="seats' + (f <= 10 ? " low" : "") + '">Còn ' + f + " ghế</em>";
      return '<button type="button" class="time-btn' + (disabled ? " is-disabled" : "") + '" data-book="' + s.movieId + "/" + s.id + '"' + (disabled ? " disabled" : "") + ">" +
        '<b class="show-hm">' + ctx.when(s.time).hm + "</b>" +
        '<span class="show-sub">Phòng ' + ctx.esc(s.room) + " · " + ctx.money(s.price) + "</span>" +
        seatText +
        "</button>";
    }

    function movieMetaHtml(mv, movieId) {
      var title = mv ? mv.title : ("Phim #" + movieId);
      var age = mv && mv.ageRating ? ctx.ageBadge(mv.ageRating) : "";
      var dur = mv && mv.duration ? ctx.duration(mv.duration) : "";
      var gen = mv && mv.genre ? mv.genre : "";
      return '<div class="sched-movie-head">' +
        ctx.poster(mv || { id: movieId, title: title }, "schedule-poster") +
        '<div class="sched-movie-meta">' +
        '<div class="d-flex align-items-center gap-2 flex-wrap mb-1">' +
        '<a href="#/movie/' + movieId + '" class="sched-movie-title">' + ctx.esc(title) + "</a>" +
        age +
        "</div>" +
        (mv && mv.titleVi && mv.titleVi !== mv.title ? '<div class="text-secondary small mb-1">' + ctx.esc(mv.titleVi) + "</div>" : "") +
        '<div class="text-secondary small d-flex flex-wrap gap-2">' +
        (gen ? '<span><i class="bi bi-film me-1"></i>' + ctx.esc(gen) + "</span>" : "") +
        (dur ? '<span><i class="bi bi-clock me-1"></i>' + ctx.esc(dur) + "</span>" : "") +
        "</div>" +
        "</div>" +
        "</div>";
    }

    function renderListOnly() {
      var container = ctx.$("#sched-list");
      if (!container) return;
      var list = filteredShowtimes();
      if (!list.length) {
        container.innerHTML = ctx.stateBox("🗓️", "Không có suất chiếu phù hợp", "Thử chọn ngày khác, bỏ bớt bộ lọc cụm rạp hoặc đổi từ khóa tìm kiếm.");
        return;
      }

      if (state.mode === "movie") {
        var byMovie = {}, mOrder = [];
        list.forEach(function (s) {
          if (!byMovie[s.movieId]) { byMovie[s.movieId] = []; mOrder.push(s.movieId); }
          byMovie[s.movieId].push(s);
        });
        container.innerHTML = mOrder.map(function (mid) {
          var mv = movieMap[mid];
          var sts = byMovie[mid];
          var byCinema = {}, cOrder = [];
          sts.forEach(function (s) {
            if (!byCinema[s.cinema]) { byCinema[s.cinema] = []; cOrder.push(s.cinema); }
            byCinema[s.cinema].push(s);
          });
          return '<article class="sched-card mb-3">' +
            movieMetaHtml(mv, mid) +
            '<div class="sched-cinemas mt-3">' +
            cOrder.map(function (cName) {
              return '<div class="sched-cinema-row">' +
                '<div class="sched-cinema-name"><i class="bi bi-geo-alt-fill text-danger me-2"></i>' + ctx.esc(cName) + "</div>" +
                '<div class="times-grid">' + byCinema[cName].map(renderChip).join("") + "</div>" +
                "</div>";
            }).join("") +
            "</div>" +
            "</article>";
        }).join("");
      } else {
        var byCin = {}, cinOrder = [];
        list.forEach(function (s) {
          if (!byCin[s.cinema]) { byCin[s.cinema] = []; cinOrder.push(s.cinema); }
          byCin[s.cinema].push(s);
        });
        container.innerHTML = cinOrder.map(function (cName) {
          var sts = byCin[cName];
          var byM = {}, mo = [];
          sts.forEach(function (s) {
            if (!byM[s.movieId]) { byM[s.movieId] = []; mo.push(s.movieId); }
            byM[s.movieId].push(s);
          });
          return '<article class="sched-card mb-3">' +
            '<h2 class="cinema-name mb-3"><i class="bi bi-geo-alt-fill text-danger me-2"></i>' + ctx.esc(cName) + "</h2>" +
            '<div class="d-flex flex-column gap-3">' +
            mo.map(function (mid) {
              return '<div class="sched-cinema-movie">' +
                movieMetaHtml(movieMap[mid], mid) +
                '<div class="times-grid mt-2">' + byM[mid].map(renderChip).join("") + "</div>" +
                "</div>";
            }).join("") +
            "</div>" +
            "</article>";
        }).join("");
      }

      ctx.$$("#sched-list [data-book]").forEach(function (btn) {
        btn.onclick = function () {
          location.hash = "#/book/" + btn.getAttribute("data-book");
        };
      });
    }

    function render() {
      var body = ctx.$("#sched-body");
      if (!body) return;
      if (stErr && !showtimes.length) {
        body.innerHTML = ctx.errorBox(stErr);
        ctx.bindRetry(loadAll);
        return;
      }

      var cinemas = [];
      showtimes.forEach(function (s) {
        if (s.cinema && cinemas.indexOf(s.cinema) < 0) cinemas.push(s.cinema);
      });
      var genres = [];
      movies.forEach(function (m) {
        var gs = m.genres && m.genres.length ? m.genres : (m.genre ? [m.genre] : []);
        gs.forEach(function (g) { if (g && genres.indexOf(g) < 0) genres.push(g); });
      });

      var softNote = mvSoftFailed
        ? '<div class="alert alert-warning py-2 px-3 small mb-3"><i class="bi bi-info-circle me-2"></i>Thông tin chi tiết phim tạm thời chưa tải đủ, lịch chiếu vẫn hiển thị bình thường.</div>'
        : "";

      body.innerHTML =
        softNote +
        '<div class="soa-date-tabs mb-3" role="tablist" aria-label="Chọn ngày chiếu">' +
        days.map(function (d) {
          var w = ctx.when(d + " 00:00");
          return '<button type="button" class="soa-date-tab' + (d === state.day ? " active" : "") + '" data-day="' + d + '" role="tab" aria-selected="' + (d === state.day) + '">' +
            "<small>" + ctx.dayLabel(d) + "</small><b>" + w.dm + "</b></button>";
        }).join("") +
        "</div>" +
        '<div class="sched-filters mb-4">' +
        '<div class="sched-cinema-chips" role="group" aria-label="Lọc theo cụm rạp">' +
        '<button type="button" class="sched-chip' + (state.cinema === "ALL" ? " active" : "") + '" data-cinema="ALL">Tất cả rạp</button>' +
        cinemas.map(function (c) {
          return '<button type="button" class="sched-chip' + (state.cinema === c ? " active" : "") + '" data-cinema="' + ctx.esc(c) + '">' + ctx.esc(c) + "</button>";
        }).join("") +
        "</div>" +
        '<div class="sched-filter-right">' +
        '<select id="schedGenre" class="form-select form-select-sm sched-genre-select" aria-label="Lọc theo thể loại">' +
        '<option value="ALL">Tất cả thể loại</option>' +
        genres.map(function (g) {
          return '<option value="' + ctx.esc(g) + '"' + (state.genre === g ? " selected" : "") + ">" + ctx.esc(g) + "</option>";
        }).join("") +
        "</select>" +
        '<div class="soa-search">' +
        '<i class="bi bi-search soa-search-icon"></i>' +
        '<input type="search" class="soa-search-input" id="schedSearch" placeholder="Tìm tên phim..." value="' + ctx.esc(state.query) + '" aria-label="Tìm tên phim">' +
        "</div>" +
        "</div>" +
        "</div>" +
        '<div id="sched-list"></div>';

      ctx.$$(".sched-mode-group [data-mode]").forEach(function (btn) {
        var m = btn.getAttribute("data-mode");
        btn.className = "btn btn-sm " + (state.mode === m ? "btn-primary" : "btn-outline-light");
        btn.onclick = function () {
          state.mode = m;
          ctx.$$(".sched-mode-group [data-mode]").forEach(function (b) {
            b.className = "btn btn-sm " + (b.getAttribute("data-mode") === state.mode ? "btn-primary" : "btn-outline-light");
          });
          renderListOnly();
        };
      });

      ctx.$$("#sched-body .soa-date-tab").forEach(function (b) {
        b.onclick = function () {
          state.day = b.getAttribute("data-day");
          ctx.$$("#sched-body .soa-date-tab").forEach(function (x) {
            var act = x.getAttribute("data-day") === state.day;
            x.classList.toggle("active", act);
            x.setAttribute("aria-selected", act ? "true" : "false");
          });
          renderListOnly();
          loadDayAvailability(state.day, false);
        };
      });

      ctx.$$("#sched-body [data-cinema]").forEach(function (b) {
        b.onclick = function () {
          state.cinema = b.getAttribute("data-cinema");
          ctx.$$("#sched-body [data-cinema]").forEach(function (x) {
            x.classList.toggle("active", x.getAttribute("data-cinema") === state.cinema);
          });
          renderListOnly();
        };
      });

      var genreEl = ctx.$("#schedGenre");
      if (genreEl) genreEl.onchange = function () { state.genre = genreEl.value; renderListOnly(); };

      var searchEl = ctx.$("#schedSearch");
      if (searchEl) searchEl.oninput = function () { state.query = searchEl.value; renderListOnly(); };

      renderListOnly();
    }

    await loadAll();
    ctx.every(refreshAvailability, 30000);
  };
})();
