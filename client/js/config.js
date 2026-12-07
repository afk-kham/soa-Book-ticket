// Client gọi Movie, Showtime, User, Booking. Việc thanh toán/thông báo do Booking điều phối; riêng VNPAY Sandbox cần Client gọi Payment để lấy URL thanh toán.
(function () {
  var host = location.hostname || "localhost";
  window.API = { movie: "http://" + host + ":5001", showtime: "http://" + host + ":5002", user: "http://" + host + ":5003", booking: "http://" + host + ":5004", payment: "http://" + host + ":5005" };
  function isAllowedGateway(url) {
    try {
      var u = new URL(url, location.origin);
      if (u.origin === location.origin) return true;
      return u.protocol === "http:" && (u.hostname === "localhost" || u.hostname === "127.0.0.1");
    } catch (e) { return false; }
  }
  function isAllowedPublicUrl(url) {
    try {
      var u = new URL(url, location.origin);
      if (u.protocol === "https:") return true;
      return u.protocol === "http:" && (u.hostname === "localhost" || u.hostname === "127.0.0.1");
    } catch (e) { return false; }
  }
  // M5: Phân biệt môi trường dev cục bộ (cổng 8080/8081) với production/Gateway.
  // Ngoài local dev (HTTPS, domain/IP khác, Gateway :8000, hoặc window.SOA_ENV === "production"), bắt buộc đi qua Gateway origin, không hard-code :5001..:5006.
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
  if (gw) {
    var gwBase = gw.replace(/\/+$/, "");
    Object.keys(window.API).forEach(function (k) { window.API[k] = gwBase; });
  } else {
    window.API = { movie: "http://" + host + ":5001", showtime: "http://" + host + ":5002", user: "http://" + host + ":5003", booking: "http://" + host + ":5004", payment: "http://" + host + ":5005" };
  }
  window.GATEWAY_URL = gw || "";
  // Sơ đồ phòng chiếu dùng chung cho mọi phòng (Showtime chưa lưu kích thước phòng). Ghế dạng <hàng><số>: A1..F10.
  window.SEAT_MAP = { rows: "ABCDEF", cols: 10, aisleAfter: [5], maxSeats: 10 };
  // Ảnh poster: trường "poster" của phim là URL, hoặc tên file trong thư mục này (thiếu .jpg/.png thì thử bản .svg cùng tên).
  window.POSTER_DIR = "img/posters/";
  window.PAYMENT_METHODS = [
    { value: "BANK_TRANSFER", label: "QR chuyển khoản (OTP)", hint: "Quét mã QR hoặc xác nhận thanh toán kèm mã OTP gửi qua email", logo: "QR" },
    { value: "VNPAY", label: "VNPAY Sandbox", hint: "Thanh toán thử qua cổng VNPAY Sandbox bằng thẻ/tài khoản demo", logo: "VNPAY" }
  ];
  // Tài khoản nhận chuyển khoản mẫu dùng cho chế độ thử nghiệm đồ án.
  window.BANK_ACCOUNT = { bin: "970436", bank: "Vietcombank", account: "0000000000", holder: "CONG TY SOA CINEMA" };
  // true: môi trường thử nghiệm — chưa nối cổng thanh toán thật, người dùng bấm "Tôi đã thanh toán" để mô phỏng xác nhận.
  window.PAYMENT_SANDBOX = true;
  // URL công khai dùng để tạo mã QR mở trang xác nhận thanh toán (không hardcode domain ngrok; mặc định location.origin, ghi đè qua ?publicUrl= hoặc window.SOA_PUBLIC_URL)
  var DEFAULT_SANDBOX_URL = (typeof window.SOA_PUBLIC_URL === "string" && isAllowedPublicUrl(window.SOA_PUBLIC_URL)) ? window.SOA_PUBLIC_URL.replace(/\/+$/, "") : "";
  var pubParam = (location.search.match(/[?&](?:publicUrl|sandbox)=([^&]+)/) || [])[1];
  var pubStored = "";
  try {
    if (pubParam === "off") {
      localStorage.removeItem("soa.publicUrl");
      localStorage.removeItem("soa.sandboxUrl");
    } else if (pubParam) {
      var decodedPub = decodeURIComponent(pubParam).replace(/\/+$/, "");
      if (isAllowedPublicUrl(decodedPub)) {
        localStorage.setItem("soa.publicUrl", decodedPub);
        localStorage.setItem("soa.sandboxUrl", decodedPub);
      }
    }
    var storedPub = localStorage.getItem("soa.publicUrl") || localStorage.getItem("soa.sandboxUrl") || "";
    pubStored = (storedPub && isAllowedPublicUrl(storedPub)) ? storedPub : "";
  } catch (e) {
    var rawPub = (pubParam && pubParam !== "off") ? decodeURIComponent(pubParam).replace(/\/+$/, "") : "";
    pubStored = (rawPub && isAllowedPublicUrl(rawPub)) ? rawPub : "";
  }
  var isLocalOrigin = host === "localhost" || host === "127.0.0.1";
  window.PUBLIC_BASE_URL = (!isLocalOrigin || location.protocol === "https:") ? location.origin : (pubStored || DEFAULT_SANDBOX_URL || location.origin);
  window.SANDBOX_BASE_URL = window.PUBLIC_BASE_URL;

  // Cấu hình OTP ở client (luôn bật theo chính sách bảo mật)
  window.OTP_REQUIRED = true;
})();
