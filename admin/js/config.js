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
  // API Gateway (tùy chọn): chỉ cho phép origin hiện tại hoặc localhost/127.0.0.1; ?gateway=off để tắt.
  var gw = (location.search.match(/[?&]gateway=([^&]+)/) || [])[1];
  try {
    if (gw === "off") sessionStorage.removeItem("soa.gateway");
    else if (gw) {
      var decGw = decodeURIComponent(gw);
      if (isAllowedGateway(decGw)) sessionStorage.setItem("soa.gateway", decGw);
    }
    var storedGw = sessionStorage.getItem("soa.gateway");
    gw = (storedGw && isAllowedGateway(storedGw)) ? storedGw : null;
  } catch (e) {
    var rawGw = gw && gw !== "off" ? decodeURIComponent(gw) : "";
    gw = (rawGw && isAllowedGateway(rawGw)) ? rawGw : null;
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
    // Trang đặt vé của khách (dùng để mở trang và lấy ảnh poster trong img/posters)
    clientBase: "http://" + host + ":8080"
  };
  if (gw) Object.keys(cfg.services).forEach(function (k) { cfg.services[k].base = gw.replace(/\/+$/, ""); });
  return cfg;
})();
