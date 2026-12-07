// Cấu hình DUY NHẤT về địa chỉ các service. Sửa ở đây nếu đổi cổng/máy chạy — không sửa rải rác trong từng trang.
// Host lấy theo địa chỉ đang mở trang (localhost khi chạy cùng máy; IP máy chủ khi demo trong mạng LAN).
window.SOA = (function () {
  var host = location.hostname || "localhost";
  // label: tên hiển thị trên giao diện (không đưa cổng/CSDL/công nghệ lên màn hình quản trị — các thông tin đó ở README).
  function s(key, name, port, owner, ping, tech, db, label) { return { key: key, name: name, port: port, owner: owner, ping: ping, tech: tech, db: db, label: label, base: "http://" + host + ":" + port }; }
  function isAllowedGateway(url) {
    try {
      var u = new URL(url, location.origin);
      if (u.origin === location.origin) return true;
      return u.protocol === "http:" && (u.hostname === "localhost" || u.hostname === "127.0.0.1");
    } catch (e) { return false; }
  }
  // M5: Ngoài môi trường local dev (:8080/:8081 HTTP localhost), Admin mặc định gọi qua Gateway origin (không hard-code :5001..:5006).
  var isLocalDev = location.protocol === "http:" &&
    (host === "localhost" || host === "127.0.0.1") &&
    (location.port === "8080" || location.port === "8081") &&
    window.SOA_ENV !== "production";
  var defaultGateway = isLocalDev ? null : ((location.port === "8080" || location.port === "8081") ? ("http://" + host + ":8000") : location.origin);
  var gwParam = (location.search.match(/[?&]gateway=([^&]+)/) || [])[1];
  var gw = defaultGateway;
  try {
    if (gwParam === "off" && isLocalDev) {
      sessionStorage.removeItem("soa.gateway");
      gw = null;
    } else if (gwParam && gwParam !== "off") {
      var decGw = decodeURIComponent(gwParam);
      if (isAllowedGateway(decGw)) {
        sessionStorage.setItem("soa.gateway", decGw);
        gw = decGw;
      }
    } else if (isLocalDev) {
      var storedGw = sessionStorage.getItem("soa.gateway");
      gw = (storedGw && isAllowedGateway(storedGw)) ? storedGw : null;
    }
  } catch (e) {
    var rawGw = gwParam && gwParam !== "off" ? decodeURIComponent(gwParam) : "";
    gw = (rawGw && isAllowedGateway(rawGw)) ? rawGw : defaultGateway;
  }
  var cfg = {
    services: {
      movie:        s("movie", "Movie", 5001, "TV1", "/api/movies", "Python / FastAPI", "movie.db · SQLite", "Phim"),
      showtime:     s("showtime", "Showtime", 5002, "TV2", "/api/showtimes", "Python / FastAPI", "showtime.db · SQLite", "Lịch chiếu"),
      user:         s("user", "User", 5003, "TV3", "/api/users", "Python / FastAPI", "user.db · SQLite", "Tài khoản"),
      booking:      s("booking", "Booking", 5004, "TV4", "/health/ready", "Python / FastAPI", "booking.db · SQLite", "Đặt vé"),
      payment:      s("payment", "Payment", 5005, "TV5", "/api/payment", "Python / FastAPI", "payment.db · SQLite", "Thanh toán"),
      notification: s("notification", "Notification", 5006, "TV6", "/api/notify/logs", "Python / FastAPI", "notification.db · SQLite", "Thông báo")
    },
    paymentMethods: [{value: "BANK_TRANSFER", label: "QR chuyển khoản"}, {value: "VNPAY", label: "VNPAY Sandbox"}, {value: "CASH", label: "Tiền mặt tại quầy"}],
    // Trang đặt vé của khách: nếu đang đi qua Gateway thì trỏ thẳng về root Gateway
    clientBase: gw ? (gw.replace(/\/+$/, "") + "/") : ("http://" + host + ":8080")
  };
  if (gw) {
    var gwBase = gw.replace(/\/+$/, "");
    Object.keys(cfg.services).forEach(function (k) { cfg.services[k].base = gwBase; });
  }
  cfg.gatewayUrl = gw || "";
  return cfg;
})();
