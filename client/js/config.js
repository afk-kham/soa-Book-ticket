// Client gọi Movie, Showtime, User, Booking. Việc thanh toán/thông báo do Booking điều phối; riêng VNPAY Sandbox cần Client gọi Payment để lấy URL thanh toán.
(function () {
  var host = location.hostname || "localhost";
  window.API = { movie: "http://" + host + ":5001", showtime: "http://" + host + ":5002", user: "http://" + host + ":5003", booking: "http://" + host + ":5004", payment: "http://" + host + ":5005" };
  // API Gateway (tùy chọn): mở trang với ?gateway=http://localhost:8000 để mọi lời gọi đi qua MỘT địa chỉ (?gateway=off để tắt).
  // Khi truy cập qua ngrok / HTTPS / tên miền công khai / cổng Gateway (:8000), tự động dùng chính origin hiện tại làm Gateway.
  var gwParam = (location.search.match(/[?&]gateway=([^&]+)/) || [])[1];
  var isRemoteHost = (location.protocol === "https:" || (host !== "localhost" && host !== "127.0.0.1")) && location.port !== "8080";
  var gw = null;
  try {
    if (gwParam === "off") sessionStorage.removeItem("soa.gateway");
    else if (gwParam) sessionStorage.setItem("soa.gateway", decodeURIComponent(gwParam));
    gw = gwParam === "off" ? null : (sessionStorage.getItem("soa.gateway") || (isRemoteHost || location.port === "8000" ? location.origin : null));
  } catch (e) { gw = gwParam === "off" ? null : (gwParam ? decodeURIComponent(gwParam) : (isRemoteHost || location.port === "8000" ? location.origin : null)); }
  if (gw) Object.keys(window.API).forEach(function (k) { window.API[k] = gw.replace(/\/+$/, ""); });
  window.GATEWAY_URL = gw || "";
  // Sơ đồ phòng chiếu dùng chung cho mọi phòng (Showtime chưa lưu kích thước phòng). Ghế dạng <hàng><số>: A1..F10.
  window.SEAT_MAP = { rows: "ABCDEF", cols: 10, aisleAfter: [5], maxSeats: 10 };
  // Ảnh poster: trường "poster" của phim là URL, hoặc tên file trong thư mục này (thiếu .jpg/.png thì thử bản .svg cùng tên).
  window.POSTER_DIR = "img/posters/";
  window.PAYMENT_METHODS = [
    { value: "BANK_TRANSFER", label: "Thanh toán qua QR", hint: "Quét một mã QR duy nhất bằng ứng dụng ngân hàng (VietQR) hoặc ví MoMo, VNPAY-QR", logo: "QR" }
  ];
  // Tài khoản nhận chuyển khoản (mã VietQR sinh từ đây). ĐÂY LÀ TÀI KHOẢN MẪU — thay bằng tài khoản thật của rạp khi triển khai.
  // bin: mã ngân hàng theo NAPAS (970436 = Vietcombank, 970422 = MB, 970407 = Techcombank, 970415 = VietinBank...).
  window.BANK_ACCOUNT = { bin: "970436", bank: "Vietcombank", account: "0000000000", holder: "CONG TY SOA CINEMA" };
  // true: môi trường thử nghiệm — chưa nối cổng thanh toán thật, người dùng bấm "Tôi đã thanh toán" để mô phỏng xác nhận.
  window.PAYMENT_SANDBOX = true;
  // URL công khai dùng để tạo mã QR mở trang xác nhận thanh toán trên điện thoại
  var DEFAULT_SANDBOX_URL = "https://conch-task-produce.ngrok-free.dev";
  var pubParam = (location.search.match(/[?&](?:publicUrl|sandbox)=([^&]+)/) || [])[1];
  var pubStored = "";
  try {
    if (pubParam === "off") {
      localStorage.removeItem("soa.publicUrl");
      localStorage.removeItem("soa.sandboxUrl");
    } else if (pubParam) {
      var decodedPub = decodeURIComponent(pubParam).replace(/\/+$/, "");
      localStorage.setItem("soa.publicUrl", decodedPub);
      localStorage.setItem("soa.sandboxUrl", decodedPub);
    }
    pubStored = localStorage.getItem("soa.publicUrl") || localStorage.getItem("soa.sandboxUrl") || "";
  } catch (e) {
    pubStored = (pubParam && pubParam !== "off") ? decodeURIComponent(pubParam).replace(/\/+$/, "") : "";
  }
  window.PUBLIC_BASE_URL = (isRemoteHost || location.port === "8000") ? location.origin : (pubStored || DEFAULT_SANDBOX_URL || location.origin);
  window.SANDBOX_BASE_URL = window.PUBLIC_BASE_URL;

  // Cấu hình OTP ở client (mặc định bật theo docker-compose/run-service; ?otp=0 để tắt khi thử nghiệm không OTP)
  var otpParam = (location.search.match(/[?&]otp=([^&]+)/) || [])[1];
  window.OTP_REQUIRED = otpParam ? (otpParam !== "0" && otpParam !== "false") : true;

  // Hỗ trợ phiên người dùng thử nghiệm khi kiểm thử giao diện tự động (?demo=1)
  if (!sessionStorage.getItem("soa.user") && (location.search.indexOf("demo=1") >= 0 || location.hash.indexOf("demo=1") >= 0)) {
    sessionStorage.setItem("soa.user", JSON.stringify({ id: 2, username: "user1", role: "USER", token: "demo" }));
  }
})();
