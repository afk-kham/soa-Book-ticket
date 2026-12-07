/**
 * SOA Cinema — Client Application (Bootstrap 5.3 + Dark Cinema Theme)
 * Đầy đủ logic nghiệp vụ:
 * - Định tuyến URL Hash (#/, #/movie/:id, #/book/:mid/:sid, #/pay/:id, #/ticket/:id, #/my, #/login, #/register)
 * - Hero Carousel tự chuyển 6s, 4-6 phim nổi bật, thanh tiến độ, tạm dừng hover/touch, swipe mobile
 * - Poster thật 2:3, ảnh backdrop, Modal xem YouTube trailer chính thức (tắt video khi đóng modal)
 * - Vé điện tử Code 128 mã vạch 1D thuần JS SVG, thiết kế vé răng cưa đục lỗ, in ấn tối ưu
 * - Giữ ghế 10 phút, đếm ngược MM:SS, cảnh báo đỏ khi <60s
 * - Cập nhật sơ đồ ghế 5s/lần, tự bỏ chọn ghế nếu bị người khác đặt
 * - Toàn bộ thông báo tiếng Việt thân thiện, che giấu chi tiết kỹ thuật
 */
(function () {
  "use strict";

  var $ = function (s, root) { return (root || document).querySelector(s); };
  var $$ = function (s, root) { return Array.prototype.slice.call((root || document).querySelectorAll(s)); };
  var esc = function (v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  };
  var _vnd = new Intl.NumberFormat("vi-VN");
  function formatVND(n) { return _vnd.format(Math.round(Number(n) || 0)) + " đ"; }
  var money = formatVND;
  function unitPriceOf(b) {
    if (!b) return 0;
    if (b.unitPrice != null && Number(b.unitPrice) > 0) return Number(b.unitPrice);
    var count = Array.isArray(b.seats) && b.seats.length ? b.seats.length : 1;
    return Math.round(Number(b.totalPrice || 0) / count);
  }
  var STATUS = { PAID: "Đã thanh toán", PENDING: "Chờ thanh toán", CANCELLED: "Đã hủy" };
  var DOW = ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"];
  var MAP = window.SEAT_MAP || { rows: "ABCDEF", cols: 10, aisleAfter: [5], maxSeats: 10 };
  var METHODS = window.PAYMENT_METHODS || [];
  var BANK = window.BANK_ACCOUNT || {};
  var TOTAL_SEATS = MAP.rows.length * MAP.cols;

  var user = null;
  try { user = JSON.parse(sessionStorage.getItem("soa.user") || "null"); } catch (e) { }
  if (user && user.role === "ADMIN") {
    user = null;
    try { sessionStorage.removeItem("soa.user"); } catch (e) { }
  }

  var ICON_SEARCH = '<i class="bi bi-search"></i>';
  var ICON_COPY = '<i class="bi bi-clipboard"></i>';
  var ICON_PLAY = '<i class="bi bi-play-circle-fill"></i>';

  /* ---------- Quản lý vòng đời trang & hẹn giờ ---------- */
  var timers = [], leaveHooks = [], page = 0, _accountDirty = false;
  function every(fn, ms) {
    // U2: tạm dừng polling khi tab bị ẩn, đồng bộ ngay khi người dùng quay lại tab
    var id = setInterval(function () {
      if (document.visibilityState === "hidden") return;
      fn();
    }, ms);
    timers.push(id);
    if (ms >= 3000) {
      var onVis = function () {
        if (document.visibilityState === "visible") fn();
      };
      document.addEventListener("visibilitychange", onVis);
      onLeave(function () { document.removeEventListener("visibilitychange", onVis); });
    }
  }
  function onLeave(fn) { leaveHooks.push(fn); }
  function leave() {
    timers.forEach(clearInterval);
    timers = [];
    leaveHooks.forEach(function (fn) { try { fn(); } catch (e) {} });
    leaveHooks = [];
    page++;
    _accountDirty = false;
    window.onbeforeunload = null;
  }
  function current() {
    var p = page;
    return function () { return p === page; };
  }

  /* ---------- Thông báo lỗi thân thiện ---------- */
  var DOWN = {
    movie: "Không tải được danh mục phim lúc này. Vui lòng thử lại sau ít phút.",
    showtime: "Không tải được lịch chiếu lúc này. Vui lòng thử lại sau ít phút.",
    user: "Hệ thống tài khoản đang tạm gián đoạn. Vui lòng thử lại sau ít phút.",
    booking: "Hệ thống đặt vé đang tạm gián đoạn. Vui lòng thử lại sau ít phút.",
    payment: "Cổng thanh toán đang tạm gián đoạn. Ghế của bạn vẫn được giữ — vui lòng thử lại sau ít phút."
  };
  var FRIENDLY = {
    PAYMENT_SERVICE_UNAVAILABLE: "Cổng thanh toán đang tạm gián đoạn. Ghế của bạn vẫn được giữ — vui lòng thử lại sau ít phút.",
    PAYMENT_SERVICE_ERROR: "Giao dịch chưa hoàn tất. Vui lòng thử lại sau ít phút.",
    VNPAY_NOT_CONFIGURED: "Cổng thanh toán này tạm thời chưa sẵn sàng.",
    PAYMENT_IN_PROGRESS: "Giao dịch thanh toán đang được xử lý. Vui lòng đợi trong giây lát.",
    PAYMENT_AMOUNT_MISMATCH: "Số tiền thanh toán chưa khớp với đơn đặt vé. Vui lòng liên hệ hỗ trợ.",
    PAID_NOT_DELETABLE: "Vé đã thanh toán không thể xóa.",
    SHOWTIME_CLOSED: "Suất chiếu đã bắt đầu, không thể tiếp tục thanh toán.",
    OTP_REQUIRED: "Vui lòng nhập mã OTP gửi tới email để xác nhận thanh toán.",
    OTP_INVALID: "Mã OTP không đúng. Vui lòng kiểm tra lại email và nhập lại.",
    OTP_EXPIRED: "Mã OTP đã hết hạn. Vui lòng bấm Gửi lại mã để nhận mã mới.",
    OTP_LOCKED: "Bạn đã nhập sai mã OTP quá nhiều lần. Vui lòng thử lại sau ít phút.",
    OTP_TOO_SOON: "Bạn vừa yêu cầu mã OTP. Vui lòng đợi giây lát trước khi gửi lại.",
    USER_NOT_FOUND: "Tài khoản không tồn tại. Vui lòng đăng nhập lại.",
    MOVIE_NOT_FOUND: "Phim này không còn tồn tại.",
    SHOWTIME_NOT_FOUND: "Suất chiếu không còn tồn tại, vui lòng chọn suất khác.",
    BOOKING_CANCELLED: "Đơn đã hết thời gian giữ ghế hoặc đã bị hủy.",
    ALREADY_PAID: "Đơn này đã được thanh toán.",
    UNAUTHORIZED: "Phiên đăng nhập đã hết hạn hoặc không hợp lệ. Vui lòng đăng nhập lại.",
    NOTIFICATION_SERVICE_ERROR: "Chưa gửi được mã OTP qua email. Vui lòng thử lại sau ít phút.",
    NOTIFICATION_SERVICE_UNAVAILABLE: "Dịch vụ gửi email đang tạm gián đoạn. Vui lòng thử lại sau ít phút.",
    EMAIL_REQUIRED: "Tài khoản chưa có email để nhận mã OTP. Vui lòng liên hệ hỗ trợ hoặc cập nhật email.",
    FORBIDDEN: "Bạn không có quyền thanh toán đơn này.",
    NOT_FOUND: "Không tìm thấy thông tin yêu cầu.",
    INTERNAL_ERROR: "Hệ thống đang bận. Vui lòng thử lại sau ít phút."
  };
  var TECHNICAL = /service|sql|http|json|endpoint|exception|null|\b[a-z]+Id\b/i;

  function friendly(code, message) {
    if (FRIENDLY[code]) return FRIENDLY[code];
    if (/_SERVICE_(UNAVAILABLE|ERROR)$/.test(code || "")) return "Hệ thống đang bận. Vui lòng thử lại sau ít phút.";
    return message && !TECHNICAL.test(message) ? message : "Đã có lỗi xảy ra. Vui lòng thử lại sau.";
  }

  /* ---------- Banner ngoại tuyến toàn cục (U1) ---------- */
  function syncOfflineBanner() {
    var el = document.getElementById("soa-offline-banner");
    var offline = typeof navigator !== "undefined" && navigator.onLine === false;
    if (offline) {
      if (!el) {
        el = document.createElement("div");
        el.id = "soa-offline-banner";
        el.setAttribute("role", "status");
        el.setAttribute("aria-live", "polite");
        el.className = "alert alert-danger text-center mb-0 py-2 rounded-0 small fw-semibold";
        el.style.cssText = "position:sticky;top:0;z-index:2000;";
        el.innerHTML = '<i class="bi bi-wifi-off me-2"></i>Mất kết nối mạng. Vui lòng kiểm tra Internet để tiếp tục đặt vé.';
        document.body.insertBefore(el, document.body.firstChild);
      }
    } else if (el) {
      el.remove();
    }
  }
  window.addEventListener("offline", syncOfflineBanner);
  window.addEventListener("online", syncOfflineBanner);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", syncOfflineBanner);
  else syncOfflineBanner();

  async function call(svc, method, path, body, tokenOverride, extraHeaders) {
    var res, json;
    var isSlowPath = /\/(pay|otp|vnpay)(\b|$|\?)/.test(path || "");
    var timeoutMs = isSlowPath ? 22000 : 10000;
    var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, timeoutMs) : null;
    try {
      var headers = body ? { "Content-Type": "application/json" } : {};
      if (extraHeaders) Object.keys(extraHeaders).forEach(function (k) { headers[k] = extraHeaders[k]; });
      // Booking xác minh JWT khi bật JWT_REQUIRED: gửi token của phiên đăng nhập hoặc payToken quét QR
      var tok = tokenOverride || (user && user.token);
      if (tok && (svc === "booking" || (svc === "user" && !/^demo-token-/.test(tok)))) {
        headers["Authorization"] = "Bearer " + tok;
      }
      res = await fetch(API[svc] + path, {
        method: method,
        headers: headers,
        body: body ? JSON.stringify(body) : undefined,
        cache: "no-store",
        signal: ctrl ? ctrl.signal : undefined
      });
    } catch (e) {
      if (e && e.name === "AbortError") {
        var toErr = new Error("Yêu cầu quá thời gian chờ. Vui lòng thử lại sau.");
        toErr.code = "TIMEOUT";
        throw toErr;
      }
      var down = new Error(DOWN[svc] || "Không kết nối được dịch vụ.");
      down.code = "SERVICE_DOWN";
      throw down;
    } finally {
      if (timer) clearTimeout(timer);
    }
    try { json = await res.json(); } catch (e) { json = null; }
    if (!res.ok || !json || json.status !== "success") {
      var code = json && json.code;
      var msgText = (svc === "user" && path === "/api/login" && code === "UNAUTHORIZED")
        ? ((json && json.message && !TECHNICAL.test(json.message)) ? json.message : "Tên đăng nhập hoặc mật khẩu không đúng.")
        : friendly(code, json && json.message);
      var err = new Error(msgText);
      err.code = code;
      err.httpStatus = res.status;
      if (code === "UNAUTHORIZED" && svc === "booking" && user && !tokenOverride && !/^#\/confirm-pay\//.test(location.hash)) {  // token hết hạn/không hợp lệ: đăng nhập lại
        sessionStorage.removeItem("soa.user");
        user = null;
        sessionStorage.setItem("soa.expired", "1");
        sessionStorage.setItem("soa.next", location.hash);
        location.hash = "#/login";
      }
      throw err;
    }
    return json.data;
  }

  async function soft(svc, path, fallback) {
    try { return await call(svc, "GET", path); } catch (e) { return fallback; }
  }

  function byId(list) {
    var o = {};
    (list || []).forEach(function (x) { o[x.id] = x; });
    return o;
  }

  /* ---------- Xử lý dữ liệu phim mở rộng (movie-extras) ---------- */
  function enrichMovie(m) {
    if (!m) return m;
    if (window.mergeMovieExtras) return window.mergeMovieExtras(m);
    return m;
  }

  function enrichMovies(list) {
    return (list || []).map(enrichMovie);
  }

  /* ---------- Thời gian & định dạng (chuẩn múi giờ Asia/Ho_Chi_Minh) ---------- */
  var VN_TZ = "Asia/Ho_Chi_Minh";
  var _vnFmt = (typeof Intl !== "undefined" && Intl.DateTimeFormat)
    ? new Intl.DateTimeFormat("en-GB", {
        timeZone: VN_TZ,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        weekday: "short",
        hour12: false
      })
    : null;
  var _DOW_MAP = { Sun: "CN", Mon: "T2", Tue: "T3", Wed: "T4", Thu: "T5", Fri: "T6", Sat: "T7" };

  function toDate(t) {
    if (t instanceof Date) return isNaN(t.getTime()) ? null : t;
    var s = String(t || "").trim();
    if (!s) return null;
    if (/(Z|[+-]\d{2}:?\d{2})$/i.test(s)) {
      var dIso = new Date(s.replace(" ", "T"));
      return isNaN(dIso.getTime()) ? null : dIso;
    }
    var m = s.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/);
    if (!m) return null;
    var isoVn = m[1] + "-" + m[2] + "-" + m[3] + "T" + (m[4] || "00") + ":" + (m[5] || "00") + ":" + (m[6] || "00") + "+07:00";
    var dVn = new Date(isoVn);
    return isNaN(dVn.getTime()) ? null : dVn;
  }
  function _vnParts(d) {
    if (!_vnFmt) {
      var shifted = new Date(d.getTime() + 7 * 3600 * 1000);
      return {
        year: String(shifted.getUTCFullYear()),
        month: ("0" + (shifted.getUTCMonth() + 1)).slice(-2),
        day: ("0" + shifted.getUTCDate()).slice(-2),
        hour: ("0" + shifted.getUTCHours()).slice(-2),
        minute: ("0" + shifted.getUTCMinutes()).slice(-2),
        dow: DOW[shifted.getUTCDay()]
      };
    }
    var map = {};
    _vnFmt.formatToParts(d).forEach(function (p) { map[p.type] = p.value; });
    var hh = map.hour === "24" ? "00" : map.hour;
    return {
      year: map.year,
      month: map.month,
      day: map.day,
      hour: hh,
      minute: map.minute,
      dow: _DOW_MAP[map.weekday] || DOW[d.getDay()]
    };
  }
  function ymd(d) {
    var dt = toDate(d);
    if (!dt) return "";
    var p = _vnParts(dt);
    return p.year + "-" + p.month + "-" + p.day;
  }
  function when(t) {
    var d = toDate(t);
    if (!d) return { date: "", hm: String(t || ""), dm: "", dow: "", full: String(t || "") };
    var p = _vnParts(d);
    var hm = p.hour + ":" + p.minute;
    var dm = p.day + "/" + p.month;
    return { date: p.year + "-" + p.month + "-" + p.day, hm: hm, dm: dm, dow: p.dow, full: hm + " · " + p.dow + ", " + dm + "/" + p.year };
  }
  function dayLabel(dateStr) {
    var nowMs = Date.now();
    var today = ymd(new Date(nowMs));
    var tomorrow = ymd(new Date(nowMs + 86400000));
    return dateStr === today ? "Hôm nay" : dateStr === tomorrow ? "Ngày mai" : when(dateStr + " 00:00").dow;
  }
  function upcoming(s) { var d = toDate(s.time); return d && d > new Date(); }
  function mmss(ms) {
    var s = Math.max(0, Math.ceil(ms / 1000));
    return ("0" + Math.floor(s / 60)).slice(-2) + ":" + ("0" + s % 60).slice(-2);
  }
  function duration(min) {
    min = Number(min) || 0;
    var h = Math.floor(min / 60), m = min % 60;
    return h ? h + " giờ" + (m ? " " + m + " phút" : "") : m + " phút";
  }
  function shortDuration(min) {
    min = Number(min) || 0;
    var h = Math.floor(min / 60), m = min % 60;
    if (!h) return m + "p";
    return m ? h + "h" + (m < 10 ? "0" + m : m) : h + "h";
  }
  function nowHMS() { return new Date().toLocaleTimeString("vi-VN"); }

  function badge(s) {
    return '<span class="badge status-' + esc(s) + '">' + esc(STATUS[s] || s) + "</span>";
  }
  function code(b) {
    return "SOA" + ("00000" + b.id).slice(-6);
  }
  var LEGACY_METHODS = {
    BANK_TRANSFER: { value: "BANK_TRANSFER", label: "QR chuyển khoản (OTP)", logo: "QR" },
    VNPAY: { value: "VNPAY", label: "VNPAY Sandbox", logo: "VNPAY" },
    CASH: { value: "CASH", label: "Tiền mặt", logo: "CASH" }
  };
  function methodOf(v) {
    return METHODS.filter(function (p) { return p.value === v; })[0] || LEGACY_METHODS[v];
  }

  /* ---------- Poster & Backdrop ---------- */
  var PAL = [
    ["#7c2d12", "#f97316"], ["#1e3a8a", "#6366f1"], ["#4c1d95", "#db2777"],
    ["#064e3b", "#14b8a6"], ["#7f1d1d", "#f43f5e"], ["#713f12", "#eab308"],
    ["#0c4a6e", "#06b6d4"], ["#3b0764", "#a855f7"]
  ];
  var GENRE_ICON = [
    [/hành động|action/i, "💥"], [/viễn tưởng|sci/i, "🚀"], [/hoạt hình|anim/i, "🎨"],
    [/kinh dị|horror/i, "👻"], [/hài|comedy/i, "😂"], [/tình cảm|lãng mạn|romance/i, "💕"],
    [/tâm lý|drama/i, "🎭"], [/phiêu lưu/i, "🧭"], [/hình sự|crime/i, "🕵️"], [/gia đình/i, "👨‍👩‍👧"]
  ];
  function hash(s) {
    var h = 0; s = String(s || "");
    for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
    return Math.abs(h);
  }
  function palette(m) {
    var p = PAL[hash(m && m.title) % PAL.length];
    return "--p1:" + p[0] + ";--p2:" + p[1];
  }
  function genreIcon(g) {
    for (var i = 0; i < GENRE_ICON.length; i++) {
      if (GENRE_ICON[i][0].test(g || "")) return GENRE_ICON[i][1];
    }
    return "🎬";
  }

  function safeImgUrl(u) {
    var s = String(u || "").trim();
    if (!s) return "";
    if (/^https?:\/\/[^\s"'<>()]+$/i.test(s)) return s;
    if (/^(?:assets|img)\/[\w./-]+$/i.test(s) && s.indexOf("..") < 0) return s;
    return "";
  }

  function getPosterSources(m) {
    m = m || {};
    var list = [];
    if (m.posterUrl && safeImgUrl(m.posterUrl)) list.push(safeImgUrl(m.posterUrl));
    if (m.poster) {
      var p = String(m.poster).trim();
      if (/^https?:\/\//i.test(p) && safeImgUrl(p)) list.push(safeImgUrl(p));
      else {
        var fn = p.replace(/^.*[\\/]/, "");
        if (/^[\w.-]+$/.test(fn)) {
          list.push((window.POSTER_DIR || "assets/posters/") + fn);
          list.push("assets/posters/" + fn);
          list.push("img/posters/" + fn);
          list.push("img/posters/" + fn.replace(/\.(jpe?g|png|webp)$/i, ".svg"));
          list.push("assets/posters/" + fn.replace(/\.(jpe?g|png|webp)$/i, ".svg"));
        }
      }
    }
    if (m.remotePosterUrl && safeImgUrl(m.remotePosterUrl)) list.push(safeImgUrl(m.remotePosterUrl));
    return list.filter(function (v, idx, arr) { return v && arr.indexOf(v) === idx; });
  }

  window.SOA_posterFail = function (img) {
    var alts = (img.getAttribute("data-alt") || "").split("|").filter(Boolean);
    if (alts.length) {
      var next = safeImgUrl(alts[0]);
      img.setAttribute("data-alt", alts.slice(1).join("|"));
      if (next) { img.src = next; return; }
    }
    img.style.display = "none";
    if (img.parentNode) img.parentNode.classList.add("poster-fallback");
  };

  function ageBadge(age) {
    if (!age) return "";
    var map = { P: "age-p", K: "age-k", T13: "age-t13", T16: "age-t16", T18: "age-t18", C: "age-c" };
    var cls = map[age] || "age-t18";
    return '<span class="age-badge ' + cls + '">' + esc(age) + "</span>";
  }

  function poster(m, cls, eager) {
    m = enrichMovie(m) || { title: "Phim" };
    var srcs = getPosterSources(m);
    var isSmall = /\b(sm|is-small|ticket-poster|schedule-poster)\b/.test(cls || "");
    var age = (!isSmall && m.ageRating) ? ageBadge(m.ageRating) : "";
    var loadAttr = eager ? ' fetchpriority="high" decoding="async"' : ' loading="lazy" decoding="async"';
    var imgTag = srcs.length
      ? '<img src="' + esc(srcs[0]) + '" data-alt="' + esc(srcs.slice(1).join("|")) + '" alt="Poster phim ' + esc(m.title) +
      '"' + loadAttr + ' onload="this.parentNode.classList.add(\'has-img\')" onerror="SOA_posterFail(this)">'
      : "";

    return '<div class="poster soa-poster ' + (isSmall ? "is-small " : "") + (cls || "") + '" style="' + palette(m) + '">' +
      imgTag +
      age +
      '<div class="poster-fallback-info">' +
      '<span class="poster-emoji">' + genreIcon(m.genre) + "</span>" +
      '<span class="poster-title">' + esc(m.title) + "</span>" +
      "</div>" +
      "</div>";
  }

  function backdrop(m, defer) {
    m = enrichMovie(m) || {};
    var bg = safeImgUrl(m.backdropUrl || m.remoteBackdropUrl || m.posterUrl);
    var style = palette(m);
    if (bg && !defer) {
      style += ";background-image:linear-gradient(to right, rgba(10,12,19,0.92) 20%, rgba(10,12,19,0.6) 60%, rgba(10,12,19,0.85) 100%), url('" + esc(bg) + "')";
    }
    return '<div class="hero-bg"' + (bg && defer ? ' data-bg="' + esc(bg) + '"' : "") + ' style="' + style + '"></div>';
  }

  /* ---------- Modal Trailer YouTube Chuyên Nghiệp (M4) ---------- */
  var trailerModalInstance = null;
  var ytPlayer = null;
  var ytWatchdogTimer = null;
  var currentTrailerQueue = [];
  var currentTrailerIndex = 0;
  var currentTrailerTitle = "";
  var currentTrailerBackdrop = "";

  function loadYouTubeIframeApi() {
    if (window.YT && window.YT.Player) return;
    if (document.getElementById("yt-iframe-api-script")) return;
    var tag = document.createElement("script");
    tag.id = "yt-iframe-api-script";
    tag.src = "https://www.youtube.com/iframe_api";
    var firstScriptTag = document.getElementsByTagName("script")[0];
    if (firstScriptTag && firstScriptTag.parentNode) {
      firstScriptTag.parentNode.insertBefore(tag, firstScriptTag);
    } else {
      document.head.appendChild(tag);
    }
  }

  function stopAndCleanTrailer() {
    if (ytWatchdogTimer) {
      clearTimeout(ytWatchdogTimer);
      ytWatchdogTimer = null;
    }
    if (ytPlayer) {
      try {
        if (ytPlayer.stopVideo) ytPlayer.stopVideo();
        if (ytPlayer.destroy) ytPlayer.destroy();
      } catch (e) { }
      ytPlayer = null;
    }
    var modalBody = document.getElementById("trailerModalBody");
    if (modalBody) {
      modalBody.innerHTML = '<div id="trailerPlayerHost" class="w-100 h-100 ratio ratio-16x9"></div>';
    }
  }

  var _loadedScripts = {};
  var ASSET_VER = "20261207";
  function loadScript(src) {
    if (_loadedScripts[src]) return _loadedScripts[src];
    _loadedScripts[src] = new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = src + (src.indexOf("?") >= 0 ? "&" : "?") + "v=" + ASSET_VER;
      s.async = true;
      s.onload = function () { resolve(); };
      s.onerror = function () {
        delete _loadedScripts[src];
        reject(new Error("Không tải được tài nguyên " + src));
      };
      document.head.appendChild(s);
    });
    return _loadedScripts[src];
  }

  function initTrailerModal() {
    var el = document.getElementById("trailerModal");
    if (!el || !window.bootstrap) return;
    trailerModalInstance = new bootstrap.Modal(el);
    el.addEventListener("hidden.bs.modal", stopAndCleanTrailer);
  }

  function renderTrailerFallback(title, youtubeId, backdropUrl) {
    if (ytWatchdogTimer) { clearTimeout(ytWatchdogTimer); ytWatchdogTimer = null; }
    var modalBody = document.getElementById("trailerModalBody");
    if (!modalBody) return;
    var bgStyle = backdropUrl
      ? 'background: linear-gradient(rgba(10,12,19,0.88), rgba(10,12,19,0.96)), url(\'' + esc(backdropUrl) + '\') center/cover;'
      : 'background: #0a0c13;';
    modalBody.innerHTML =
      '<div class="d-flex flex-column align-items-center justify-content-center p-4 text-center w-100 h-100 text-light" style="' + bgStyle + '">' +
      '<i class="bi bi-shield-lock-fill text-warning fs-1 mb-2"></i>' +
      '<h5 class="text-white mb-2">' + esc(title) + '</h5>' +
      '<p class="small mb-4" style="max-width: 440px; color: #cbd5e1;">' +
      'Không thể phát trực tiếp trailer phim này do cài đặt bản quyền hoặc giới hạn nhúng của nhà phát hành.' +
      '</p>' +
      '<div class="d-flex gap-2 flex-wrap justify-content-center">' +
      '<a href="https://www.youtube.com/watch?v=' + encodeURIComponent(youtubeId) + '" target="_blank" rel="noopener noreferrer" class="btn btn-danger px-4 py-2">' +
      '<i class="bi bi-youtube me-2"></i>Mở xem trên YouTube ↗' +
      '</a>' +
      '<a href="https://www.youtube.com/results?search_query=' + encodeURIComponent(title + ' trailer chính thức') + '" target="_blank" rel="noopener noreferrer" class="btn px-4 py-2" style="border: 1px solid rgba(255,255,255,0.45); color: #ffffff; background: rgba(255,255,255,0.08);">' +
      '<i class="bi bi-search me-2"></i>Tìm trailer trên YouTube ↗' +
      '</a>' +
      '</div>' +
      '</div>';
  }

  function playNextTrailerId() {
    if (ytWatchdogTimer) {
      clearTimeout(ytWatchdogTimer);
      ytWatchdogTimer = null;
    }
    if (currentTrailerIndex >= currentTrailerQueue.length) {
      renderTrailerFallback(currentTrailerTitle, currentTrailerQueue[0] || "", currentTrailerBackdrop);
      return;
    }

    var nextId = currentTrailerQueue[currentTrailerIndex];
    currentTrailerIndex++;

    var modalBody = document.getElementById("trailerModalBody");
    if (!modalBody) return;

    modalBody.innerHTML = '<iframe id="trailerIframe" src="https://www.youtube-nocookie.com/embed/' + encodeURIComponent(nextId) + '?autoplay=1&enablejsapi=1&rel=0&playsinline=1" title="' + esc(currentTrailerTitle) + '" class="w-100 h-100 border-0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>';

    // Watchdog timer 8s tự động chuyển sang video dự phòng tiếp theo nếu chưa chạy hoặc bị chặn
    ytWatchdogTimer = setTimeout(function () {
      if (currentTrailerIndex < currentTrailerQueue.length) {
        playNextTrailerId();
      } else {
        renderTrailerFallback(currentTrailerTitle, currentTrailerQueue[0] || "", currentTrailerBackdrop);
      }
    }, 8000);

    // Bắt sự kiện thông qua YT.Player nếu API đã sẵn sàng
    if (window.YT && window.YT.Player) {
      try {
        if (ytPlayer && ytPlayer.destroy) ytPlayer.destroy();
        ytPlayer = new YT.Player("trailerIframe", {
          events: {
            onStateChange: function (event) {
              if (event.data === 1) { // 1 = PLAYING
                if (ytWatchdogTimer) {
                  clearTimeout(ytWatchdogTimer);
                  ytWatchdogTimer = null;
                }
              }
            },
            onError: function (event) {
              // Lỗi mã 2, 5, 100, 101, 150, 153 -> tự động chuyển backup
              playNextTrailerId();
            }
          }
        });
      } catch (err) { }
    }
  }

  function openTrailer(title, youtubeId, backupYoutubeId) {
    if (!youtubeId && (!window.MOVIE_EXTRAS || !title)) return;
    loadYouTubeIframeApi();
    var el = document.getElementById("trailerModal");
    var titleEl = document.getElementById("trailerTitle");
    if (!el) return;

    stopAndCleanTrailer();

    var extra = null;
    if (window.getMovieExtra) {
      extra = window.getMovieExtra(title);
    } else if (window.MOVIE_EXTRAS) {
      var norm = String(title || "").trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]/g, "");
      extra = window.MOVIE_EXTRAS[norm] || null;
    }

    var queue = [];
    if (extra && Array.isArray(extra.youtubeIds) && extra.youtubeIds.length) {
      queue = extra.youtubeIds.slice();
    } else {
      if (youtubeId) queue.push(youtubeId);
      if (backupYoutubeId && queue.indexOf(backupYoutubeId) < 0) queue.push(backupYoutubeId);
      if (extra && extra.youtubeId && queue.indexOf(extra.youtubeId) < 0) queue.push(extra.youtubeId);
    }

    if (!queue.length) return;

    currentTrailerQueue = queue;
    currentTrailerIndex = 0;
    currentTrailerTitle = title || "Trailer";
    currentTrailerBackdrop = (extra && (extra.backdropUrl || extra.remoteBackdropUrl || extra.posterUrl)) || "";

    if (titleEl) titleEl.textContent = currentTrailerTitle + " — Trailer chính thức";

    if (!trailerModalInstance && window.bootstrap) {
      trailerModalInstance = new bootstrap.Modal(el);
    }
    if (trailerModalInstance) trailerModalInstance.show();

    playNextTrailerId();
  }

  /* ---------- Modal xác nhận (Confirm Dialog) ---------- */
  var confirmModalInstance = null;
  function confirmDialog(title, message, onOk) {
    var el = document.getElementById("confirmModal");
    if (!el || !window.bootstrap) {
      if (window.confirm(message)) onOk();
      return;
    }
    var titleEl = document.getElementById("confirmTitle");
    var msgEl = document.getElementById("confirmMessage");
    var okBtn = document.getElementById("confirmOkBtn");
    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;

    if (!confirmModalInstance) {
      confirmModalInstance = new bootstrap.Modal(el);
    }

    okBtn.onclick = function () {
      confirmModalInstance.hide();
      if (typeof onOk === "function") onOk();
    };

    confirmModalInstance.show();
  }

  /* ---------- Khung chung & Toasts ---------- */
  function show(html) {
    var v = $("#view");
    v.innerHTML = html;
    v.focus();
  }

  function toast(msg, type) {
    var container = $("#toastContainer") || $("#toasts");
    var t = document.createElement("div");
    t.className = "toast align-items-center text-white bg-" + (type === "err" ? "danger" : type === "info" ? "info" : "success") + " border-0 show mb-2 shadow";
    t.setAttribute("role", "alert");
    t.setAttribute("aria-live", "assertive");
    t.setAttribute("aria-atomic", "true");
    t.innerHTML = '<div class="d-flex"><div class="toast-body d-flex align-items-center gap-2">' +
      '<i class="bi ' + (type === "err" ? "bi-exclamation-triangle-fill" : type === "info" ? "bi-info-circle-fill" : "bi-check-circle-fill") + '"></i>' +
      '<span>' + esc(msg) + '</span></div>' +
      '<button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Đóng"></button></div>';

    container.appendChild(t);
    setTimeout(function () {
      t.classList.remove("show");
      setTimeout(function () { t.remove(); }, 300);
    }, 4500);

    var closeBtn = t.querySelector("[data-bs-dismiss='toast']");
    if (closeBtn) closeBtn.onclick = function () { t.remove(); };
  }

  function stateBox(icon, title, text, action) {
    return '<div class="state"><div class="big">' + icon + "</div><h3>" + esc(title) + "</h3><p>" + esc(text) + "</p>" + (action || "") + "</div>";
  }

  function errorBox(e, retry) {
    return stateBox(
      e.code === "SERVICE_DOWN" ? "🔌" : "⚠️",
      e.code === "SERVICE_DOWN" ? "Mất kết nối tới hệ thống" : "Đã xảy ra lỗi",
      e.message,
      retry === false ? "" : '<button class="btn btn-outline-warning mt-3 px-4" data-retry>Thử lại</button>'
    );
  }

  function bindRetry(fn) {
    var b = $("[data-retry]");
    if (b) b.onclick = fn;
  }

  function back(href, label) {
    return '<a class="back d-inline-flex align-items-center gap-2 mb-3" href="' + href + '"><i class="bi bi-arrow-left"></i><span>' + esc(label) + "</span></a>";
  }

  function live(id) {
    if (!id) return "";
    return '<span class="d-none" id="' + esc(id) + '" aria-live="polite"></span>';
  }

  function liveTick(id, ok, onRetry) {
    var el = id ? document.getElementById(id) : null;
    if (!el) return;
    if (ok) {
      el.className = "d-none";
      el.innerHTML = "";
    } else {
      el.className = "badge bg-warning-subtle text-warning border border-warning d-inline-flex align-items-center gap-2 fw-semibold";
      el.innerHTML = '<span>⚠ Dữ liệu có thể đã cũ</span>' +
        (onRetry ? '<button type="button" class="btn btn-sm btn-link p-0 text-warning fw-bold text-decoration-underline" data-live-retry="1">Làm mới</button>' : "");
      if (onRetry) {
        var btn = el.querySelector("[data-live-retry]");
        if (btn) btn.onclick = function () { onRetry(); };
      }
    }
  }

  function steps(active) {
    var names = ["Chọn suất chiếu", "Chọn ghế", "Thanh toán", "Nhận vé"];
    return '<nav class="soa-stepper" aria-label="Tiến trình đặt vé">' +
      '<ol class="soa-stepper-list">' +
      names.map(function (n, i) {
        var isDone = i < active;
        var isCurrent = i === active;
        var cls = isDone ? "done" : isCurrent ? "active" : "";
        var aria = isCurrent ? ' aria-current="step"' : "";
        var icon = isDone ? '<i class="bi bi-check-lg" aria-hidden="true"></i>' : (i + 1);
        var item = '<li class="soa-step ' + cls + '"' + aria + '>' +
          '<span class="soa-step-num">' + icon + '</span>' +
          '<span class="soa-step-label">' + n + '</span>' +
          '</li>';
        var line = (i < names.length - 1) ? '<li class="soa-step-line ' + (i < active ? "done" : "") + '" aria-hidden="true"></li>' : "";
        return item + line;
      }).join("") +
      '</ol>' +
      '</nav>';
  }

  function needLogin(next) {
    if (user) return false;
    sessionStorage.setItem("soa.next", next || location.hash);
    toast("Vui lòng đăng nhập để tiếp tục", "info");
    location.hash = "#/login";
    return true;
  }

  async function copy(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      toast("Đã sao chép " + label);
    } catch (e) {
      toast("Không thể sao chép tự động, vui lòng chọn thủ công", "err");
    }
  }

  /* ---------- Giao diện Sáng / Tối (Theme) ---------- */
  function getTheme() {
    var saved = localStorage.getItem("soa.theme");
    if (saved === "light" || saved === "dark") return saved;
    return (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) ? "light" : "dark";
  }

  function applyTheme(theme) {
    var t = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-bs-theme", t);
    if (document.body) document.body.setAttribute("data-bs-theme", t);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", t === "light" ? "#f8fafc" : "#0a0c13");
    var btn = $("#themeToggle");
    if (btn) {
      btn.innerHTML = t === "light" ? '<i class="bi bi-moon-stars-fill"></i>' : '<i class="bi bi-sun-fill"></i>';
      btn.title = t === "light" ? "Chuyển sang nền tối" : "Chuyển sang nền sáng";
      btn.setAttribute("aria-label", btn.title);
    }
  }

  applyTheme(getTheme());
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: light)");
    if (mq.addEventListener) {
      mq.addEventListener("change", function (ev) {
        if (!localStorage.getItem("soa.theme")) applyTheme(ev.matches ? "light" : "dark");
      });
    }
  }

  function syncNavHeight() {
    var tb = $(".topbar");
    if (tb) {
      document.documentElement.style.setProperty("--soa-nav-h", Math.round(tb.getBoundingClientRect().height) + "px");
    }
  }
  window.addEventListener("resize", syncNavHeight, { passive: true });
  if (typeof ResizeObserver !== "undefined" && $(".topbar")) {
    new ResizeObserver(syncNavHeight).observe($(".topbar"));
  }

  /* ---------- Thanh điều hướng Topbar & Footer ---------- */
  function nav() {
    var h = (location.hash || "#/").split("?")[0];
    var mine = /^#\/(my|ticket|pay|result|account)(\/|$)/.test(h);
    var sched = /^#\/schedule(\/|$)/.test(h);
    var showing = /^#\/(now-showing|movie|book)(\/|$)/.test(h);
    var reg = /^#\/regulations(\/|$)/.test(h);
    var priv = /^#\/privacy(\/|$)/.test(h);
    var terms = /^#\/terms(\/|$)/.test(h);
    var links = [
      ["#/now-showing", "Phim", showing],
      ["#/schedule", "Lịch chiếu", sched],
      ["#/my", "Vé của tôi", mine]
    ];
    var curTheme = getTheme();
    var themeBtn =
      '<button type="button" class="btn btn-outline-light btn-sm px-2 theme-toggle-btn" id="themeToggle" ' +
      'title="' + (curTheme === "light" ? "Chuyển sang nền tối" : "Chuyển sang nền sáng") + '" ' +
      'aria-label="' + (curTheme === "light" ? "Chuyển sang nền tối" : "Chuyển sang nền sáng") + '">' +
      (curTheme === "light" ? '<i class="bi bi-moon-stars-fill"></i>' : '<i class="bi bi-sun-fill"></i>') +
      "</button>";

    $("#mainnav").innerHTML = links.map(function (l) {
      return '<a href="' + l[0] + '" class="' + (l[2] ? "active" : "") + '"' + (l[2] ? ' aria-current="page"' : "") + ">" + l[1] + "</a>";
    }).join("");

    var mLinks = $("#mobileNavLinks");
    if (mLinks) {
      mLinks.innerHTML = links.map(function (l) {
        return '<a href="' + l[0] + '" class="btn text-start py-2 px-3 ' + (l[2] ? "btn-primary fw-bold" : "btn-ghost") + '"' + (l[2] ? ' aria-current="page"' : "") + ">" + l[1] + "</a>";
      }).join("") + '<hr class="border-secondary my-2">' +
      '<a href="#/regulations" class="btn btn-ghost text-start py-2 px-3">Quy chế rạp chiếu</a>';
      $$("#mobileNavLinks a").forEach(function (a) {
        a.onclick = function () {
          var dr = $("#mobileNavDrawer");
          if (dr && window.bootstrap && bootstrap.Offcanvas) {
            var inst = bootstrap.Offcanvas.getInstance(dr);
            if (inst) inst.hide();
          }
        };
      });
    }

    $$(".cinema-footer a[href^='#/']").forEach(function (a) {
      var target = a.getAttribute("href");
      var isCur =
        (target === "#/now-showing" && showing) ||
        (target === "#/schedule" && sched) ||
        (target === "#/my" && mine) ||
        (target === "#/regulations" && reg) ||
        (target === "#/privacy" && priv) ||
        (target === "#/terms" && terms);
      a.classList.toggle("active", isCur);
      if (isCur) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });

    $("#account").innerHTML = '<div class="d-flex align-items-center gap-2">' + themeBtn + (user
      ? '<div class="dropdown">' +
      '<button class="user-chip dropdown-toggle btn btn-link text-decoration-none p-0" id="userMenuBtn" data-bs-toggle="dropdown" aria-expanded="false">' +
      '<span class="avatar">' + esc((user.username || "U").charAt(0).toUpperCase()) + "</span>" +
      '<span class="name">' + esc(user.username || "") + "</span>" +
      "</button>" +
      '<ul class="dropdown-menu dropdown-menu-end shadow" aria-labelledby="userMenuBtn">' +
      '<li><a class="dropdown-item" href="#/account"><i class="bi bi-person-circle me-2 text-warning"></i>Thông tin tài khoản</a></li>' +
      '<li><a class="dropdown-item" href="#/my"><i class="bi bi-ticket-perforated me-2 text-warning"></i>Vé của tôi</a></li>' +
      '<li><hr class="dropdown-divider border-secondary"></li>' +
      '<li><button class="dropdown-item text-danger" id="logout"><i class="bi bi-box-arrow-right me-2"></i>Đăng xuất</button></li>' +
      "</ul>" +
      "</div>"
      : '<a class="btn btn-outline-light btn-sm px-3" href="#/login">Đăng nhập</a>' +
      '<a class="btn btn-primary btn-sm px-3" href="#/register">Đăng ký</a>') +
      "</div>";

    var tb = $("#themeToggle");
    if (tb) {
      tb.onclick = function () {
        var next = getTheme() === "light" ? "dark" : "light";
        localStorage.setItem("soa.theme", next);
        applyTheme(next);
        syncNavHeight();
      };
    }
    syncNavHeight();

    var lo = $("#logout");
    if (lo) {
      lo.onclick = function () {
        function doLogout() {
          _accountDirty = false;
          user = null;
          sessionStorage.removeItem("soa.user");
          toast("Đã đăng xuất thành công");
          location.hash = "#/";
          nav();
        }
        if (_accountDirty) {
          confirmDialog(
            "Thay đổi chưa được lưu",
            "Bạn đang có chỉnh sửa hồ sơ chưa lưu. Bạn có chắc muốn đăng xuất và bỏ thay đổi?",
            doLogout
          );
          return;
        }
        doLogout();
      };
    }
  }

  function renderMovieCard(m, opts) {
    opts = opts || {};
    var showtimeText = opts.showtimeText || "";
    var showtimeClass = opts.showtimeClass || "none";
    var movieHref = "#/movie/" + m.id;
    return '<article class="mcard position-relative">' +
      '<div class="mcard-poster-wrap">' +
      poster(m) +
      '<div class="mcard-hover-overlay">' +
      (m.youtubeId ? '<button type="button" class="btn btn-outline-light btn-sm rounded-pill px-3 mcard-trailer-btn" data-trailer-id="' + esc(m.youtubeId) + '" data-trailer-title="' + esc(m.title) + '"><i class="bi bi-play-circle-fill text-danger me-1"></i>Xem trailer</button>' : "") +
      '<a href="' + movieHref + '" class="btn btn-primary btn-sm rounded-pill px-3 shadow mcard-overlay-cta">Chi tiết &amp; Đặt vé</a>' +
      '</div>' +
      '</div>' +
      '<div class="mcard-info">' +
      '<h3 class="mcard-title" title="' + esc(m.title) + '"><a class="mcard-link stretched-link text-reset text-decoration-none" href="' + movieHref + '">' + esc(m.title) + '</a></h3>' +
      '<div class="mcard-sub">' +
      '<span>' + esc(m.genre) + '</span> · <span>' + shortDuration(m.duration) + '</span>' +
      '</div>' +
      '<div class="mcard-showtimes ' + showtimeClass + '">' +
      '<span class="showtime-dot"></span>' +
      '<span class="showtime-text">' + esc(showtimeText) + '</span>' +
      '</div>' +
      (opts.extraSub ? '<div class="small text-secondary mt-1">' + esc(opts.extraSub) + '</div>' : "") +
      '<div class="mcard-footer">' +
      '<span class="btn btn-primary btn-sm w-100 mcard-btn" aria-hidden="true">Đặt vé</span>' +
      '</div>' +
      '</div>' +
      '</article>';
  }

  /* =============================================================================
     TRANG CHỦ — CAROUSEL 6S + LƯỚI PHIM ĐẦY ĐỦ
  ============================================================================= */
  async function home() {
    var alive = current();
    show(
      '<div class="skel" style="height:440px;border-radius:24px;margin-bottom:40px"></div>' +
      '<div class="grid">' + Array(6).join('<div><div class="skel" style="aspect-ratio:2/3;border-radius:16px"></div><div class="skel" style="height:18px;margin-top:12px;width:75%"></div></div>') + "</div>"
    );

    var rawMovies, sts;
    try {
      rawMovies = await call("movie", "GET", "/api/movies");
    } catch (e) {
      if (alive()) { show(errorBox(e)); bindRetry(home); }
      return;
    }
    sts = await soft("showtime", "/api/showtimes?upcoming=1", null);
    if (!alive()) return;

    var movies = enrichMovies(rawMovies);
    if (sts) sts = sts.filter(upcoming);

    if (!movies.length) {
      show(stateBox("🎞️", "Chưa có phim nào", "Rạp đang cập nhật lịch chiếu. Vui lòng quay lại sau ít phút."));
      return;
    }

    var count = {}, today = {}, todayStr = ymd(new Date());
    (sts || []).forEach(function (s) {
      count[s.movieId] = (count[s.movieId] || 0) + 1;
      if (when(s.time).date === todayStr) today[s.movieId] = (today[s.movieId] || 0) + 1;
    });

    // Chọn danh sách phim cho Carousel (4 - 6 phim nổi bật)
    var carouselMovies = movies.filter(function (m) { return m.featured; });
    if (carouselMovies.length < 4) {
      var sortedBySt = movies.slice().sort(function (a, b) { return (count[b.id] || 0) - (count[a.id] || 0); });
      sortedBySt.forEach(function (m) {
        if (carouselMovies.indexOf(m) < 0 && carouselMovies.length < 6) carouselMovies.push(m);
      });
    }
    if (carouselMovies.length > 6) carouselMovies = carouselMovies.slice(0, 6);

    // Lọc thể loại phong phú
    var genres = [];
    movies.forEach(function (m) {
      var gList = m.genres && m.genres.length ? m.genres : [m.genre];
      gList.forEach(function (g) {
        if (g && genres.indexOf(g) < 0) genres.push(g);
      });
    });

    var state = { q: "", g: "" };

    // Xây dựng Carousel HTML
    var slidesHtml = carouselMovies.map(function (m, idx) {
      var age = m.ageRating ? ageBadge(m.ageRating) : "";
      var trailerBtn = m.youtubeId
        ? '<button type="button" class="btn btn-outline-light btn-lg hero-trailer-btn" data-trailer-title="' + esc(m.title) + '" data-trailer-id="' + esc(m.youtubeId) + '">' +
        ICON_PLAY + ' Xem trailer</button>'
        : "";
      var todayTag = today[m.id] ? '<span class="chip"><i class="bi bi-ticket-perforated"></i> Hôm nay còn ' + today[m.id] + " suất</span>" : "";
      var desc = m.description || "Thưởng thức siêu phẩm điện ảnh với hình ảnh sắc nét và âm thanh vòm sống động tại SOA Cinema.";

      return '<div class="carousel-slide ' + (idx === 0 ? "active" : "") + '" data-slide-index="' + idx + '" style="' + palette(m) + '">' +
        backdrop(m, idx > 0) +
        '<div class="hero-slide-in">' +
        '<div class="slide-content">' +
        '<div class="slide-tags d-flex align-items-center gap-2 flex-wrap mb-2">' +
        '<span class="badge bg-warning text-dark px-2 py-1"><i class="bi bi-star-fill"></i> Phim nổi bật</span>' +
        age +
        '</div>' +
        '<' + (idx === 0 ? 'h1' : 'h2') + ' class="slide-title">' + esc(m.title) + "</" + (idx === 0 ? 'h1' : 'h2') + ">" +
        (m.titleVi && m.titleVi !== m.title ? '<p class="slide-subtitle text-secondary mb-2">' + esc(m.titleVi) + "</p>" : "") +
        '<div class="slide-meta mb-3">' +
        '<span class="chip">' + genreIcon(m.genre) + " " + esc(m.genre) + "</span>" +
        '<span class="chip"><i class="bi bi-clock"></i> ' + duration(m.duration) + "</span>" +
        todayTag +
        "</div>" +
        '<p class="slide-desc text-light-50 mb-4">' + esc(desc) + "</p>" +
        '<div class="slide-actions d-flex flex-wrap gap-3">' +
        '<a class="btn btn-primary btn-lg px-4" href="#/movie/' + m.id + '"><i class="bi bi-lightning-charge-fill me-1"></i> Đặt vé ngay</a>' +
        trailerBtn +
        '<a class="btn btn-ghost btn-lg" href="#/now-showing">Xem tất cả phim</a>' +
        "</div>" +
        "</div>" +
        '<div class="slide-poster-wrap d-none d-md-block">' +
        poster(m, "hero-poster shadow-lg", idx === 0) +
        "</div>" +
        "</div>" +
        "</div>";
    }).join("");

    var indicatorsHtml = carouselMovies.map(function (_, idx) {
      return '<button class="indicator-bar ' + (idx === 0 ? "active" : "") + '" data-to="' + idx + '" aria-label="Slide ' + (idx + 1) + '">' +
        '<span class="indicator-progress"></span>' +
        "</button>";
    }).join("");

    show(
      '<section class="hero-carousel-wrapper" id="heroCarousel" aria-label="Phim nổi bật">' +
      '<div class="carousel-track">' + slidesHtml + "</div>" +
      '<div class="carousel-indicators-bar">' + indicatorsHtml + "</div>" +
      '<button class="carousel-nav-btn prev" id="carouselPrev" aria-label="Phim trước"><i class="bi bi-chevron-left"></i></button>' +
      '<button class="carousel-nav-btn next" id="carouselNext" aria-label="Phim tiếp theo"><i class="bi bi-chevron-right"></i></button>' +
      "</section>" +

      '<section id="movies" class="mt-5">' +
      '<div class="section-head mb-4 d-flex justify-content-between align-items-end flex-wrap gap-3">' +
      '<div>' +
      '<h2 class="section-title mb-1">Phim đang chiếu</h2>' +
      '<div class="text-secondary small" id="m-count">Đang tải lịch chiếu...</div>' +
      "</div>" +
      '<div class="filters-search">' +
      '<div class="soa-search">' +
      '<i class="bi bi-search soa-search-icon"></i>' +
      '<input class="soa-search-input" id="q" placeholder="Tìm phim…" aria-label="Tìm phim">' +
      '<button type="button" class="soa-search-clear" id="q-clear" aria-label="Xóa">&times;</button>' +
      '</div>' +
      '</div>' +
      "</div>" +

      '<div class="genres-wrapper mb-4">' +
      '<div class="genres-scroll-container">' +
      '<button type="button" class="genre-arrow-btn prev" id="genrePrev" aria-label="Cuộn trái"><i class="bi bi-chevron-left"></i></button>' +
      '<div class="genres-scroll" id="genres">' +
      '<button type="button" class="genre on" data-g="">Tất cả</button>' +
      genres.map(function (g) {
        return '<button type="button" class="genre" data-g="' + esc(g) + '">' + esc(g) + "</button>";
      }).join("") +
      '</div>' +
      '<button type="button" class="genre-arrow-btn next" id="genreNext" aria-label="Cuộn phải"><i class="bi bi-chevron-right"></i></button>' +
      '</div>' +
      '</div>' +

      '<div id="grid"></div>' +
      "</section>"
    );

    // Xử lý logic Carousel (6 giây, tạm dừng khi hover/touch, phím mũi tên, swipe)
    initHeroCarousel(carouselMovies.length);

    // Gắn sự kiện mở trailer từ hero
    $$(".hero-trailer-btn").forEach(function (btn) {
      btn.onclick = function (ev) {
        ev.preventDefault();
        openTrailer(btn.getAttribute("data-trailer-title"), btn.getAttribute("data-trailer-id"));
      };
    });

    // Cuộn mượt xuống lưới phim
    $$("[data-scroll-movies]").forEach(function (btn) {
      btn.onclick = function (ev) {
        ev.preventDefault();
        var el = document.getElementById("movies");
        if (el) el.scrollIntoView({ behavior: "smooth" });
      };
    });

    // Render lưới phim
    function render() {
      var q = state.q.toLowerCase();
      var list = movies.filter(function (m) {
        var matchGenre = !state.g || (m.genres && m.genres.indexOf(state.g) >= 0) || m.genre === state.g;
        var matchTitle = !q || String(m.title).toLowerCase().indexOf(q) >= 0 || (m.titleVi && String(m.titleVi).toLowerCase().indexOf(q) >= 0);
        return matchGenre && matchTitle;
      });

      var countEl = $("#m-count");
      if (countEl) countEl.textContent = list.length + " bộ phim" + (sts ? "" : " · lịch chiếu đang được cập nhật");

      var gridEl = $("#grid");
      if (!gridEl) return;

      if (!list.length) {
        gridEl.innerHTML = stateBox("🔍", "Không tìm thấy phim phù hợp", "Thử tìm với từ khóa khác hoặc chọn thể loại khác.");
        return;
      }

      gridEl.innerHTML = '<div class="grid movies-grid">' + list.map(function (m) {
        var showtimeText = !sts ? "Đang cập nhật" : today[m.id] ? today[m.id] + " suất hôm nay" : count[m.id] ? count[m.id] + " suất sắp tới" : "Sắp chiếu";
        var showtimeClass = !sts ? "none" : today[m.id] ? "today" : count[m.id] ? "soon" : "none";
        return renderMovieCard(m, { showtimeText: showtimeText, showtimeClass: showtimeClass });
      }).join("") + '</div>';

      $$(".mcard-trailer-btn").forEach(function (btn) {
        btn.onclick = function (ev) {
          ev.preventDefault();
          ev.stopPropagation();
          openTrailer(btn.getAttribute("data-trailer-title"), btn.getAttribute("data-trailer-id"));
        };
      });
    }

    var qInp = $("#q");
    var qClr = $("#q-clear");
    var qDebounceTimer = null;
    function updateQClear() {
      if (qClr) qClr.classList.toggle("visible", !!qInp.value);
    }
    if (qInp) {
      qInp.oninput = function () {
        updateQClear();
        if (qDebounceTimer) clearTimeout(qDebounceTimer);
        qDebounceTimer = setTimeout(function () {
          state.q = qInp.value.trim();
          render();
        }, 220);
      };
      qInp.onkeydown = function (e) {
        if (e.key === "Escape") {
          qInp.value = "";
          updateQClear();
          state.q = "";
          render();
        }
      };
    }
    if (qClr) {
      qClr.onclick = function (e) {
        e.preventDefault();
        qInp.value = "";
        updateQClear();
        state.q = "";
        render();
        qInp.focus();
      };
    }
    $$("#genres .genre").forEach(function (b) {
      b.onclick = function () {
        state.g = b.dataset.g;
        $$("#genres .genre").forEach(function (x) { x.classList.toggle("on", x === b); });
        render();
      };
    });

    var gp = $("#genrePrev"), gn = $("#genreNext"), gs = $("#genres");
    if (gp && gs) gp.onclick = function () { gs.scrollBy({ left: -240, behavior: "smooth" }); };
    if (gn && gs) gn.onclick = function () { gs.scrollBy({ left: 240, behavior: "smooth" }); };

    render();
  }

  function initHeroCarousel(slideCount) {
    if (slideCount <= 1) return;
    var currentIdx = 0;
    var isPaused = false;
    var intervalMs = 6000;
    var carouselEl = document.getElementById("heroCarousel");
    if (!carouselEl) return;

    var slides = $$(".carousel-slide", carouselEl);
    var indicators = $$(".indicator-bar", carouselEl);

    function goToSlide(idx) {
      if (idx < 0) idx = slideCount - 1;
      if (idx >= slideCount) idx = 0;
      currentIdx = idx;

      slides.forEach(function (s, i) {
        var on = i === idx;
        s.classList.toggle("active", on);
        if (on) {
          var bgEl = s.querySelector(".hero-bg[data-bg]");
          if (bgEl) {
            var u = bgEl.getAttribute("data-bg");
            if (u) bgEl.style.backgroundImage = "linear-gradient(to right, rgba(10,12,19,0.92) 20%, rgba(10,12,19,0.6) 60%, rgba(10,12,19,0.85) 100%), url('" + u.replace(/'/g, "%27") + "')";
            bgEl.removeAttribute("data-bg");
          }
        }
      });
      indicators.forEach(function (bar, i) {
        bar.classList.toggle("active", i === idx);
        var p = bar.querySelector(".indicator-progress");
        if (p) {
          p.style.animation = "none";
          p.offsetHeight; // trigger reflow
          if (i === idx && !isPaused) {
            p.style.animation = "fillProgress " + intervalMs + "ms linear";
          }
        }
      });
    }

    function nextSlide() { goToSlide(currentIdx + 1); }
    function prevSlide() { goToSlide(currentIdx - 1); }

    var timer = setInterval(function () {
      if (!isPaused) nextSlide();
    }, intervalMs);

    timers.push(timer);

    var prevBtn = document.getElementById("carouselPrev");
    var nextBtn = document.getElementById("carouselNext");
    if (prevBtn) prevBtn.onclick = function () { prevSlide(); };
    if (nextBtn) nextBtn.onclick = function () { nextSlide(); };

    indicators.forEach(function (bar) {
      bar.onclick = function () {
        var to = parseInt(bar.getAttribute("data-to"), 10);
        if (!isNaN(to)) goToSlide(to);
      };
    });

    // Pause on hover
    carouselEl.addEventListener("mouseenter", function () { isPaused = true; });
    carouselEl.addEventListener("mouseleave", function () { isPaused = false; });

    // Keyboard navigation (ignore when typing in input/textarea/select)
    function handleKey(e) {
      if (location.hash && location.hash !== "#/" && location.hash !== "") return;
      var ae = document.activeElement;
      if (ae && (/^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName) || ae.isContentEditable)) return;
      if (e.key === "ArrowLeft") prevSlide();
      else if (e.key === "ArrowRight") nextSlide();
    }
    window.addEventListener("keydown", handleKey);
    onLeave(function () { window.removeEventListener("keydown", handleKey); });

    // Touch swipe navigation for mobile
    var touchStartX = 0, touchEndX = 0;
    carouselEl.addEventListener("touchstart", function (e) {
      isPaused = true;
      touchStartX = e.changedTouches[0].screenX;
    }, { passive: true });
    carouselEl.addEventListener("touchend", function (e) {
      isPaused = false;
      touchEndX = e.changedTouches[0].screenX;
      if (touchStartX - touchEndX > 50) nextSlide();
      else if (touchEndX - touchStartX > 50) prevSlide();
    }, { passive: true });

    goToSlide(0);
  }

  /* =============================================================================
     CHI TIẾT PHIM + LỊCH CHIẾU
  ============================================================================= */
  async function movie(id) {
    var alive = current();
    show(back("#/", "Danh sách phim") + '<div class="skel" style="height:360px;border-radius:24px"></div>');

    var rawM;
    try {
      rawM = await call("movie", "GET", "/api/movies/" + encodeURIComponent(id));
    } catch (e) {
      if (alive()) { show(back("#/", "Danh sách phim") + errorBox(e)); bindRetry(function () { movie(id); }); }
      return;
    }
    if (!alive()) return;

    var m = enrichMovie(rawM);
    var sts = [], free = null, stErr = null, cur = null;

    var trailerBtnHtml = m.youtubeId
      ? '<button type="button" class="btn btn-outline-danger btn-lg d-inline-flex align-items-center gap-2" id="detailTrailerBtn">' +
      ICON_PLAY + ' Xem trailer</button>'
      : "";

    var genresList = m.genres && m.genres.length ? m.genres.join(" · ") : m.genre;
    var descText = m.description || "Bộ phim hấp dẫn mang lại trải nghiệm cảm xúc đa tầng và góc nhìn điện ảnh đặc sắc tại SOA Cinema.";

    show(
      back("#/", "Danh sách phim") +
      '<section class="detail detail-hero" style="' + palette(m) + '">' +
      backdrop(m) +
      '<div class="detail-in detail-hero-in">' +
      poster(m, "detail-poster shadow-lg") +
      '<div class="detail-content">' +
      '<div class="d-flex align-items-center gap-2 mb-2">' +
      '<span class="badge bg-secondary-subtle text-secondary px-3 py-1 rounded-pill">' + genreIcon(m.genre) + " " + esc(genresList) + "</span>" +
      (m.ageRating ? ageBadge(m.ageRating) : "") +
      "</div>" +
      '<h1 class="detail-title">' + esc(m.title) + "</h1>" +
      (m.titleVi && m.titleVi !== m.title ? '<h2 class="fs-5 text-secondary mb-3">' + esc(m.titleVi) + "</h2>" : "") +
      '<p class="detail-desc text-light-50 mb-4">' + esc(descText) + "</p>" +
      '<div class="facts" id="facts"></div>' +
      '<div class="d-flex flex-wrap gap-3 mt-4">' +
      '<a class="btn btn-primary btn-lg px-4" href="#showtimes" id="to-st"><i class="bi bi-calendar2-week me-2"></i>Chọn suất chiếu</a>' +
      trailerBtnHtml +
      "</div>" +
      "</div>" +
      "</div>" +
      "</section>" +

      '<section id="showtimes" class="mt-5">' +
      '<div class="section-head mb-4 d-flex justify-content-between align-items-center">' +
      '<div>' +
      '<h2 class="section-title mb-1">Lịch chiếu phim</h2>' +
      '<div class="text-secondary small">Chọn ngày và khung giờ bạn muốn xem</div>' +
      "</div>" +
      live("st-live") +
      "</div>" +
      '<div id="st-body"><div class="skel" style="height:180px;border-radius:16px"></div></div>' +
      "</section>"
    );

    var trBtn = $("#detailTrailerBtn");
    if (trBtn && m.youtubeId) {
      trBtn.onclick = function () { openTrailer(m.title, m.youtubeId); };
    }

    $("#to-st").onclick = function (ev) {
      ev.preventDefault();
      var el = document.getElementById("showtimes");
      if (el) el.scrollIntoView({ behavior: "smooth" });
    };

    async function load() {
      try {
        sts = (await call("showtime", "GET", "/api/showtimes?upcoming=1&movieId=" + encodeURIComponent(id))).filter(upcoming);
        stErr = null;
      } catch (e) {
        stErr = e;
      }

      if (!stErr && sts.length) {
        var av = await soft("booking", "/api/booking/availability?showtimeIds=" + sts.map(function (s) { return s.id; }).join(","), null);
        free = av ? {} : null;
        (av || []).forEach(function (a) { free[a.showtimeId] = TOTAL_SEATS - a.taken; });
      }

      if (!alive()) return;
      liveTick("st-live", !stErr);
      render();
    }

    function render() {
      sts.sort(function (a, b) { return String(a.time).localeCompare(String(b.time)); });
      $("#facts").innerHTML =
        '<div class="fact-item"><span class="fact-label">Thời lượng</span><b class="fact-val">' + duration(m.duration) + "</b></div>" +
        '<div class="fact-item"><span class="fact-label">Suất sắp tới</span><b class="fact-val">' + (stErr ? "—" : sts.length) + "</b></div>" +
        (m.ageRating
          ? '<div class="fact-item"><span class="fact-label">Phân loại</span><b class="fact-val">' + esc(m.ageRating) + "</b></div>"
          : (m.genre ? '<div class="fact-item"><span class="fact-label">Thể loại</span><b class="fact-val">' + esc(m.genre) + "</b></div>" : ""));

      var body = $("#st-body");
      if (stErr && !sts.length) { body.innerHTML = errorBox(stErr); bindRetry(load); return; }
      if (!sts.length) {
        body.innerHTML = stateBox("🗓️", "Chưa có suất chiếu", "Phim này hiện chưa có suất chiếu sắp tới. Quý khách vui lòng chọn phim khác nhé.");
        return;
      }

      var dates = [];
      sts.forEach(function (s) {
        var d = when(s.time).date;
        if (dates.indexOf(d) < 0) dates.push(d);
      });
      if (dates.indexOf(cur) < 0) cur = dates[0];

      var daySts = sts.filter(function (s) { return when(s.time).date === cur; });
      var groups = {}, order = [];
      daySts.forEach(function (s) {
        if (!groups[s.cinema]) { groups[s.cinema] = []; order.push(s.cinema); }
        groups[s.cinema].push(s);
      });

      body.innerHTML =
        '<div class="soa-date-tabs mb-4" role="tablist" aria-label="Chọn ngày chiếu">' +
        dates.map(function (d) {
          var w = when(d + " 00:00");
          return '<button type="button" class="soa-date-tab' + (d === cur ? " active" : "") + '" data-d="' + d + '" role="tab" aria-selected="' + (d === cur) + '">' +
            '<small>' + dayLabel(d) + "</small><b>" + w.dm + "</b></button>";
        }).join("") +
        "</div>" +
        order.map(function (c) {
          return '<div class="cinema-card mb-4">' +
            '<h3 class="cinema-name"><i class="bi bi-geo-alt-fill text-danger me-2"></i>' + esc(c) + "</h3>" +
            '<div class="times-grid">' + groups[c].map(function (s) {
              var f = free ? free[s.id] : null, out = f === 0;
              var seat = f == null ? "" : out ? '<em class="seats out">Hết vé</em>' : '<em class="seats' + (f <= 10 ? " low" : "") + '">Còn ' + f + " ghế</em>";
              return '<button class="time-btn" data-st="' + s.id + '"' + (out ? " disabled" : "") + ">" +
                '<b class="show-hm">' + when(s.time).hm + "</b>" +
                '<span class="show-sub">Phòng ' + esc(s.room) + " · " + money(s.price) + "</span>" +
                seat +
                "</button>";
            }).join("") + "</div>" +
            "</div>";
        }).join("");

      $$("#st-body .soa-date-tab").forEach(function (b) {
        b.onclick = function () { cur = b.dataset.d; render(); };
      });
      $$("#st-body [data-st]").forEach(function (b) {
        b.onclick = function () { location.hash = "#/book/" + id + "/" + b.dataset.st; };
      });
    }

    await load();
    every(load, 30000);
  }

  /* =============================================================================
     CHỌN GHẾ (SƠ ĐỒ 6 HÀNG X 10 CỘT, LIVE UPDATE 5S, TỰ BỎ CHỌN NẾU BỊ ĐẶT)
  ============================================================================= */
  async function book(movieId, stId, notice) {
    var alive = current();
    var backLink = back("#/movie/" + esc(movieId), "Đổi suất chiếu");

    show(
      backLink + steps(1) +
      '<div class="book booking-layout">' +
      '<div class="skel" style="height:440px;border-radius:20px"></div>' +
      '<div class="skel" style="height:440px;border-radius:20px"></div>' +
      "</div>"
    );

    var st, taken, rawM, mine;
    try {
      st = await call("showtime", "GET", "/api/showtimes/" + encodeURIComponent(stId));
      taken = (await call("booking", "GET", "/api/booking/seats?showtimeId=" + encodeURIComponent(stId))).seats || [];
    } catch (e) {
      if (alive()) { show(backLink + errorBox(e)); bindRetry(function () { book(movieId, stId); }); }
      return;
    }

    var extra = await Promise.all([
      soft("movie", "/api/movies/" + encodeURIComponent(movieId), null),
      user ? soft("booking", "/api/booking?status=PENDING&username=" + encodeURIComponent(user.username), []) : Promise.resolve([])
    ]);

    if (!alive()) return;
    rawM = extra[0] || { id: movieId, title: "Phim", genre: "" };
    var m = enrichMovie(rawM);
    mine = extra[1].filter(function (b) { return String(b.showtimeId) === String(stId); })[0];

    if (!upcoming(st)) {
      show(backLink + stateBox("⏰", "Suất chiếu đã bắt đầu", "Suất chiếu " + when(st.time).full + " đã đóng cổng đặt vé.",
        '<a class="btn btn-primary mt-3" href="#/movie/' + esc(movieId) + '">Chọn suất khác</a>'));
      return;
    }

    var seatDraftKey = "soa.pendingSeats." + String(stId);
    var picked = [], w = when(st.time);
    try {
      var savedDraft = JSON.parse(sessionStorage.getItem(seatDraftKey) || "[]");
      if (Array.isArray(savedDraft)) {
        picked = savedDraft.filter(function (c) {
          return typeof c === "string" && taken.indexOf(c) < 0;
        }).slice(0, MAP.maxSeats);
      }
    } catch (e) {}

    // Sơ đồ phòng chiếu
    var hall = "";
    MAP.rows.split("").forEach(function (r) {
      hall += '<div class="srow seat-row"><span class="rl row-label">' + r + "</span>";
      for (var c = 1; c <= MAP.cols; c++) {
        hall += '<button class="seat seat-btn" data-seat="' + r + c + '" aria-pressed="false">' + c + "</button>";
        if (MAP.aisleAfter.indexOf(c) >= 0) hall += '<span class="aisle"></span>';
      }
      hall += '<span class="rl row-label">' + r + "</span></div>";
    });

    show(
      backLink + steps(1) +
      (mine ? '<div class="alert alert-warning d-flex align-items-center gap-3 mb-4"><i class="bi bi-hourglass-split fs-4"></i><div>' +
        'Bạn đang giữ ghế <b>' + esc((Array.isArray(mine.seats) ? mine.seats : []).join(", ")) + '</b> cho suất này (đơn ' + code(mine) + ') nhưng chưa thanh toán. ' +
        '<a class="btn btn-warning btn-sm ms-2" href="#/pay/' + mine.id + '">Tiếp tục thanh toán</a></div></div>' : "") +

      '<div class="book booking-layout">' +
      '<div class="panel seat-panel">' +
      '<div class="panel-head d-flex justify-content-between align-items-center">' +
      '<div><b class="fs-5">Sơ đồ ghế</b> · Phòng ' + esc(st.room) + "</div>" +
      live("seat-live") +
      "</div>" +

      '<div class="hall">' +
      '<div class="hall-in">' +
      '<div class="hall-screen"><div class="screen-line"></div><span>MÀN HÌNH</span></div>' +
      hall +
      "</div>" +
      "</div>" +

      '<div class="legend seat-legend d-flex justify-content-center gap-4 flex-wrap mt-4">' +
      '<span class="seat-legend-item"><span class="seat-btn" aria-hidden="true">1</span><span>Ghế trống</span></span>' +
      '<span class="seat-legend-item"><span class="seat-btn sel" aria-hidden="true">7</span><span>Đang chọn</span></span>' +
      '<span class="seat-legend-item"><span class="seat-btn taken" aria-hidden="true">3</span><span>Đã có người đặt</span></span>' +
      "</div>" +
      "</div>" +

      '<aside class="panel summary order-summary-panel">' +
      '<div class="sum-movie d-flex gap-3 align-items-center mb-3">' +
      poster(m, "sm") +
      '<div>' +
      '<h3 class="fs-5 mb-1 text-truncate">' + esc(m.title) + "</h3>" +
      '<div class="text-secondary small">' + esc(st.cinema) + "</div>" +
      "</div>" +
      "</div>" +

      '<div class="soa-info-row"><span class="soa-info-label">Suất chiếu</span><b class="soa-info-value">' + w.hm + " · " + dayLabel(w.date) + " " + w.dm + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Phòng chiếu</span><b class="soa-info-value">Phòng ' + esc(st.room) + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Giá vé</span><b class="soa-info-value">' + money(st.price) + " / ghế</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Số lượng</span><b class="soa-info-value" id="cnt">0 / ' + MAP.maxSeats + "</b></div>" +

      '<div class="seat-chips-container my-3">' +
      '<label class="text-secondary small d-block mb-1">Ghế đã chọn:</label>' +
      '<div class="seat-chips d-flex flex-wrap gap-2" id="chips"></div>' +
      "</div>" +

      '<div class="total-box d-flex justify-content-between align-items-baseline pt-3 border-top border-secondary mb-3">' +
      '<span class="text-secondary">Tổng cộng</span>' +
      '<b class="total-price text-warning fs-4" id="sum">' + money(0) + '</b>' +
      "</div>" +

      '<div id="err">' + (notice ? '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ ' + esc(notice) + "</div>" : "") + "</div>" +

      '<button class="btn btn-primary btn-lg w-100 py-3 font-weight-bold" id="hold" disabled>' +
      '<i class="bi bi-lock-fill me-1"></i> ' + (user ? 'Giữ ghế &amp; thanh toán' : 'Đăng nhập để giữ ghế &amp; thanh toán') +
      "</button>" +
      '<p class="text-secondary small text-center mt-2 mb-0">' + (user ? 'Ghế được giữ 10 phút để bạn hoàn tất thanh toán.' : 'Bạn có thể chọn ghế trước — hệ thống sẽ lưu ghế khi bạn đăng nhập.') + '</p>' +
      "</aside>" +
      "</div>"
    );

    function paint() {
      $$(".seat").forEach(function (b) {
        var c = b.dataset.seat;
        var t = taken.indexOf(c) >= 0;
        var sel = picked.indexOf(c) >= 0;
        b.classList.toggle("taken", t);
        b.classList.toggle("sel", sel);
        b.disabled = t;
        if (t) b.setAttribute("aria-disabled", "true");
        else b.removeAttribute("aria-disabled");
        b.setAttribute("aria-pressed", String(sel));
        b.setAttribute("aria-label", "Ghế " + c + (t ? ", đã có người đặt" : sel ? ", đang chọn" : ", còn trống"));
      });

      $("#cnt").textContent = picked.length + " / " + MAP.maxSeats;
      $("#chips").innerHTML = picked.length
        ? picked.map(function (c) { return '<span class="badge bg-warning text-dark px-2 py-1 fs-6">' + c + "</span>"; }).join("")
        : '<span class="text-secondary small">Vui lòng chọn ghế trên sơ đồ</span>';

      $("#sum").textContent = money(picked.length * st.price);
      $("#hold").disabled = !picked.length;
    }

    $$(".seat").forEach(function (b) {
      b.onclick = function () {
        var c = b.dataset.seat, i = picked.indexOf(c);
        if (i >= 0) {
          picked.splice(i, 1);
        } else if (picked.length >= MAP.maxSeats) {
          toast("Mỗi đơn đặt tối đa " + MAP.maxSeats + " ghế", "err");
          return;
        } else {
          picked.push(c);
        }
        picked.sort(function (a, z) {
          return a.charCodeAt(0) - z.charCodeAt(0) || parseInt(a.slice(1)) - parseInt(z.slice(1));
        });
        paint();
      };
    });

    // Cập nhật trực tiếp mỗi 5 giây
    async function refreshSeats() {
      var r = await soft("booking", "/api/booking/seats?showtimeId=" + encodeURIComponent(stId), null);
      if (!alive()) return;
      liveTick("seat-live", !!r, refreshSeats);
      if (!r) return;

      taken = r.seats || [];
      var lost = picked.filter(function (c) { return taken.indexOf(c) >= 0; });
      if (lost.length) {
        picked = picked.filter(function (c) { return lost.indexOf(c) < 0; });
        toast("Ghế " + lost.join(", ") + " vừa có khách khác đặt trước", "err");
      }

      if (!upcoming(st)) { leave(); book(movieId, stId); return; }
      paint();
    }

    $("#hold").onclick = async function () {
      if (!user) {
        try { sessionStorage.setItem(seatDraftKey, JSON.stringify(picked)); } catch (e) {}
        needLogin("#/book/" + encodeURIComponent(movieId) + "/" + encodeURIComponent(stId));
        return;
      }
      var btn = this;
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span> Đang giữ ghế...';
      $("#err").innerHTML = "";

      try {
        var idemKey = ("bk-" + stId + "-" + picked.slice().sort().join("_") + "-" + (user ? user.username : "g")).replace(/[^A-Za-z0-9._:-]/g, "").slice(0, 64);
        var r = await call("booking", "POST", "/api/booking", {
          username: user.username,
          movieId: Number(movieId),
          showtimeId: Number(stId),
          seats: picked,
          payNow: false
        }, undefined, { "Idempotency-Key": idemKey });
        try { sessionStorage.removeItem(seatDraftKey); } catch (e) {}
        var actualUnit = unitPriceOf(r);
        if (st && st.price && (actualUnit !== Number(st.price) || Number(r.totalPrice) !== picked.length * Number(st.price))) {
          sessionStorage.setItem("soa.priceNotice", "Giá vé suất chiếu đã được cập nhật thành " + money(actualUnit) + " / ghế theo hệ thống.");
        } else {
          sessionStorage.removeItem("soa.priceNotice");
        }
        location.hash = "#/pay/" + r.id;
      } catch (e) {
        if (e.code === "SEAT_TAKEN") {
          leave();
          book(movieId, stId, e.message + ". Sơ đồ ghế đã được cập nhật, vui lòng chọn lại.");
          return;
        }
        if (e.code === "SHOWTIME_CLOSED") {
          leave();
          book(movieId, stId);
          return;
        }
        $("#err").innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ ' + esc(e.message) + "</div>";
        btn.innerHTML = '<i class="bi bi-lock-fill me-1"></i> Giữ ghế &amp; thanh toán';
        btn.disabled = false;
      }
    };

    paint();
    liveTick("seat-live", true);
    every(refreshSeats, 5000);
  }

  /* ---------- Tải thông tin đơn hàng đầy đủ ---------- */
  async function loadOrder(id) {
    var b = await call("booking", "GET", "/api/booking/" + encodeURIComponent(id));
    if (b.username !== user.username) {
      var e = new Error(FRIENDLY.FORBIDDEN);
      e.code = "FORBIDDEN";
      throw e;
    }
    var r = await Promise.all([
      soft("movie", "/api/movies/" + b.movieId, null),
      soft("showtime", "/api/showtimes/" + b.showtimeId, null)
    ]);
    return {
      b: b,
      m: enrichMovie(r[0] || { id: b.movieId, title: "Phim", genre: "" }),
      st: r[1]
    };
  }

  function orderSummary(o, extra) {
    var b = o.b, st = o.st, w = st ? when(st.time) : null;
    return '<div class="sum-movie d-flex gap-3 align-items-center mb-3">' +
      poster(o.m, "sm") +
      '<div>' +
      '<h3 class="fs-5 mb-1">' + esc(o.m.title) + "</h3>" +
      '<div class="text-secondary small">' + esc(st ? st.cinema : "") + "</div>" +
      "</div>" +
      "</div>" +
      (w ? '<div class="soa-info-row"><span class="soa-info-label">Suất chiếu</span><b class="soa-info-value">' + w.hm + " · " + dayLabel(w.date) + " " + w.dm + '</b></div><div class="soa-info-row"><span class="soa-info-label">Phòng chiếu</span><b class="soa-info-value">Phòng ' + esc(st.room) + "</b></div>" : "") +
      '<div class="soa-info-row"><span class="soa-info-label">Ghế đặt</span><b class="soa-info-value">' + esc((Array.isArray(b.seats) ? b.seats : []).join(", ")) + '</b></div>' +
      '<div class="soa-info-row"><span class="soa-info-label">Đơn giá</span><b class="soa-info-value">' + money(unitPriceOf(b)) + ' / ghế</b></div>' +
      '<div class="soa-info-row"><span class="soa-info-label">Mã đặt vé</span><b class="soa-info-value text-warning font-monospace">' + code(b) + "</b></div>" +
      '<div class="total-box pt-3 border-top border-secondary border-opacity-50 mt-2 mb-3">' +
      '<span class="text-secondary">Tổng thanh toán</span>' +
      '<b class="total-price text-warning fs-4">' + money(b.totalPrice) + "</b>" +
      "</div>" +
      (extra || "");
  }

  /* =============================================================================
     THANH TOÁN QR TRỰC TIẾP & XÁC NHẬN OTP TRÊN ĐIỆN THOẠI
  ============================================================================= */
  function otpHtml() {
    var inputs = "";
    for (var i = 0; i < 6; i++) {
      inputs += '<input type="text" class="otp-digit" data-otp-idx="' + i + '" inputmode="numeric" maxlength="1" pattern="[0-9]"' +
        (i === 0 ? ' autocomplete="one-time-code"' : ' autocomplete="off"') + ' aria-label="Chữ số OTP thứ ' + (i + 1) + '">';
    }
    return '<div class="otp-box p-3 rounded border border-secondary">' +
      '<div class="d-flex justify-content-between align-items-center gap-2 mb-2">' +
      '<span class="small text-secondary"><i class="bi bi-shield-lock-fill text-warning me-1"></i> Xác thực OTP qua email</span>' +
      '<button type="button" class="btn btn-outline-warning btn-sm text-nowrap" id="sendOtp">Gửi mã OTP</button>' +
      "</div>" +
      '<div class="otp-digits" id="otpDigits">' + inputs + "</div>" +
      '<div class="small mt-2 text-secondary" id="otp-msg">Bấm <b>Gửi mã OTP</b>, sau đó nhập 6 chữ số được gửi tới email của bạn.</div>' +
      "</div>";
  }

  function otpValue() {
    var digits = $$("#otpDigits .otp-digit");
    if (!digits.length) return "";
    var v = digits.map(function (el) { return (el.value || "").replace(/\D/g, ""); }).join("");
    return /^[0-9]{6}$/.test(v) ? v : "";
  }

  function bindOtp(bookingId, username, tokenOverride, onChange, onSent, opts) {
    opts = opts || {};
    var btn = $("#sendOtp"), msg = $("#otp-msg"), digits = $$("#otpDigits .otp-digit"), left = 0, sent = false;
    if (!btn) return;
    function notifyChange() {
      if (typeof onChange === "function") onChange(otpValue());
    }
    function fillFrom(startIdx, raw) {
      var clean = String(raw || "").replace(/\D/g, "");
      if (!clean) return;
      for (var j = 0; j < clean.length && (startIdx + j) < digits.length; j++) {
        digits[startIdx + j].value = clean.charAt(j);
      }
      var nextIdx = Math.min(digits.length - 1, startIdx + clean.length);
      digits[nextIdx].focus();
      notifyChange();
    }
    digits.forEach(function (inp, idx) {
      inp.addEventListener("input", function () {
        var val = inp.value.replace(/\D/g, "");
        if (val.length > 1) {
          fillFrom(idx, val);
          return;
        }
        inp.value = val;
        if (val && idx < digits.length - 1) digits[idx + 1].focus();
        notifyChange();
      });
      inp.addEventListener("keydown", function (ev) {
        if (ev.key === "Backspace" && !inp.value && idx > 0) {
          digits[idx - 1].value = "";
          digits[idx - 1].focus();
          notifyChange();
        }
      });
      inp.addEventListener("paste", function (ev) {
        var txt = (ev.clipboardData || window.clipboardData).getData("text");
        if (txt) {
          ev.preventDefault();
          fillFrom(idx, txt);
        }
      });
    });

    function paint() {
      btn.disabled = left > 0;
      btn.textContent = left > 0 ? "Gửi lại (" + left + "s)" : sent ? "Gửi lại mã" : "Gửi mã OTP";
    }
    btn.onclick = async function () {
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Đang gửi...';
      try {
        var r = await call("booking", "POST", "/api/booking/" + encodeURIComponent(bookingId) + "/otp", { username: username }, tokenOverride);
        sent = true;
        left = Number(r.resendAfterSeconds || 30);
        msg.className = "small mt-2 text-success";
        msg.innerHTML = "Mã đã được gửi tới <b>" + esc(r.maskedEmail) + "</b> (hiệu lực " + Math.max(1, Math.round((r.expiresInSeconds || 300) / 60)) + " phút).";
        var errEl = $("#confirmErr");
        if (errEl) errEl.innerHTML = "";
        if (typeof onSent === "function") onSent();
        if (digits[0]) digits[0].focus();
      } catch (e) {
        if (e.code === "OTP_TOO_SOON") {
          var mSec = String(e.message || "").match(/(\d+)\s*giây/i);
          left = mSec ? Number(mSec[1]) : 30;
        }
        msg.className = "small mt-2 text-danger";
        if (e.code === "EMAIL_REQUIRED") {
          msg.innerHTML = '⚠ ' + esc(e.message) + " Vui lòng liên hệ hỗ trợ (hotro@soacinema.vn) hoặc cập nhật email trong tài khoản.";
        } else if (e.code === "OTP_TOO_SOON") {
          msg.textContent = "⚠ " + e.message;
        } else {
          msg.innerHTML = '<span>⚠ ' + esc(e.message) + '</span> <button type="button" class="btn btn-sm btn-outline-warning ms-1 py-0 px-2" id="otpRetryBtn">Thử lại</button>';
          var rb = $("#otpRetryBtn");
          if (rb) rb.onclick = function () { btn.click(); };
        }
      }
      paint();
    };
    every(function () { if (left > 0) { left--; paint(); } }, 1000);
    paint();
    notifyChange();
    if (opts.autoSend) {
      setTimeout(function () { if (btn && !btn.disabled) btn.click(); }, 120);
    }
  }

  function isPublicQrUrlValid(url) {
    if (!url || typeof url !== "string") return false;
    return !/^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?(\/|$)/i.test(url.trim());
  }

  async function pay(id) {
    if (needLogin()) return;
    var alive = current();
    show(
      steps(2) +
      '<div class="book pay booking-layout">' +
      '<div class="skel" style="height:480px;border-radius:20px"></div>' +
      '<div class="skel" style="height:440px;border-radius:20px"></div>' +
      "</div>"
    );

    var o;
    try {
      o = await loadOrder(id);
    } catch (e) {
      if (alive()) {
        show(back("#/my", "Vé của tôi") + errorBox(e, e.code !== "FORBIDDEN" && e.code !== "NOT_FOUND"));
        bindRetry(function () { pay(id); });
      }
      return;
    }
    if (!alive()) return;

    if (o.b.status === "PAID") { location.hash = "#/ticket/" + id; return; }
    if (o.b.status === "CANCELLED") { expired(o); return; }

    try {
    var b = o.b, deadline = toDate(b.expiresAt);
    var priceNotice = sessionStorage.getItem("soa.priceNotice");
    if (priceNotice) sessionStorage.removeItem("soa.priceNotice");
    var ptQuery = b.payToken ? ("?pt=" + encodeURIComponent(b.payToken)) : "";
    var basePublic = (window.PUBLIC_BASE_URL || window.SANDBOX_BASE_URL || "").replace(/\/+$/, "");
    var confirmPath = "#/confirm-pay/" + id + ptQuery;
    var confirmFullUrl = basePublic + "/" + confirmPath;
    var qrValid = isPublicQrUrlValid(basePublic);
    if (qrValid && !window.QR) {
      try { await loadScript("js/qr.js"); } catch (e) {}
      if (!alive()) return;
    }
    var settled = false;

    var selectedMethod = "BANK_TRANSFER";
    var requireOtpInline = window.OTP_REQUIRED !== false;
    var inlineConfirmHtml =
      '<div class="mt-3 pt-3 border-top border-secondary-subtle">' +
        '<div class="fw-semibold mb-2"><i class="bi bi-envelope-check text-warning me-2"></i>Xác nhận thanh toán ngay tại đây</div>' +
        (requireOtpInline ? '<div id="payOtpWrap">' + otpHtml() + '</div>' : '') +
        '<div id="payInlineErr" class="mt-2"></div>' +
        '<button type="button" class="btn btn-primary btn-lg w-100 fw-bold mt-3" id="btnPayInline"' + (requireOtpInline ? ' disabled' : '') + '>' +
          '<i class="bi bi-check2-circle me-2"></i>Xác nhận đã thanh toán &amp; Nhận vé' +
        '</button>' +
      '</div>';

    var qrBlockHtml = (qrValid && window.QR)
      ? '<div class="d-flex flex-column flex-md-row gap-4 align-items-center mb-3">' +
        '<div class="text-center">' +
        '<div class="pay-qr-frame mx-auto">' + QR.svg(confirmFullUrl, { label: "Quét mã để thanh toán" }) + "</div>" +
        '<div class="small text-secondary mt-2">Quét mã bằng điện thoại</div>' +
        "</div>" +
        '<div class="flex-grow-1">' +
        '<ol class="howto small text-secondary ps-3 mb-3">' +
        '<li class="mb-2"><b>Quét QR bằng điện thoại</b> hoặc xác nhận OTP ngay bên dưới trên thiết bị này.</li>' +
        '<li class="mb-2"><b>Nhập mã xác nhận 6 số</b> được gửi về email tài khoản.</li>' +
        '<li class="mb-0">Hệ thống tự động xuất vé điện tử ngay sau khi xác nhận.</li>' +
        "</ol>" +
        '<div class="pay-waiting-pill" id="payWaitStatus" aria-live="polite">' +
        '<span class="spinner-border spinner-border-sm text-warning flex-shrink-0" role="status" aria-hidden="true"></span>' +
        '<span id="payWaitText">Đang chờ xác nhận thanh toán…</span>' +
        "</div>" +
        "</div>" +
        "</div>" + inlineConfirmHtml
      : '<div class="alert alert-info py-2 px-3 small mb-2"><i class="bi bi-info-circle me-2"></i>Nhập mã xác nhận (OTP) gửi tới email tài khoản để hoàn tất thanh toán ngay trên màn hình này.</div>' +
        inlineConfirmHtml;

    var vnpayBlockHtml =
      '<div class="p-3 rounded border border-secondary-subtle mb-3">' +
        '<div class="fw-semibold mb-1"><i class="bi bi-credit-card-2-front text-warning me-2"></i>Cổng thanh toán VNPAY Sandbox</div>' +
        '<p class="small text-secondary mb-3">Bạn sẽ được chuyển sang trang VNPAY Sandbox để thanh toán thử bằng thẻ demo (NCB <code>9704198526191432198</code>), sau đó tự động quay lại nhận vé.</p>' +
        '<div id="vnpayErr" class="mb-2"></div>' +
        '<button type="button" class="btn btn-primary btn-lg w-100 fw-bold" id="btnVnpayGo"><i class="bi bi-box-arrow-up-right me-2"></i>Tiếp tục tới VNPAY Sandbox</button>' +
      "</div>";

    var methodTabsHtml =
      '<div class="mb-4">' +
        '<div class="small fw-semibold text-uppercase text-secondary mb-2">Chọn phương thức thanh toán</div>' +
        '<div class="row g-2" role="radiogroup" aria-label="Chọn phương thức thanh toán">' +
          '<div class="col-12 col-sm-6">' +
            '<button type="button" class="btn w-100 h-100 text-start p-3 method-pick active" data-method="BANK_TRANSFER" aria-checked="true" role="radio">' +
              '<div class="method-pick-head">' +
                '<span class="fw-bold"><i class="bi bi-qr-code-scan text-warning me-2"></i>QR chuyển khoản (OTP)</span>' +
                '<span class="method-radio" aria-hidden="true"></span>' +
              '</div>' +
              '<div class="small text-secondary mt-1">Quét mã QR hoặc nhập OTP email ngay tại đây</div>' +
            "</button>" +
          "</div>" +
          '<div class="col-12 col-sm-6">' +
            '<button type="button" class="btn w-100 h-100 text-start p-3 method-pick" data-method="VNPAY" aria-checked="false" role="radio">' +
              '<div class="method-pick-head">' +
                '<span class="fw-bold"><i class="bi bi-credit-card text-warning me-2"></i>VNPAY Sandbox</span>' +
                '<span class="method-radio" aria-hidden="true"></span>' +
              '</div>' +
              '<div class="small text-secondary mt-1">Thanh toán qua cổng VNPAY thử nghiệm</div>' +
            "</button>" +
          "</div>" +
        "</div>" +
      "</div>";

    show(
      back("#/my", "Vé của tôi") + steps(2) +
      '<div class="book pay booking-layout">' +
      '<div class="panel">' +
      '<div class="panel-head d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">' +
      '<div>' +
        '<h1 class="fs-5 mb-1 fw-bold"><i class="bi bi-shield-check text-warning me-2"></i>Thanh toán đơn ' + esc(code(b)) + '</h1>' +
        '<div class="small text-secondary">Số tiền cần thanh toán: <b class="text-warning">' + esc(money(b.totalPrice)) + '</b></div>' +
      '</div>' +
      '<span class="badge status-PENDING px-3 py-1 rounded-pill">Chờ thanh toán</span>' +
      "</div>" +
      methodTabsHtml +
      '<div id="payMethodQr">' + qrBlockHtml + "</div>" +
      '<div id="payMethodVnpay" class="d-none">' + vnpayBlockHtml + "</div>" +
      "</div>" +

      '<aside class="panel summary order-summary-panel">' +
      '<div class="hold-countdown-card p-3 rounded mb-4" id="hold">' +
      '<div class="d-flex justify-content-between align-items-center mb-2">' +
      '<span class="text-secondary small"><i class="bi bi-clock-history me-1"></i> Thời gian giữ ghế</span>' +
      '<b class="fs-4 font-monospace" id="left">--:--</b>' +
      "</div>" +
      '<div class="progress" style="height: 8px;">' +
      '<div class="progress-bar bg-warning progress-bar-striped progress-bar-animated" id="bar" role="progressbar" style="width: 100%"></div>' +
      "</div>" +
      "</div>" +

      orderSummary(o, priceNotice ? '<div class="alert alert-info py-2 px-3 small mb-3"><i class="bi bi-info-circle me-1"></i>' + esc(priceNotice) + '</div>' : "") +

      '<button class="btn btn-outline-danger w-100 mt-2 py-2" id="cancel">' +
      '<i class="bi bi-x-circle me-1"></i> Hủy đơn &amp; nhả ghế' +
      "</button>" +
      "</aside>" +
      "</div>"
    );

    $$(".method-pick").forEach(function (btn) {
      btn.onclick = function () {
        selectedMethod = btn.dataset.method;
        $$(".method-pick").forEach(function (b2) {
          var on = b2 === btn;
          b2.classList.toggle("active", on);
          b2.classList.toggle("border-warning", on);
          b2.setAttribute("aria-checked", on ? "true" : "false");
        });
        $("#payMethodQr").classList.toggle("d-none", selectedMethod !== "BANK_TRANSFER");
        $("#payMethodVnpay").classList.toggle("d-none", selectedMethod !== "VNPAY");
      };
    });
    var firstPick = $(".method-pick.active");
    if (firstPick) firstPick.classList.add("border-warning");

    // F2: Gộp xác nhận OTP trực tiếp trên #/pay (không cần chuyển trang thứ 2 trên cùng thiết bị)
    var inlinePayBtn = $("#btnPayInline");
    if (requireOtpInline) {
      bindOtp(id, b.username, undefined, function (val) {
        if (inlinePayBtn) inlinePayBtn.disabled = !val;
      }, null, { autoSend: false });
    }
    if (inlinePayBtn) {
      var inlineBusy = false;
      inlinePayBtn.onclick = async function () {
        if (inlineBusy || settled) return;
        var otpCode = otpValue();
        var errBox = $("#payInlineErr");
        if (requireOtpInline && !otpCode) {
          if (errBox) errBox.innerHTML = '<div class="alert alert-warning py-2 small mb-0">Vui lòng nhập đủ 6 chữ số mã xác nhận từ email.</div>';
          return;
        }
        inlineBusy = true;
        inlinePayBtn.disabled = true;
        var origHtml = inlinePayBtn.innerHTML;
        inlinePayBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang xác nhận thanh toán...';
        if (errBox) errBox.innerHTML = "";
        try {
          var payload = { username: b.username, paymentMethod: "BANK_TRANSFER" };
          if (otpCode) payload.otp = otpCode;
          var res = await call("booking", "POST", "/api/booking/" + encodeURIComponent(id) + "/pay", payload);
          if (res.status === "PAID") {
            settled = true;
            clearPollTimer();
            sessionStorage.setItem("soa.paid." + id, JSON.stringify({
              method: "BANK_TRANSFER",
              transactionId: res.payment && res.payment.transactionId,
              notification: res.notification
            }));
            toast("Thanh toán thành công");
            location.hash = "#/ticket/" + id + "/new";
            return;
          }
          if (errBox) errBox.innerHTML = '<div class="alert alert-warning py-2 small mb-0">Giao dịch chưa hoàn tất. Vui lòng thử lại.</div>';
        } catch (ex) {
          if (ex.code === "ALREADY_PAID") {
            settled = true;
            clearPollTimer();
            location.hash = "#/ticket/" + id;
            return;
          }
          if (ex.code === "BOOKING_CANCELLED") {
            settled = true;
            clearPollTimer();
            leave();
            expired(o);
            return;
          }
          if (errBox) errBox.innerHTML = '<div class="alert alert-danger py-2 small mb-0">⚠ ' + esc(ex.message) + "</div>";
        }
        inlineBusy = false;
        inlinePayBtn.innerHTML = origHtml;
        inlinePayBtn.disabled = requireOtpInline ? !otpValue() : false;
      };
    }

    var vnpayBtn = $("#btnVnpayGo");
    if (vnpayBtn) {
      vnpayBtn.onclick = async function () {
        var errBox = $("#vnpayErr");
        if (errBox) errBox.innerHTML = "";
        vnpayBtn.disabled = true;
        var orig = vnpayBtn.innerHTML;
        vnpayBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang chuyển tới VNPAY...';
        try {
          var res = await call("booking", "POST", "/api/booking/" + encodeURIComponent(id) + "/vnpay", { username: b.username });
          if (res && res.paymentUrl) {
            location.href = res.paymentUrl;
            return;
          }
          throw new Error("Không nhận được liên kết VNPAY.");
        } catch (ex) {
          if (errBox) errBox.innerHTML = '<div class="alert alert-danger py-2 small mb-0">' + esc(ex.message) + "</div>";
          vnpayBtn.disabled = false;
          vnpayBtn.innerHTML = orig;
        }
      };
    }

    $$(".summary [data-copy]").forEach(function (el) {
      el.onclick = function () { copy(el.dataset.copy, el.dataset.label); };
    });

    function tick() {
      var left = deadline ? deadline - new Date() : 0, total = 10 * 60 * 1000;
      var urgent = left < 60000;
      var leftEl = $("#left"), bar = $("#bar"), holdBox = $("#hold");
      if (leftEl) leftEl.textContent = mmss(left);
      if (bar) {
        bar.style.width = Math.max(0, Math.min(100, left / total * 100)) + "%";
        bar.classList.toggle("bg-danger", urgent);
        bar.classList.toggle("bg-warning", !urgent);
      }
      if (holdBox) holdBox.classList.toggle("border-danger", urgent);
      if (deadline && left <= 0 && !settled) {
        pollOnce(true);
      }
    }

    var pollTimer = null;
    var pollDelay = 3000;
    var polling = false;

    function clearPollTimer() {
      if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    }

    function schedulePoll() {
      clearPollTimer();
      if (!alive() || settled || document.visibilityState !== "visible") return;
      pollTimer = setTimeout(function () { pollOnce(false); }, pollDelay);
    }

    async function pollOnce(force) {
      if (!alive() || settled || polling) return;
      if (!force && document.visibilityState !== "visible") return;
      polling = true;
      var waitTxt = $("#payWaitText");
      try {
        var nb = await call("booking", "GET", "/api/booking/" + encodeURIComponent(id));
        if (!alive() || settled) return;
        pollDelay = 3000;
        if (waitTxt) waitTxt.textContent = "Đang chờ bạn xác nhận thanh toán trên điện thoại…";
        if (nb.status === "PAID") {
          settled = true;
          clearPollTimer();
          toast("Thanh toán thành công");
          location.hash = "#/ticket/" + id;
          return;
        }
        if (nb.status === "CANCELLED") {
          settled = true;
          clearPollTimer();
          o.b = nb;
          leave();
          expired(o);
          return;
        }
      } catch (e) {
        if (!alive() || settled) return;
        pollDelay = Math.min(10000, Math.round(pollDelay * 1.6));
        if (waitTxt) waitTxt.textContent = "Đang kiểm tra lại kết nối…";
      } finally {
        polling = false;
        if (alive() && !settled) schedulePoll();
      }
    }

    function onVisibility() {
      if (document.visibilityState === "visible") pollOnce(false);
      else clearPollTimer();
    }
    document.addEventListener("visibilitychange", onVisibility);
    onLeave(function () {
      clearPollTimer();
      document.removeEventListener("visibilitychange", onVisibility);
    });

    $("#cancel").onclick = function () {
      confirmDialog(
        "Hủy đơn đặt vé",
        "Bạn có chắc muốn hủy đơn đặt vé này? Ghế đã chọn sẽ được nhả để khách hàng khác có thể đặt.",
        async function () {
          var btn = $("#cancel");
          if (btn) btn.disabled = true;
          try {
            await call("booking", "POST", "/api/booking/" + id + "/cancel", { username: user.username });
            toast("Đã hủy đơn " + code(b) + ", ghế đã được nhả");
            location.hash = "#/my";
          } catch (e) {
            toast(e.message, "err");
            if (btn) btn.disabled = false;
          }
        }
      );
    };

    tick();
    every(tick, 1000);
    schedulePoll();
    } catch (renderErr) {
      if (alive()) {
        show(back("#/my", "Vé của tôi") + errorBox(renderErr, true));
        bindRetry(function () { pay(id); });
      }
    }
  }

  function expired(o) {
    show(
      back("#/my", "Vé của tôi") +
      stateBox(
        "⌛",
        "Đơn đã hết hạn, ghế đã được nhả",
        "Đơn " + code(o.b) + " chưa được thanh toán trong thời gian 10 phút giữ chỗ nên đã tự động hủy và ghế đã được nhả.",
        '<div class="d-flex justify-content-center gap-3 mt-4">' +
        '<a class="btn btn-primary" href="#/book/' + o.b.movieId + "/" + o.b.showtimeId + '">Chọn lại suất</a>' +
        '<a class="btn btn-outline-light" href="#/my">Vé của tôi</a>' +
        "</div>"
      )
    );
  }

  /* =============================================================================
     XÁC NHẬN THANH TOÁN TRÊN ĐIỆN THOẠI (#/confirm-pay/:id)
  ============================================================================= */
  async function confirmPay(id) {
    var alive = current();
    if (!/^\d+$/.test(String(id || "").trim())) {
      show(stateBox("⚠️", "Không tìm thấy đơn đặt vé", "Mã đơn đặt vé không hợp lệ.", '<a href="#/" class="btn btn-primary mt-3">Về trang chủ</a>'));
      return;
    }

    var ptKey = "soa.pt." + String(id);
    var ptMatch = location.hash.match(/[?&]pt=([^&]+)/);
    var payToken = ptMatch ? decodeURIComponent(ptMatch[1]) : "";
    if (payToken) {
      try { sessionStorage.setItem(ptKey, payToken); } catch (e) {}
      if (history.replaceState) {
        history.replaceState(null, "", "#/confirm-pay/" + encodeURIComponent(id));
      }
    } else {
      try { payToken = sessionStorage.getItem(ptKey) || ""; } catch (e) {}
    }
    function clearPayToken() {
      try { sessionStorage.removeItem(ptKey); } catch (e) {}
    }
    show(
      '<div class="container py-5" style="max-width: 520px;">' +
      '<div class="skel" style="height:440px;border-radius:20px"></div>' +
      "</div>"
    );

    var b;
    try {
      b = await call("booking", "GET", "/api/booking/" + encodeURIComponent(id), undefined, payToken);
    } catch (e) {
      if (!alive()) return;
      if (e.code === "UNAUTHORIZED") {
        show(
          '<div class="container py-4" style="max-width: 440px;">' +
          '<div class="panel p-4">' +
          '<h1 class="h5 fw-bold mb-2">Đăng nhập để xác nhận thanh toán</h1>' +
          '<p class="text-secondary small mb-3">Phiên xác thực yêu cầu đăng nhập tài khoản đặt vé.</p>' +
          '<div id="cpLoginErr"></div>' +
          '<form id="cpLoginForm" novalidate>' +
          '<div class="mb-3"><label class="form-label small text-secondary" for="cpUser">Tên đăng nhập</label><input class="form-control bg-secondary-subtle border-secondary" id="cpUser" autocomplete="username" required></div>' +
          '<div class="mb-3"><label class="form-label small text-secondary" for="cpPass">Mật khẩu</label><input class="form-control bg-secondary-subtle border-secondary" id="cpPass" type="password" autocomplete="current-password" required></div>' +
          '<button type="submit" class="btn btn-primary w-100" id="cpLoginBtn">Đăng nhập &amp; Tiếp tục</button>' +
          "</form></div></div>"
        );
        $("#cpLoginForm").onsubmit = async function (ev) {
          ev.preventDefault();
          var u = $("#cpUser").value.trim(), pw = $("#cpPass").value, errBox = $("#cpLoginErr");
          var lbtn = $("#cpLoginBtn"), origLabel = lbtn ? lbtn.innerHTML : "";
          if (!u || !pw) { errBox.innerHTML = '<div class="alert alert-danger py-2 small">Vui lòng nhập đủ tên đăng nhập và mật khẩu.</div>'; return; }
          if (lbtn) {
            lbtn.disabled = true;
            lbtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span> Đang đăng nhập...';
          }
          errBox.innerHTML = "";
          try {
            var res = await call("user", "POST", "/api/login", { username: u, password: pw });
            if (res.role === "ADMIN") {
              throw new Error("Tài khoản quản trị viên không thể đăng nhập tại trang khách hàng.");
            }
            user = { id: res.id, username: res.username, role: res.role, token: res.token };
            sessionStorage.setItem("soa.user", JSON.stringify(user));
            nav();
            confirmPay(id);
          } catch (le) {
            errBox.innerHTML = '<div class="alert alert-danger py-2 small">⚠ ' + esc(le.message) + "</div>";
            if (lbtn) {
              lbtn.disabled = false;
              lbtn.innerHTML = origLabel;
            }
          }
        };
        return;
      }
      if (e.code === "FORBIDDEN") {
        show(stateBox("🔒", "Không có quyền truy cập", "Bạn không có quyền thanh toán đơn này.", '<a href="#/" class="btn btn-primary mt-3">Về trang chủ</a>'));
        return;
      }
      show(stateBox("⚠️", "Không tìm thấy đơn đặt vé", "Đơn đặt vé này không tồn tại, đã hết hạn hoặc liên kết thanh toán không còn hiệu lực.", '<a href="#/" class="btn btn-primary mt-3">Về trang chủ</a>'));
      return;
    }
    if (!alive()) return;

    if (b.status === "PAID") {
      clearPayToken();
      if (user) { location.hash = "#/ticket/" + id; return; }
      show(stateBox("✅", "Đơn đã được thanh toán", "Đơn đặt vé " + code(b) + " đã thanh toán thành công.", '<a href="#/ticket/' + esc(id) + '" class="btn btn-primary mt-3">Xem vé</a>'));
      return;
    }
    if (b.status === "CANCELLED" || (b.expiresAt && toDate(b.expiresAt) <= new Date())) {
      show(stateBox("⌛", "Đơn đã hết hạn hoặc đã bị hủy", "Đơn đặt vé " + code(b) + " đã hết thời gian giữ ghế và ghế đã được nhả.", '<a href="#/" class="btn btn-primary mt-3">Chọn suất khác</a>'));
      return;
    }

    var r = await Promise.all([
      soft("movie", "/api/movies/" + b.movieId, null),
      soft("showtime", "/api/showtimes/" + b.showtimeId, null)
    ]);
    if (!alive()) return;
    var m = enrichMovie(r[0] || { id: b.movieId, title: "Phim #" + b.movieId });
    var st = r[1] || {};
    var w = when(st.time);
    var deadline = toDate(b.expiresAt);
    var requireOtp = window.OTP_REQUIRED !== false;

    function renderStepper(stepIdx) {
      var el = $("#cpStepper");
      if (!el || !requireOtp) return;
      var labels = ["Gửi mã", "Nhập mã", "Xác nhận"];
      el.innerHTML = labels.map(function (lb, i) {
        var cls = i < stepIdx ? "done" : i === stepIdx ? "active" : "";
        return '<span class="confirm-step ' + cls + '">' + (i + 1) + ". " + lb + "</span>";
      }).join("");
    }

    show(
      '<div class="container py-4" style="max-width: 520px;">' +
      '<div class="panel p-4 shadow-lg" style="border-radius: 20px;">' +
      '<div class="d-flex align-items-center justify-content-between gap-2 mb-3">' +
      '<div class="d-flex align-items-center gap-2">' +
      '<span class="brand-mark">▶</span>' +
      '<span class="fs-5 fw-bold">SOA<b>Cinema</b></span>' +
      "</div>" +
      '<span class="badge bg-warning-subtle text-warning font-monospace" id="cpLeft">--:--</span>' +
      "</div>" +
      (requireOtp ? '<div class="confirm-stepper mb-3" id="cpStepper"></div>' : "") +
      '<div class="d-flex gap-3 align-items-center text-start p-3 rounded bg-body-tertiary border border-secondary mb-3">' +
      poster(m, "sm") +
      '<div class="min-w-0">' +
      '<h1 class="h6 fw-bold mb-1">' + esc(m.title) + "</h1>" +
      '<div class="text-secondary small">' + (st.cinema ? esc(st.cinema) + " · Phòng " + esc(st.room) : "") + "</div>" +
      '<div class="text-warning small">' + (st.time ? w.hm + " · " + dayLabel(w.date) + " " + w.dm : "") + "</div>" +
      "</div>" +
      "</div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Mã đặt vé</span><b class="soa-info-value text-warning font-monospace">' + code(b) + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Ghế đã chọn</span><b class="soa-info-value text-warning">' + esc((Array.isArray(b.seats) ? b.seats : []).join(", ")) + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Tổng thanh toán</span><b class="soa-info-value fs-4 text-warning">' + money(b.totalPrice) + "</b></div>" +
      '<div class="text-start mt-3" id="cpOtpWrap">' + (requireOtp ? otpHtml() : "") + "</div>" +
      '<div id="confirmErr" class="mt-3"></div>' +
      '<button type="button" class="btn btn-primary btn-lg w-100 py-3 mt-3 fw-bold shadow" id="btnConfirmPay"' + (requireOtp ? " disabled" : "") + ">" +
      '<i class="bi bi-check-circle-fill me-2"></i> Tôi đã thanh toán' +
      "</button>" +
      "</div>" +
      "</div>"
    );

    function cpTick() {
      var leftEl = $("#cpLeft");
      if (!leftEl) return;
      var left = deadline ? deadline - new Date() : 0;
      leftEl.textContent = "Còn " + mmss(left);
      if (deadline && left <= 0) {
        clearPayToken();
        leave();
        show(stateBox("⌛", "Đơn đã hết hạn, ghế đã được nhả", "Đơn đặt vé " + code(b) + " đã hết thời gian giữ ghế.", '<a href="#/" class="btn btn-primary mt-3">Chọn suất khác</a>'));
      }
    }
    cpTick();
    every(cpTick, 1000);

    var confirmBtn = $("#btnConfirmPay");
    var busy = false;

    function wireOtp() {
      renderStepper(0);
      bindOtp(id, b.username, payToken, function (val) {
        if (confirmBtn) confirmBtn.disabled = !val;
        if (val) renderStepper(2);
      }, function () {
        renderStepper(1);
      }, { autoSend: true });
    }
    if (requireOtp) wireOtp();

    if (confirmBtn) {
      confirmBtn.onclick = async function () {
        if (busy) return;
        var otpCode = otpValue();
        if (requireOtp && !otpCode) {
          $("#confirmErr").innerHTML = '<div class="alert alert-warning py-2 small mb-0">Vui lòng bấm Gửi mã OTP rồi nhập đủ 6 chữ số.</div>';
          return;
        }
        busy = true;
        confirmBtn.disabled = true;
        confirmBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span> Đang xác nhận...';
        $("#confirmErr").innerHTML = "";
        try {
          var payload = { username: b.username, paymentMethod: "BANK_TRANSFER" };
          if (otpCode) payload.otp = otpCode;
          var res = await call("booking", "POST", "/api/booking/" + encodeURIComponent(id) + "/pay", payload, payToken);
          if (res.status === "PAID") {
            clearPayToken();
            sessionStorage.setItem("soa.paid." + id, JSON.stringify({
              method: "BANK_TRANSFER",
              transactionId: res.payment && res.payment.transactionId,
              notification: res.notification
            }));
            if (user) {
              location.hash = "#/ticket/" + id + "/new";
              return;
            }
            leave();
            show(
              '<div class="container py-4" style="max-width: 520px;">' +
              '<div class="panel p-4 text-center">' +
              '<div class="fs-1 mb-2">✅</div>' +
              '<h1 class="h4 fw-bold text-success mb-2">Thanh toán thành công</h1>' +
              '<p class="text-secondary small mb-3">Đơn <b>' + code(b) + "</b> (" + esc(b.seats.join(", ")) + ") đã được xác nhận. Màn hình máy tính của bạn sẽ tự động chuyển sang vé điện tử.</p>" +
              '<a href="#/ticket/' + esc(id) + '" class="btn btn-primary px-4">Xem vé</a>' +
              '<p class="text-secondary small mt-2 mb-0">Nếu bạn mở từ thiết bị khác chưa đăng nhập, hệ thống sẽ yêu cầu đăng nhập tài khoản đặt vé để xem vé.</p>' +
              "</div></div>"
            );
            return;
          }
          $("#confirmErr").innerHTML = '<div class="alert alert-warning py-2 small mb-0">Giao dịch chưa hoàn tất. Vui lòng thử lại.</div>';
        } catch (e) {
          if (e.code === "ALREADY_PAID") {
            clearPayToken();
            if (user) { location.hash = "#/ticket/" + id; return; }
            show(stateBox("✅", "Đơn đã được thanh toán", "Đơn đặt vé " + code(b) + " đã được xác nhận trước đó.", '<a href="#/ticket/' + esc(id) + '" class="btn btn-primary mt-3">Xem vé</a>'));
            return;
          }
          if (e.code === "BOOKING_CANCELLED") {
            clearPayToken();
            show(stateBox("⌛", "Đơn đã hết hạn hoặc đã bị hủy", "Đơn đặt vé " + code(b) + " không còn hiệu lực, ghế đã được nhả.", '<a href="#/" class="btn btn-primary mt-3">Chọn suất khác</a>'));
            return;
          }
          if (e.code === "OTP_REQUIRED" && !requireOtp) {
            requireOtp = true;
            $("#cpOtpWrap").innerHTML = otpHtml();
            wireOtp();
            $("#confirmErr").innerHTML = '<div class="alert alert-info py-2 small mb-0">' + esc(e.message) + "</div>";
            busy = false;
            confirmBtn.innerHTML = '<i class="bi bi-check-circle-fill me-2"></i> Tôi đã thanh toán';
            return;
          }
          var isPayErr = /PAYMENT_SERVICE_/.test(e.code || "");
          var msg = isPayErr ? "Cổng thanh toán đang bận, ghế của bạn vẫn được giữ." : e.message;
          $("#confirmErr").innerHTML = '<div class="alert alert-danger py-2 small mb-0">⚠ ' + esc(msg) +
            (isPayErr ? ' <button type="button" class="btn btn-sm btn-outline-light ms-2" id="cpRetryBtn">Thử lại</button>' : "") + "</div>";
          var rb = $("#cpRetryBtn");
          if (rb) rb.onclick = function () { confirmBtn.click(); };
        }
        busy = false;
        confirmBtn.disabled = requireOtp && !otpValue();
        confirmBtn.innerHTML = '<i class="bi bi-check-circle-fill me-2"></i> Tôi đã thanh toán';
      };
    }
  }

  /* =============================================================================
     KẾT QUẢ TỪ VNPAY SANDBOX: Payment đã ghi giao dịch, Booking đối soát để chốt đơn
  ============================================================================= */
  async function vnpayReturn(id, result) {
    if (needLogin()) return;
    var alive = current();
    if (result !== "ok") {
      show(stateBox("❌", "Thanh toán VNPAY chưa hoàn tất",
        "Giao dịch bị hủy hoặc không thành công. Ghế vẫn được giữ trong thời gian cho phép, bạn có thể thử lại.",
        '<a class="btn btn-primary mt-3" href="#/pay/' + esc(id) + '">Quay lại thanh toán</a>'));
      return;
    }
    show(stateBox("⏳", "Đang xác nhận thanh toán...", "Vui lòng không đóng trang.", ""));
    try {
      var r = await call("booking", "POST", "/api/booking/" + encodeURIComponent(id) + "/pay", {
        username: user.username,
        paymentMethod: "VNPAY"
      });
      if (!alive()) return;
      if (r.status === "PAID") {
        sessionStorage.setItem("soa.paid." + id, JSON.stringify({
          method: "VNPAY",
          transactionId: r.payment && r.payment.transactionId,
          notification: r.notification
        }));
        location.hash = "#/ticket/" + id + "/new";
        return;
      }
      throw new Error("Giao dịch chưa được ghi nhận.");
    } catch (e) {
      if (!alive()) return;
      if (e.code === "ALREADY_PAID") { location.hash = "#/ticket/" + id; return; }
      show(stateBox("⚠️", "Chưa chốt được đơn", e.message || "Vui lòng kiểm tra lại trong mục Vé của tôi.",
        '<a class="btn btn-primary mt-3" href="#/my">Vé của tôi</a>'));
    }
  }

  /* =============================================================================
     VÉ ĐIỆN TỬ (MÃ VẠCH 1D CODE 128, RĂNG CƯA ĐỤC LỖ, BẢN IN SẮC NÉT)
  ============================================================================= */
  async function ticket(id, fresh) {
    if (needLogin()) return;
    var alive = current();
    show('<div class="skel" style="height:380px;max-width:880px;margin:40px auto;border-radius:24px"></div>');

    var o;
    try {
      o = await loadOrder(id);
    } catch (e) {
      if (alive()) {
        show(back("#/my", "Vé của tôi") + errorBox(e, e.code !== "FORBIDDEN" && e.code !== "NOT_FOUND"));
        bindRetry(function () { ticket(id, fresh); });
      }
      return;
    }
    if (!alive()) return;

    var b = o.b, m = o.m, st = o.st || {}, w = when(st.time);
    if (b.status === "PENDING") { location.hash = "#/pay/" + id; return; }
    if (b.status === "CANCELLED") { expired(o); return; }

    var paid = null;
    try { paid = JSON.parse(sessionStorage.getItem("soa.paid." + id) || "null"); } catch (e) { }
    var pm = paid && methodOf(paid.method);
    var started = st.time && !upcoming(st);
    var note = fresh
      ? (paid && paid.notification === "FAILED"
        ? "Vé đã được xác nhận. Thông báo qua email sẽ được gửi bổ sung sau ít phút."
        : "Vé xem phim đã được tạo và gửi thông báo xác nhận tới tài khoản của bạn.")
      : "";

    var bookingCode = code(b);

    // X4: Lazy-load thư viện barcode.js khi vào trang vé điện tử
    if (!window.Barcode) {
      try { await loadScript("js/barcode.js"); } catch (e) {}
      if (!alive()) return;
    }

    // Sinh mã vạch 1D Code 128 bằng thuần JS SVG (chạy 100% offline)
    var barcodeSvg = window.Barcode
      ? window.Barcode.svg(bookingCode, { height: 64, showText: false, barWidth: 2, quietZone: 12 })
      : '<div class="font-monospace fs-4 text-center">' + bookingCode + "</div>";

    show(
      (fresh ? steps(3) : back("#/my", "Vé của tôi")) +
      '<div class="eticket-wrapper my-4">' +
      '<div class="eticket-card ' + (fresh ? "fresh-reveal" : "") + '">' +
      // Khối thân vé chính (bên trái)
      '<div class="eticket-main">' +
      '<div class="eticket-header d-flex justify-content-between align-items-center mb-3">' +
      '<div class="d-flex align-items-center gap-2">' +
      '<span class="brand-mark">▶</span>' +
      '<span class="fw-bold fs-5">SOA<b>Cinema</b></span>' +
      "</div>" +
      '<span class="badge bg-success-subtle text-success px-3 py-1 rounded-pill">' +
      '<i class="bi bi-check-circle-fill me-1"></i> ' + (fresh ? "Thanh toán thành công" : "Vé hợp lệ") +
      "</span>" +
      "</div>" +

      '<div class="eticket-movie-info d-flex gap-3 align-items-start mb-4">' +
      poster(m, "ticket-poster") +
      '<div>' +
      '<h2 class="eticket-movie-title mb-1">' + esc(m.title) + "</h2>" +
      (m.titleVi && m.titleVi !== m.title ? '<div class="text-secondary small mb-2">' + esc(m.titleVi) + "</div>" : "") +
      '<div class="d-flex gap-2 flex-wrap mb-2">' +
      '<span class="badge bg-secondary-subtle text-body small">' + esc(m.genre) + "</span>" +
      (m.ageRating ? ageBadge(m.ageRating) : "") +
      '<span class="badge bg-secondary-subtle text-body small">' + duration(m.duration) + "</span>" +
      "</div>" +
      (note ? '<p class="text-success small mb-0"><i class="bi bi-info-circle me-1"></i>' + note + "</p>" : "") +
      "</div>" +
      "</div>" +

      '<div class="eticket-grid">' +
      '<div class="soa-info-row"><span class="soa-info-label">Rạp chiếu</span><b class="soa-info-value">' + esc(st.cinema || "—") + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Phòng chiếu</span><b class="soa-info-value">Phòng ' + esc(st.room || "—") + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Suất chiếu</span><b class="soa-info-value text-warning">' + esc(st.time ? w.full : "—") + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Ghế (' + (Array.isArray(b.seats) ? b.seats.length : 0) + ' vé)</span><b class="soa-info-value text-warning fs-5">' + esc((Array.isArray(b.seats) ? b.seats : []).join(", ")) + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Đơn giá</span><b class="soa-info-value">' + money(unitPriceOf(b)) + " / ghế</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Tổng thanh toán</span><b class="soa-info-value">' + money(b.totalPrice) + "</b></div>" +
      '<div class="soa-info-row"><span class="soa-info-label">Phương thức</span><b class="soa-info-value">' + esc(pm ? pm.label : "Chuyển khoản") + "</b></div>" +
      "</div>" +
      "</div>" +

      // Khối cuống vé kiểm soát (bên phải, đục lỗ hai bên)
      '<div class="eticket-stub text-center">' +
      '<div class="stub-brand mb-2 text-secondary small">MÃ SOÁT VÉ ĐIỆN TỬ</div>' +
      '<div class="stub-code font-monospace fs-4 text-warning mb-3">' + bookingCode + "</div>" +

      '<div class="eticket-barcode-box p-3 bg-white rounded shadow-sm mb-3">' +
      barcodeSvg +
      '<div class="barcode-text font-monospace text-dark small mt-1">' + bookingCode + "</div>" +
      "</div>" +

      (started ? '<span class="badge bg-danger mb-2">Suất chiếu đã diễn ra</span>' : badge(b.status)) +
      '<p class="text-secondary small mt-3 mb-0">Đưa mã vạch này cho nhân viên tại rạp để quét kiểm tra vào phòng chiếu.</p>' +
      "</div>" +
      "</div>" +
      "</div>" +

      '<div class="ticket-actions d-flex justify-content-center gap-3 flex-wrap mt-4">' +
      '<button class="btn btn-outline-light px-4 py-2" id="printTicket">' +
      '<i class="bi bi-printer-fill me-2"></i>In / Lưu PDF' +
      "</button>" +
      '<a class="btn btn-primary px-4 py-2" href="#/my">' +
      '<i class="bi bi-ticket-perforated me-2"></i>Vé của tôi' +
      "</a>" +
      '<a class="btn btn-ghost px-4 py-2" href="#/">' +
      '<i class="bi bi-film me-2"></i>Đặt thêm vé' +
      "</a>" +
      "</div>"
    );

    var printBtn = $("#printTicket");
    if (printBtn) {
      printBtn.onclick = function () { window.print(); };
    }
  }

  /* =============================================================================
     VÉ CỦA TÔI (4 TAB TRẠNG THÁI, LIVE UPDATE, COUNTDOWN CHO PENDING)
  ============================================================================= */
  async function my() {
    if (needLogin("#/my")) return;
    var alive = current();
    var cur = sessionStorage.getItem("soa.tab") || "";

    var head = '<div class="section-head mb-4 d-flex justify-content-between align-items-center flex-wrap gap-2">' +
      '<div>' +
      '<h2 class="section-title mb-1">Vé của tôi</h2>' +
      '<div class="text-secondary small">Quản lý lịch sử và trạng thái đơn vé của bạn</div>' +
      "</div>" +
      live("my-live") +
      "</div>";

    show(head + '<div class="tlist">' + Array(4).join('<div class="skel" style="height:110px;border-radius:16px;margin-bottom:12px"></div>') + "</div>");

    var rows, movies = {}, shows = {};

    async function load(first) {
      try {
        rows = await call("booking", "GET", "/api/booking?username=" + encodeURIComponent(user.username));
      } catch (e) {
        if (!alive()) return;
        if (first) { show(head + errorBox(e)); bindRetry(my); }
        else liveTick("my-live", false);
        return false;
      }

      if (first) {
        var missingM = {}, missingS = {};
        rows.forEach(function (b) {
          if (!b.movieTitle && b.movieId) missingM[b.movieId] = true;
          if ((!b.cinema || !b.showTime) && b.showtimeId) missingS[b.showtimeId] = true;
        });
        var mIds = Object.keys(missingM), sIds = Object.keys(missingS);
        if (mIds.length || sIds.length) {
          var fetchedM = await Promise.all(mIds.map(function (id) { return soft("movie", "/api/movies/" + encodeURIComponent(id), null); }));
          var fetchedS = await Promise.all(sIds.map(function (id) { return soft("showtime", "/api/showtimes/" + encodeURIComponent(id), null); }));
          movies = byId(enrichMovies(fetchedM.filter(Boolean)));
          shows = byId(fetchedS.filter(Boolean));
        }
      }

      if (!alive()) return false;
      rows.sort(function (a, b) { return b.id - a.id; });
      return true;
    }

    if (!await load(true)) return;

    if (!rows.length) {
      show(head + stateBox("🎟️", "Bạn chưa có vé nào", "Hãy chọn một bộ phim yêu thích và trải nghiệm đặt vé tiện lợi tại SOA Cinema.",
        '<a class="btn btn-primary mt-3" href="#/">Khám phá phim ngay</a>'));
      return;
    }

    var tabs = [
      ["", "Tất cả"],
      ["PENDING", "Chờ thanh toán"],
      ["PAID", "Đã thanh toán"],
      ["CANCELLED", "Đã hủy"]
    ];

    show(head + '<div id="pending-note"></div><div class="soa-tabs mb-4" id="tabs" role="tablist" aria-label="Lọc đơn theo trạng thái"></div><div id="list"></div>');

    function render() {
      var pending = rows.filter(function (b) { return b.status === "PENDING"; });
      var noteEl = $("#pending-note");
      if (noteEl) {
        noteEl.innerHTML = pending.length
          ? '<div class="alert alert-warning d-flex align-items-center gap-3 mb-4"><i class="bi bi-clock-history fs-4"></i><div>' +
          'Bạn đang có <b>' + pending.length + ' đơn</b> giữ ghế chờ thanh toán. Vui lòng thanh toán trước khi hết giờ để không bị hủy vé.' +
          "</div></div>"
          : "";
      }

      var tabsEl = $("#tabs");
      if (tabsEl) {
        tabsEl.innerHTML = tabs.map(function (t) {
          var n = rows.filter(function (b) { return !t[0] || b.status === t[0]; }).length;
          var badgeClass = !t[0] ? "soa-tab-badge-all" : t[0] === "PENDING" ? "soa-tab-badge-pending" : t[0] === "PAID" ? "soa-tab-badge-paid" : "soa-tab-badge-cancelled";
          return '<button type="button" class="soa-tab' + (t[0] === cur ? " active" : "") + '" data-t="' + t[0] + '" role="tab" aria-selected="' + (t[0] === cur) + '">' +
            '<span>' + esc(t[1]) + '</span><span class="soa-tab-badge ' + badgeClass + '">' + n + "</span></button>";
        }).join("");
        // Gắn sự kiện ngay khi vẽ tab: tab rỗng thoát sớm bên dưới nên không được để ở cuối hàm
        $$("#tabs .soa-tab").forEach(function (t) {
          t.onclick = function () {
            cur = t.dataset.t;
            sessionStorage.setItem("soa.tab", cur);
            render();
          };
        });
      }

      var list = rows.filter(function (b) { return !cur || b.status === cur; });
      var listEl = $("#list");
      if (!listEl) return;

      if (!list.length) {
        listEl.innerHTML = stateBox("🗂️", "Không có đơn nào", "Chưa có đơn đặt vé nào ở trạng thái này.");
        return;
      }

      listEl.innerHTML = '<div class="tlist">' + list.map(function (b) {
        var mv = movies[b.movieId] || enrichMovie({ id: b.movieId, title: b.movieTitle || ("Phim #" + b.movieId), genre: b.movieGenre || "" });
        var s = shows[b.showtimeId] || (b.showTime || b.cinema ? { id: b.showtimeId, cinema: b.cinema || "", room: b.room || "", time: b.showTime || "", price: b.unitPrice } : null);
        var w = s && s.time ? when(s.time) : null;
        var right;

        if (b.status === "PENDING") {
          right = '<span class="price text-warning">' + money(b.totalPrice) + "</span>" +
            '<span class="countdown badge bg-warning text-dark py-2 px-3 my-2" data-exp="' + esc(b.expiresAt || "") + '">Giữ ghế còn --:--</span>' +
            '<div class="row-actions d-flex gap-2 justify-content-end">' +
            '<button class="btn btn-outline-danger btn-sm" data-cancel="' + b.id + '">Hủy đơn</button>' +
            '<a class="btn btn-primary btn-sm px-3" href="#/pay/' + b.id + '">Thanh toán ngay</a>' +
            "</div>";
        } else if (b.status === "PAID") {
          right = '<span class="price text-warning">' + money(b.totalPrice) + "</span>" +
            badge(b.status) +
            '<a class="btn btn-outline-light btn-sm mt-2" href="#/ticket/' + b.id + '"><i class="bi bi-ticket-perforated me-1"></i> Xem vé →</a>';
        } else {
          right = '<span class="price text-secondary">' + money(b.totalPrice) + "</span>" +
            badge(b.status) +
            (s && upcoming(s) ? '<a class="btn btn-ghost btn-sm mt-2" href="#/book/' + b.movieId + "/" + b.showtimeId + '">Đặt lại</a>' : "");
        }

        return '<article class="trow ticket-row ' + esc(b.status) + ' mb-3 p-3 rounded border border-secondary">' +
          poster(mv, "sm") +
          '<div class="trow-body flex-grow-1">' +
          '<h3 class="trow-title fs-5 mb-1">' + esc(mv.title) + "</h3>" +
          '<div class="trow-line text-secondary small d-flex flex-wrap gap-3 my-1">' +
          (s ? '<span><i class="bi bi-geo-alt-fill text-danger me-1"></i>' + esc(s.cinema) + " · Phòng " + esc(s.room) + "</span>" +
            '<span><i class="bi bi-calendar3 me-1"></i>' + w.hm + " · " + w.dm + "/" + esc(String(s.time || "").slice(0, 4)) + "</span>" : "") +
          '<span><i class="bi bi-person-badge-fill me-1"></i>Ghế: ' + esc((Array.isArray(b.seats) ? b.seats : []).join(", ")) + "</span>" +
          "</div>" +
          '<div class="text-secondary small font-monospace mt-1">Mã đặt vé: <b class="text-warning">' + code(b) + "</b> · Đặt lúc: " + esc(when(b.createdAt).full) + "</div>" +
          "</div>" +
          '<div class="right trow-right text-end">' + right + "</div>" +
          "</article>";
      }).join("") + "</div>";

      $$("[data-cancel]").forEach(function (btn) {
        btn.onclick = function () {
          var bookingId = btn.dataset.cancel;
          confirmDialog(
            "Hủy đơn đặt vé",
            "Bạn có chắc muốn hủy đơn đặt vé này không? Ghế sẽ được nhả ngay lập tức.",
            async function () {
              btn.disabled = true;
              try {
                await call("booking", "POST", "/api/booking/" + bookingId + "/cancel", { username: user.username });
                toast("Đã hủy đơn và nhả ghế thành công");
                refresh();
              } catch (e) {
                toast(e.message, "err");
                btn.disabled = false;
              }
            }
          );
        };
      });

      countdown();
      liveTick("my-live", true);
    }

    function countdown() {
      var expiredNow = false;
      $$(".countdown").forEach(function (el) {
        var d = toDate(el.dataset.exp), left = d ? d - new Date() : 0;
        var urgent = left < 60000;
        el.textContent = left > 0 ? "Giữ ghế còn " + mmss(left) : "Đã hết thời gian giữ ghế";
        el.classList.toggle("bg-danger", urgent);
        el.classList.toggle("bg-warning", !urgent);
        if (left <= 0) expiredNow = true;
      });

      if (expiredNow && !countdown.busy) {
        countdown.busy = true;
        setTimeout(function () {
          refresh().then(function () { countdown.busy = false; });
        }, 1500);
      }
    }

    async function refresh() {
      var ae = document.activeElement;
      var focusSel = null;
      if (ae) {
        if (ae.dataset && ae.dataset.t !== undefined) focusSel = '#tabs .soa-tab[data-t="' + ae.dataset.t + '"]';
        else if (ae.dataset && ae.dataset.cancel) focusSel = '[data-cancel="' + ae.dataset.cancel + '"]';
        else if (ae.tagName === "A" && ae.getAttribute("href")) focusSel = '#list a[href="' + ae.getAttribute("href") + '"]';
      }
      if (await load(false)) {
        render();
        if (focusSel) {
          var target = $(focusSel);
          if (target) try { target.focus({ preventScroll: true }); } catch (e) {}
        }
      }
    }

    render();
    every(countdown, 1000);
    every(refresh, 20000);
  }

  /* =============================================================================
     ĐĂNG NHẬP / ĐĂNG KÝ
  ============================================================================= */
  function login(mode) {
    if (user) { location.hash = "#/"; return; }
    var reg = mode === "register";

    show(
      '<div class="auth-wrapper d-flex justify-content-center align-items-center py-5">' +
      '<div class="auth-card d-flex flex-column flex-md-row rounded-4 overflow-hidden shadow-lg border border-secondary" style="max-width: 900px; width: 100%;">' +
      '<div class="auth-art p-4 p-md-5 bg-gradient d-flex flex-column justify-content-between" style="flex: 1.1; background: linear-gradient(135deg, #111520 0%, #1e2538 100%);">' +
      '<div>' +
      '<div class="d-flex align-items-center gap-2 mb-3">' +
      '<span class="brand-mark fs-4 text-warning">▶</span>' +
      '<span class="fs-4 fw-bold">SOA<b>Cinema</b></span>' +
      "</div>" +
      '<h2 class="fs-3 fw-bold mb-3">Trải nghiệm điện ảnh<br>đỉnh cao chỉ trong vài bước.</h2>' +
      '<ul class="list-unstyled text-secondary mb-4">' +
      '<li class="mb-2"><i class="bi bi-film text-warning me-2"></i>Cập nhật liên tục lịch chiếu 7 ngày tới</li>' +
      '<li class="mb-2"><i class="bi bi-grid-3x3-gap text-warning me-2"></i>Chọn ghế trực quan trên sơ đồ thời gian thực</li>' +
      '<li class="mb-2"><i class="bi bi-qr-code-scan text-warning me-2"></i>Thanh toán nhanh chóng qua QR chuyển khoản (OTP) và VNPAY Sandbox</li>' +
      '<li class="mb-2"><i class="bi bi-upc-scan text-warning me-2"></i>Vé điện tử mã vạch 1D tiện lợi, kiểm soát dễ dàng</li>' +
      "</ul>" +
      "</div>" +
      '<span class="text-secondary small">Ghế được giữ 10 phút để bạn an tâm hoàn tất thanh toán.</span>' +
      "</div>" +

      '<form class="auth-form p-4 p-md-5 bg-dark" id="auth" novalidate style="flex: 1;">' +
      '<h1 class="fs-3 fw-bold mb-2">' + (reg ? "Tạo tài khoản mới" : "Chào mừng trở lại") + "</h1>" +
      '<p class="text-secondary small mb-4">' + (reg ? "Đăng ký để nhận nhiều ưu đãi và quản lý vé tiện lợi." : "Đăng nhập để tiếp tục đặt vé của bạn.") + "</p>" +

      '<div id="err"></div>' +

      '<div class="mb-3">' +
      '<label class="form-label small text-secondary" for="u">Tên đăng nhập <span class="text-danger" aria-hidden="true">*</span></label>' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="u" autocomplete="username" required placeholder="Nhập tên tài khoản">' +
      "</div>" +

      (reg ? '<div class="mb-3">' +
        '<label class="form-label small text-secondary" for="e">Email <span class="text-danger" aria-hidden="true">*</span> <span class="text-muted">(nhận mã OTP khi thanh toán)</span></label>' +
        '<input class="form-control bg-secondary-subtle border-secondary" id="e" type="email" autocomplete="email" required placeholder="email@domain.com">' +
        "</div>" : "") +

      '<div class="' + (reg ? "mb-3" : "mb-4") + '">' +
      '<label class="form-label small text-secondary" for="p">Mật khẩu <span class="text-danger" aria-hidden="true">*</span></label>' +
      '<div class="input-group">' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="p" type="password" autocomplete="' + (reg ? "new-password" : "current-password") + '" required' + (reg ? ' minlength="6" placeholder="Tối thiểu 6 ký tự"' : ' placeholder="Nhập mật khẩu"') + ">" +
      '<button type="button" class="btn btn-outline-secondary" id="eye" aria-label="Hiện hoặc ẩn mật khẩu"><i class="bi bi-eye"></i></button>' +
      "</div>" +
      "</div>" +

      (reg ? '<div class="mb-4">' +
        '<label class="form-label small text-secondary" for="p2">Xác nhận mật khẩu <span class="text-danger" aria-hidden="true">*</span></label>' +
        '<div class="input-group">' +
        '<input class="form-control bg-secondary-subtle border-secondary" id="p2" type="password" autocomplete="new-password" required minlength="6" placeholder="Nhập lại mật khẩu">' +
        '<button type="button" class="btn btn-outline-secondary" id="eye2" aria-label="Hiện hoặc ẩn mật khẩu xác nhận"><i class="bi bi-eye"></i></button>' +
        "</div>" +
        "</div>" : "") +

      (!reg ? '<div class="text-end mb-3"><a href="#/forgot" class="small text-warning text-decoration-none">Quên mật khẩu?</a></div>' : "") +

      '<button class="btn btn-primary w-100 py-2 mb-3 font-weight-bold" id="go" type="submit">' +
      (reg ? "Tạo tài khoản ngay" : "Đăng nhập") +
      "</button>" +

      '<p class="text-secondary text-center small mb-0">' +
      (reg ? 'Đã có tài khoản? <a href="#/login" class="text-warning">Đăng nhập ngay</a>' : 'Chưa có tài khoản? <a href="#/register" class="text-warning">Đăng ký mới</a>') +
      "</p>" +
      "</form>" +
      "</div>" +
      "</div>"
    );

    var uEl = $("#u");
    if (uEl) uEl.focus();

    if (!reg && sessionStorage.getItem("soa.expired") === "1") {
      sessionStorage.removeItem("soa.expired");
      var errInit = $("#err");
      if (errInit) {
        errInit.innerHTML = '<div class="alert alert-warning py-2 px-3 small mb-3">⚠ ' + esc(FRIENDLY.UNAUTHORIZED) + "</div>";
      }
    }

    var eyeBtn = $("#eye");
    if (eyeBtn) {
      eyeBtn.onclick = function () {
        var p = $("#p"), hidden = p.type === "password";
        p.type = hidden ? "text" : "password";
        this.innerHTML = hidden ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
      };
    }

    var eye2Btn = $("#eye2");
    if (eye2Btn) {
      eye2Btn.onclick = function () {
        var p2 = $("#p2"), hidden = p2.type === "password";
        p2.type = hidden ? "text" : "password";
        this.innerHTML = hidden ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
      };
    }

    $("#auth").onsubmit = async function (ev) {
      ev.preventDefault();
      var u = $("#u").value.trim(), p = $("#p").value, p2 = $("#p2") ? $("#p2").value : "", eVal = $("#e") ? $("#e").value.trim() : "", err = $("#err"), btn = $("#go"), label = btn.textContent;
      var problem = !u ? "Vui lòng nhập tên đăng nhập."
        : !p ? "Vui lòng nhập mật khẩu."
        : reg && p.length < 6 ? "Mật khẩu cần ít nhất 6 ký tự."
        : reg && p !== p2 ? "Mật khẩu xác nhận không khớp."
        : reg && !eVal ? "Vui lòng nhập email để nhận mã OTP thanh toán."
        : reg && (eVal.length > 100 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(eVal)) ? "Email không hợp lệ hoặc vượt quá 100 ký tự."
        : "";

      if (problem) {
        err.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ ' + problem + "</div>";
        return;
      }

      err.innerHTML = "";
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span> Đang xử lý...';

      try {
        if (reg) {
          var emailVal = $("#e") ? $("#e").value.trim() : "";
          await call("user", "POST", "/api/register", { username: u, password: p, email: emailVal });
        }
        var r = await call("user", "POST", "/api/login", { username: u, password: p });
        if (r.role === "ADMIN") {
          throw new Error("Tài khoản quản trị viên không thể đăng nhập tại trang khách hàng. Vui lòng dùng trang Quản trị.");
        }
        user = { id: r.id, username: r.username, role: r.role, token: r.token };
        sessionStorage.setItem("soa.user", JSON.stringify(user));

        toast(reg ? "Tạo tài khoản thành công! Xin chào " + r.username : "Xin chào " + r.username + "!");
        var next = sessionStorage.getItem("soa.next");
        sessionStorage.removeItem("soa.next");
        location.hash = next || "#/";
        nav();
      } catch (e) {
        err.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ ' + esc(e.message) + "</div>";
        btn.disabled = false;
        btn.textContent = label;
      }
    };
  }

  function forgotPassword() {
    if (user) { location.hash = "#/"; return; }
    var state = { challengeId: "", username: "", maskedEmail: "" };
    show(
      '<div class="auth-wrapper d-flex justify-content-center align-items-center py-5">' +
      '<div class="panel p-4 p-md-5 shadow-lg border border-secondary" style="max-width: 480px; width: 100%; border-radius: 20px;">' +
      '<h1 class="fs-4 fw-bold mb-2">Khôi phục mật khẩu</h1>' +
      '<p class="text-secondary small mb-4">Nhập tên đăng nhập để nhận mã xác nhận 6 số gửi qua email đã đăng ký.</p>' +
      '<div id="fpErr"></div>' +
      '<form id="fpStep1" novalidate>' +
      '<div class="mb-3"><label class="form-label small text-secondary" for="fpUser">Tên đăng nhập <span class="text-danger" aria-hidden="true">*</span></label>' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="fpUser" autocomplete="username" required placeholder="Nhập tên tài khoản"></div>' +
      '<button type="submit" class="btn btn-primary w-100 py-2 fw-bold" id="fpSendBtn">Gửi mã xác nhận qua email</button>' +
      '</form>' +
      '<form id="fpStep2" class="d-none" novalidate>' +
      '<div class="alert alert-info py-2 px-3 small mb-3" id="fpHint"></div>' +
      '<div class="mb-3"><label class="form-label small text-secondary" for="fpOtp">Mã xác nhận (6 chữ số) <span class="text-danger" aria-hidden="true">*</span></label>' +
      '<input class="form-control bg-secondary-subtle border-secondary text-center font-monospace fs-5" id="fpOtp" inputmode="numeric" maxlength="6" required placeholder="000000"></div>' +
      '<div class="mb-3"><label class="form-label small text-secondary" for="fpPass">Mật khẩu mới <span class="text-danger" aria-hidden="true">*</span></label>' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="fpPass" type="password" autocomplete="new-password" minlength="6" required placeholder="Tối thiểu 6 ký tự"></div>' +
      '<div class="mb-4"><label class="form-label small text-secondary" for="fpPass2">Xác nhận mật khẩu mới <span class="text-danger" aria-hidden="true">*</span></label>' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="fpPass2" type="password" autocomplete="new-password" minlength="6" required placeholder="Nhập lại mật khẩu mới"></div>' +
      '<button type="submit" class="btn btn-primary w-100 py-2 fw-bold" id="fpConfirmBtn">Đặt lại mật khẩu</button>' +
      '</form>' +
      '<p class="text-secondary text-center small mt-3 mb-0"><a href="#/login" class="text-warning">Quay lại đăng nhập</a></p>' +
      '</div></div>'
    );
    var uInp = $("#fpUser");
    if (uInp) uInp.focus();
    $("#fpStep1").onsubmit = async function (ev) {
      ev.preventDefault();
      var u = $("#fpUser").value.trim(), err = $("#fpErr"), btn = $("#fpSendBtn");
      if (!u) { err.innerHTML = '<div class="alert alert-danger py-2 small">Vui lòng nhập tên đăng nhập.</div>'; return; }
      err.innerHTML = "";
      btn.disabled = true;
      btn.textContent = "Đang gửi mã...";
      try {
        var r = await call("user", "POST", "/api/password-reset/request", { username: u });
        state.challengeId = r.challengeId;
        state.username = u;
        state.maskedEmail = r.maskedEmail;
        $("#fpStep1").classList.add("d-none");
        $("#fpStep2").classList.remove("d-none");
        $("#fpHint").innerHTML = "Mã xác nhận đã được gửi tới email <b>" + esc(r.maskedEmail) + "</b>.";
        $("#fpOtp").focus();
      } catch (e) {
        err.innerHTML = '<div class="alert alert-danger py-2 small">⚠ ' + esc(e.message) + "</div>";
        btn.disabled = false;
        btn.textContent = "Gửi mã xác nhận qua email";
      }
    };
    $("#fpStep2").onsubmit = async function (ev) {
      ev.preventDefault();
      var otp = ($("#fpOtp").value || "").replace(/\D/g, ""), pw = $("#fpPass").value, pw2 = $("#fpPass2").value;
      var err = $("#fpErr"), btn = $("#fpConfirmBtn");
      var prob = otp.length !== 6 ? "Vui lòng nhập đủ 6 chữ số mã xác nhận."
        : pw.length < 6 ? "Mật khẩu mới cần ít nhất 6 ký tự."
        : pw !== pw2 ? "Mật khẩu xác nhận không khớp." : "";
      if (prob) { err.innerHTML = '<div class="alert alert-danger py-2 small">⚠ ' + prob + "</div>"; return; }
      err.innerHTML = "";
      btn.disabled = true;
      btn.textContent = "Đang cập nhật...";
      try {
        await call("user", "POST", "/api/password-reset/confirm", {
          challengeId: state.challengeId,
          otp: otp,
          newPassword: pw
        });
        toast("Đặt lại mật khẩu thành công! Vui lòng đăng nhập lại.");
        location.hash = "#/login";
      } catch (e) {
        err.innerHTML = '<div class="alert alert-danger py-2 small">⚠ ' + esc(e.message) + "</div>";
        btn.disabled = false;
        btn.textContent = "Đặt lại mật khẩu";
      }
    };
  }

  /* =============================================================================
     THÔNG TIN TÀI KHOẢN (#/account)
  ============================================================================= */
  function pwStrength(pw) {
    if (!pw) return { label: "", cls: "bg-secondary", pct: 0 };
    var score = 0;
    if (pw.length >= 6) score++;
    if (pw.length >= 10) score++;
    if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score++;
    if (/[0-9]/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score++;
    if (score <= 1) return { label: "Yếu", cls: "bg-danger", pct: 33 };
    if (score <= 2) return { label: "Trung bình", cls: "bg-warning", pct: 66 };
    return { label: "Mạnh", cls: "bg-success", pct: 100 };
  }

  async function account() {
    if (needLogin()) return;
    var alive = current();
    show(
      back("#/", "Trang chủ") +
      '<div class="container py-3" style="max-width:760px">' +
      '<div class="skel" style="height:360px;border-radius:18px"></div>' +
      "</div>"
    );

    var profile, bookings;
    try {
      var res = await Promise.all([
        call("user", "GET", "/api/users/" + encodeURIComponent(user.id)),
        soft("booking", "/api/booking?username=" + encodeURIComponent(user.username), [])
      ]);
      profile = res[0];
      bookings = Array.isArray(res[1]) ? res[1] : [];
    } catch (e) {
      if (!alive()) return;
      if (e.code === "USER_NOT_FOUND" || e.code === "UNAUTHORIZED") {
        sessionStorage.removeItem("soa.user");
        user = null;
        sessionStorage.setItem("soa.next", "#/account");
        location.hash = "#/login";
        return;
      }
      show(back("#/", "Trang chủ") + errorBox(e, true));
      bindRetry(function () { account(); });
      return;
    }
    if (!alive()) return;

    var roleLabel = profile.role === "ADMIN" ? "Quản trị viên" : "Khách hàng";
    var totalCount = bookings.length;
    var paidCount = bookings.filter(function (b) { return b.status === "PAID"; }).length;
    var pendingCount = bookings.filter(function (b) { return b.status === "PENDING"; }).length;
    var origEmail = profile.email || "";

    show(
      back("#/", "Trang chủ") +
      '<div class="container py-2" style="max-width:760px">' +
      '<div class="panel mb-4">' +
      '<div class="d-flex flex-wrap align-items-center justify-content-between gap-3 pb-3 mb-3 border-bottom border-secondary border-opacity-50">' +
      '<div class="d-flex align-items-center gap-3">' +
      '<span class="avatar rounded-circle d-inline-flex align-items-center justify-content-center fw-bold" style="width:52px;height:52px;font-size:1.35rem;background:var(--cinema-gold);color:#0b0d12">' + esc((profile.username || "U").charAt(0).toUpperCase()) + "</span>" +
      '<div>' +
      '<h1 class="h4 mb-1">' + esc(profile.username) + "</h1>" +
      '<div class="d-flex flex-wrap align-items-center gap-2 small">' +
      '<span class="badge bg-warning text-dark">' + esc(roleLabel) + "</span>" +
      (origEmail ? '<span class="text-secondary"><i class="bi bi-envelope me-1"></i>' + esc(origEmail) + "</span>" : '<span class="badge bg-danger-subtle text-danger">Chưa cập nhật email</span>') +
      "</div>" +
      "</div>" +
      "</div>" +
      '<a href="#/my" class="btn btn-outline-warning btn-sm"><i class="bi bi-ticket-perforated me-1"></i>Vé của tôi</a>' +
      "</div>" +
      '<div class="row g-2 text-center">' +
      '<div class="col-4"><div class="p-2 rounded bg-body-tertiary border border-secondary border-opacity-25"><div class="small text-secondary">Tổng đơn</div><b class="fs-5">' + totalCount + "</b></div></div>" +
      '<div class="col-4"><div class="p-2 rounded bg-body-tertiary border border-secondary border-opacity-25"><div class="small text-secondary">Đã thanh toán</div><b class="fs-5 text-success">' + paidCount + "</b></div></div>" +
      '<div class="col-4"><div class="p-2 rounded bg-body-tertiary border border-secondary border-opacity-25"><div class="small text-secondary">Chờ thanh toán</div><b class="fs-5 text-warning">' + pendingCount + "</b></div></div>" +
      "</div>" +
      "</div>" +

      '<div class="panel">' +
      '<h2 class="h5 mb-3"><i class="bi bi-person-gear text-warning me-2"></i>Cập nhật thông tin tài khoản</h2>' +
      '<div id="accErr"></div>' +
      '<form id="accForm" novalidate>' +
      '<div class="row g-3 mb-3">' +
      '<div class="col-md-6">' +
      '<label class="form-label small text-secondary" for="accUser">Tên đăng nhập</label>' +
      '<div class="input-group">' +
      '<span class="input-group-text soa-locked-addon" aria-hidden="true"><i class="bi bi-lock-fill"></i></span>' +
      '<input class="form-control soa-locked-input" id="accUser" value="' + esc(profile.username) + '" disabled readonly tabindex="-1">' +
      "</div>" +
      '<div class="form-text small">Tên đăng nhập không thể thay đổi.</div>' +
      "</div>" +
      '<div class="col-md-6">' +
      '<label class="form-label small text-secondary" for="accRole">Vai trò</label>' +
      '<div class="input-group">' +
      '<span class="input-group-text soa-locked-addon" aria-hidden="true"><i class="bi bi-lock-fill"></i></span>' +
      '<input class="form-control soa-locked-input" id="accRole" value="' + esc(roleLabel) + '" disabled readonly tabindex="-1">' +
      "</div>" +
      '<div class="form-text small">Vai trò được cố định theo tài khoản.</div>' +
      "</div>" +
      "</div>" +

      '<div class="mb-4">' +
      '<label class="form-label small text-secondary" for="accEmail">Email nhận vé &amp; mã OTP</label>' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="accEmail" type="email" maxlength="100" value="' + esc(origEmail) + '" placeholder="email@domain.com">' +
      '<div class="form-text small">Tối đa 100 ký tự. Bắt buộc có email để nhận mã OTP khi thanh toán.</div>' +
      "</div>" +

      '<div class="border-top border-secondary border-opacity-50 pt-3 mb-3">' +
      '<div class="fw-semibold small mb-2"><i class="bi bi-key me-1 text-warning"></i>Đổi mật khẩu <span class="text-secondary fw-normal">(để trống nếu không đổi)</span></div>' +
      '<div class="mb-3">' +
      '<label class="form-label small text-secondary" for="accCurPw">Mật khẩu hiện tại</label>' +
      '<div class="input-group">' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="accCurPw" type="password" autocomplete="current-password" placeholder="Nhập mật khẩu hiện tại">' +
      '<button type="button" class="btn btn-outline-secondary acc-eye" data-target="accCurPw" aria-label="Hiện/ẩn mật khẩu"><i class="bi bi-eye"></i></button>' +
      "</div>" +
      "</div>" +
      '<div class="row g-3">' +
      '<div class="col-md-6">' +
      '<label class="form-label small text-secondary" for="accNewPw">Mật khẩu mới</label>' +
      '<div class="input-group">' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="accNewPw" type="password" autocomplete="new-password" maxlength="72" placeholder="6 - 72 ký tự">' +
      '<button type="button" class="btn btn-outline-secondary acc-eye" data-target="accNewPw" aria-label="Hiện/ẩn mật khẩu"><i class="bi bi-eye"></i></button>' +
      "</div>" +
      '<div class="progress mt-2" style="height:5px"><div class="progress-bar" id="accPwBar" style="width:0%"></div></div>' +
      '<div class="small text-secondary mt-1" id="accPwLabel"></div>' +
      "</div>" +
      '<div class="col-md-6">' +
      '<label class="form-label small text-secondary" for="accCfgPw">Xác nhận mật khẩu mới</label>' +
      '<div class="input-group">' +
      '<input class="form-control bg-secondary-subtle border-secondary" id="accCfgPw" type="password" autocomplete="new-password" maxlength="72" placeholder="Nhập lại mật khẩu mới">' +
      '<button type="button" class="btn btn-outline-secondary acc-eye" data-target="accCfgPw" aria-label="Hiện/ẩn mật khẩu"><i class="bi bi-eye"></i></button>' +
      "</div>" +
      "</div>" +
      "</div>" +
      "</div>" +

      '<div class="d-flex flex-wrap gap-2 justify-content-end">' +
      '<button type="button" class="btn btn-outline-secondary" id="accCancel">Hủy</button>' +
      '<button type="submit" class="btn btn-primary px-4" id="accSave"><i class="bi bi-check2-circle me-1"></i>Lưu thay đổi</button>' +
      "</div>" +
      "</form>" +
      "</div>" +
      "</div>"
    );

    var emailEl = $("#accEmail"), curPwEl = $("#accCurPw"), newPwEl = $("#accNewPw"), cfgPwEl = $("#accCfgPw");
    var errEl = $("#accErr"), saveBtn = $("#accSave"), cancelBtn = $("#accCancel");

    function updateDirty() {
      var dirty = emailEl.value.trim() !== origEmail || curPwEl.value !== "" || newPwEl.value !== "" || cfgPwEl.value !== "";
      _accountDirty = dirty;
      window.onbeforeunload = dirty ? function (ev) { ev.preventDefault(); ev.returnValue = ""; return ""; } : null;
    }

    [emailEl, curPwEl, newPwEl, cfgPwEl].forEach(function (el) {
      el.addEventListener("input", updateDirty);
    });

    newPwEl.addEventListener("input", function () {
      var s = pwStrength(newPwEl.value);
      var bar = $("#accPwBar"), lbl = $("#accPwLabel");
      bar.className = "progress-bar " + s.cls;
      bar.style.width = s.pct + "%";
      lbl.textContent = s.label ? "Độ mạnh mật khẩu: " + s.label : "";
    });

    $$(".acc-eye").forEach(function (btn) {
      btn.onclick = function () {
        var inp = $("#" + btn.getAttribute("data-target"));
        if (!inp) return;
        var hidden = inp.type === "password";
        inp.type = hidden ? "text" : "password";
        btn.innerHTML = hidden ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
      };
    });

    cancelBtn.onclick = function () {
      emailEl.value = origEmail;
      curPwEl.value = "";
      newPwEl.value = "";
      cfgPwEl.value = "";
      $("#accPwBar").style.width = "0%";
      $("#accPwLabel").textContent = "";
      errEl.innerHTML = "";
      updateDirty();
    };

    $("#accForm").onsubmit = async function (ev) {
      ev.preventDefault();
      errEl.innerHTML = "";

      var nextEmail = emailEl.value.trim();
      var curPw = curPwEl.value;
      var newPw = newPwEl.value;
      var cfgPw = cfgPwEl.value;
      var wantsPw = !!(curPw || newPw || cfgPw);
      var emailChanged = nextEmail !== origEmail;

      if (!emailChanged && !wantsPw) {
        errEl.innerHTML = '<div class="alert alert-info py-2 px-3 small mb-3">Không có thay đổi nào để lưu.</div>';
        return;
      }

      if (!nextEmail) {
        errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Email không được để trống.</div>';
        return;
      }
      if (nextEmail.length > 100 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(nextEmail)) {
        errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Email không hợp lệ hoặc vượt quá 100 ký tự.</div>';
        return;
      }

      if (wantsPw) {
        if (!curPw) {
          errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Vui lòng nhập mật khẩu hiện tại để đổi mật khẩu.</div>';
          return;
        }
        if (newPw.length < 6 || newPw.length > 72) {
          errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Mật khẩu mới phải từ 6 đến 72 ký tự.</div>';
          return;
        }
        var utf8Len = typeof TextEncoder !== "undefined" ? new TextEncoder().encode(newPw).length : newPw.length;
        if (utf8Len > 72) {
          errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Mật khẩu mới quá dài (tối đa 72 ký tự không dấu).</div>';
          return;
        }
        if (newPw !== cfgPw) {
          errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Xác nhận mật khẩu mới không khớp.</div>';
          return;
        }
      }

      saveBtn.disabled = true;
      var oldLabel = saveBtn.innerHTML;
      saveBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang lưu...';

      try {
        if (wantsPw) {
          try {
            await call("user", "POST", "/api/login", { username: user.username, password: curPw });
          } catch (authErr) {
            errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ Mật khẩu hiện tại không đúng.</div>';
            saveBtn.disabled = false;
            saveBtn.innerHTML = oldLabel;
            return;
          }
        }

        var payload = {};
        if (emailChanged) payload.email = nextEmail;
        if (wantsPw) payload.password = newPw;

        var updated = await call("user", "PUT", "/api/users/" + encodeURIComponent(user.id), payload);
        origEmail = (updated && updated.email != null) ? updated.email : nextEmail;
        user.email = origEmail;
        sessionStorage.setItem("soa.user", JSON.stringify(user));

        curPwEl.value = "";
        newPwEl.value = "";
        cfgPwEl.value = "";
        $("#accPwBar").style.width = "0%";
        $("#accPwLabel").textContent = "";
        updateDirty();

        toast("Cập nhật thông tin tài khoản thành công!");
        account();
      } catch (e) {
        errEl.innerHTML = '<div class="alert alert-danger py-2 px-3 small mb-3">⚠ ' + esc(e.message) + "</div>";
        saveBtn.disabled = false;
        saveBtn.innerHTML = oldLabel;
      }
    };
  }

  function pageContext() {
    return {
      $: $, $$: $$, esc: esc, call: call, soft: soft, byId: byId,
      enrichMovies: enrichMovies, enrichMovie: enrichMovie,
      poster: poster, ageBadge: ageBadge, money: money,
      renderMovieCard: renderMovieCard, openTrailer: openTrailer,
      when: when, ymd: ymd, dayLabel: dayLabel, upcoming: upcoming,
      duration: duration, shortDuration: shortDuration,
      stateBox: stateBox, errorBox: errorBox, bindRetry: bindRetry,
      back: back, show: show, current: current, every: every,
      syncNavHeight: syncNavHeight,
      TOTAL_SEATS: TOTAL_SEATS, ICON_SEARCH: ICON_SEARCH
    };
  }

  /* =============================================================================
     ĐỊNH TUYẾN URL HASH
  ============================================================================= */
  function route() {
    var h = location.hash || "#/", p = h.split("?")[0].split("/");
    if (h === "#movies" || h === "#showtimes") return;

    leave();
    nav();
    window.scrollTo(0, 0);

    if (!p[1] || p[1] === "index") return home();
    if (p[1] === "now-showing" && window.SOA_PAGES && window.SOA_PAGES.nowShowing) return window.SOA_PAGES.nowShowing(pageContext());
    if (p[1] === "schedule" && window.SOA_PAGES && window.SOA_PAGES.schedule) return window.SOA_PAGES.schedule(pageContext());
    if (p[1] === "regulations" || p[1] === "privacy" || p[1] === "terms") {
      var pageKey = p[1], subArg = p[2] || "";
      if (window.SOA_PAGES && window.SOA_PAGES[pageKey]) {
        return window.SOA_PAGES[pageKey](pageContext(), subArg);
      }
      var aliveReg = current();
      show('<div class="skel" style="height:360px;border-radius:16px"></div>');
      loadScript("js/regulations.js").then(function () {
        if (aliveReg() && window.SOA_PAGES && window.SOA_PAGES[pageKey]) {
          window.SOA_PAGES[pageKey](pageContext(), subArg);
        }
      }).catch(function (err) {
        if (aliveReg()) show(errorBox(err));
      });
      return;
    }
    if (p[1] === "movie" && p[2]) return movie(p[2]);
    if (p[1] === "book" && p[3]) return book(p[2], p[3]);
    if (p[1] === "pay" && p[2]) return pay(p[2]);
    if (p[1] === "confirm-pay" && p[2]) return confirmPay(p[2]);
    if (p[1] === "sandbox-pay" && p[2]) {
      var qPart = h.indexOf("?") >= 0 ? h.slice(h.indexOf("?")) : "";
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", "#/confirm-pay/" + p[2] + qPart);
      }
      return confirmPay(p[2]);
    }
    if (p[1] === "vnpay-return" && p[2]) return vnpayReturn(p[2], p[3]);
    if (p[1] === "ticket" && p[2]) return ticket(p[2], p[3] === "new");
    if (p[1] === "result" || p[1] === "my") {
      if (p[1] === "result") { location.replace("#/my"); return; }
      return my();
    }
    if (p[1] === "account") return account();
    if (p[1] === "login") return login();
    if (p[1] === "register") return login("register");
    if (p[1] === "forgot") return forgotPassword();

    show(stateBox(
      "🧭",
      "Không tìm thấy trang",
      "Đường dẫn bạn truy cập không tồn tại hoặc đã được thay đổi.",
      '<a class="btn btn-primary mt-3" href="#/">Về trang chủ</a>'
    ));
  }

  var _lastHash = location.hash || "#/";
  window.addEventListener("hashchange", function () {
    var nextHash = location.hash || "#/";
    if (_accountDirty && nextHash !== _lastHash) {
      if (!window.confirm("Bạn có thay đổi chưa lưu ở trang tài khoản. Bạn có chắc muốn rời đi?")) {
        history.replaceState(null, "", _lastHash);
        return;
      }
      _accountDirty = false;
    }
    _lastHash = nextHash;
    route();
  });
  document.addEventListener("DOMContentLoaded", function () {
    initTrailerModal();
    route();
  });
})();
