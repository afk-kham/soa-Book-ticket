/**
 * Trang Quy chế rạp chiếu (#/regulations), Chính sách bảo mật (#/privacy) và Điều khoản sử dụng (#/terms).
 */
(function () {
  "use strict";

  window.SOA_PAGES = window.SOA_PAGES || {};

  var SECTIONS = [
    {
      id: "reg-general",
      icon: "bi-building-check",
      title: "1. Quy định chung & ứng xử trong rạp",
      html:
        "<p>Khán giả vui lòng giữ gìn trật tự, vệ sinh chung và tuân thủ hướng dẫn của nhân viên rạp trong suốt thời gian có mặt tại khu vực sảnh chờ và phòng chiếu.</p>" +
        "<ul>" +
        "<li>Chuyển điện thoại sang chế độ im lặng hoặc tắt nguồn trước khi vào phòng chiếu; hạn chế ánh sáng màn hình gây ảnh hưởng đến người xung quanh.</li>" +
        "<li>Không gác chân lên ghế phía trước, không nói chuyện lớn tiếng hoặc di chuyển qua lại khi phim đang chiếu.</li>" +
        "<li>Không mang vật nuôi, chất dễ cháy nổ, vũ khí hoặc các vật dụng gây nguy hiểm vào khu vực rạp.</li>" +
        "</ul>"
    },
    {
      id: "reg-age",
      icon: "bi-person-badge",
      title: "2. Phân loại độ tuổi khán giả",
      html:
        "<p>SOA Cinema áp dụng phân loại phim theo độ tuổi phù hợp với quy định hiện hành về phổ biến phim:</p>" +
        '<div class="row g-2 mb-3">' +
        '<div class="col-sm-6"><div class="reg-age-item"><span class="age-badge age-p">P</span><span>Phim phổ biến đến người xem ở mọi độ tuổi.</span></div></div>' +
        '<div class="col-sm-6"><div class="reg-age-item"><span class="age-badge age-k">K</span><span>Phim dành cho người xem dưới 13 tuổi khi có cha, mẹ hoặc người giám hộ đi kèm.</span></div></div>' +
        '<div class="col-sm-6"><div class="reg-age-item"><span class="age-badge age-t13">T13</span><span>Phim phổ biến đến người xem từ đủ 13 tuổi trở lên (13+).</span></div></div>' +
        '<div class="col-sm-6"><div class="reg-age-item"><span class="age-badge age-t16">T16</span><span>Phim phổ biến đến người xem từ đủ 16 tuổi trở lên (16+).</span></div></div>' +
        '<div class="col-sm-6"><div class="reg-age-item"><span class="age-badge age-t18">T18</span><span>Phim phổ biến đến người xem từ đủ 18 tuổi trở lên (18+).</span></div></div>' +
        '<div class="col-sm-6"><div class="reg-age-item"><span class="age-badge age-c">C</span><span>Phim không được phép phổ biến.</span></div></div>' +
        "</div>" +
        "<p class=\"mb-0\">Trên hệ thống đặt vé hiện hiển thị các nhãn <b>P, T13, T16, T18</b> tùy theo từng phim. Nhân viên soát vé có quyền đề nghị xuất trình giấy tờ tùy thân (CCCD, thẻ học sinh/sinh viên có ảnh) đối với các suất phim giới hạn độ tuổi.</p>"
    },
    {
      id: "reg-booking",
      icon: "bi-clock-history",
      title: "3. Đặt vé trực tuyến & giữ ghế (10 phút)",
      html:
        "<ul>" +
        "<li>Khán giả chọn phim, suất chiếu và tối đa <b>10 ghế</b> hợp lệ cho mỗi đơn đặt vé.</li>" +
        "<li>Sau khi bấm giữ ghế, hệ thống giữ chỗ trong tối đa <b>10 phút</b> (hiển thị đồng hồ đếm ngược trên màn hình thanh toán).</li>" +
        "<li>Nếu quá 10 phút mà đơn chưa được thanh toán thành công, hệ thống tự động hủy đơn và mở lại ghế cho khán giả khác.</li>" +
        "<li>Không thể đặt hoặc thanh toán cho suất chiếu đã bắt đầu.</li>" +
        "</ul>"
    },
    {
      id: "reg-payment",
      icon: "bi-credit-card-2-front",
      title: "4. Thanh toán & xác thực OTP",
      html:
        "<ul>" +
        "<li>Hệ thống hỗ trợ các phương thức thanh toán trực tuyến gồm: <b>Chuyển khoản ngân hàng (VietQR)</b>, <b>Ví MoMo</b> và <b>VNPAY-QR</b> (và giao dịch tiền mặt nếu có cấu hình tại quầy).</li>" +
        "<li>Khi tính năng xác thực OTP được bật, giao dịch thanh toán (trừ cổng VNPAY tự xác thực) yêu cầu nhập mã <b>OTP 6 chữ số</b> gửi về email đã đăng ký của chủ tài khoản.</li>" +
        "<li>Khán giả cần kiểm tra kỹ thông tin phim, rạp, phòng chiếu, suất chiếu và ghế trước khi xác nhận thanh toán.</li>" +
        "</ul>"
    },
    {
      id: "reg-ticket",
      icon: "bi-qr-code-scan",
      title: "5. Vé điện tử & soát vé bằng mã vạch",
      html:
        "<ul>" +
        "<li>Sau khi thanh toán thành công, hệ thống cấp <b>Vé điện tử</b> kèm mã đặt vé và mã vạch 1D để soát vé.</li>" +
        "<li>Khán giả có thể xuất trình vé trực tiếp trên màn hình điện thoại (mục <i>Vé của tôi</i>) hoặc bản in giấy tại cổng soát vé trước giờ chiếu.</li>" +
        "<li>Mỗi vé điện tử chỉ có giá trị sử dụng một lần cho đúng suất chiếu và số ghế ghi trên vé; vui lòng bảo mật mã vạch.</li>" +
        "</ul>"
    },
    {
      id: "reg-cancel",
      icon: "bi-arrow-repeat",
      title: "6. Đổi, hủy & hoàn vé",
      html:
        "<ul>" +
        "<li><b>Đơn đang chờ thanh toán:</b> Khán giả có thể chủ động hủy đơn ngay trong mục <i>Vé của tôi</i> hoặc tại trang thanh toán để nhả ghế.</li>" +
        "<li><b>Vé đã thanh toán thành công:</b> Hệ thống không hỗ trợ hủy, đổi suất hoặc hoàn tiền trực tuyến sau khi vé đã xuất.</li>" +
        "<li><b>Trường hợp bất khả kháng:</b> Nếu suất chiếu bị hủy hoặc thay đổi do lỗi kỹ thuật từ phía rạp, vui lòng liên hệ bộ phận hỗ trợ qua email hoặc tổng đài để được kiểm tra và xử lý thủ công.</li>" +
        "</ul>"
    },
    {
      id: "reg-late",
      icon: "bi-cup-straw",
      title: "7. Vào rạp muộn, đồ ăn & trẻ em",
      html:
        "<ul>" +
        "<li>Khán giả nên có mặt trước giờ chiếu ít nhất <b>10–15 phút</b> để hoàn tất soát vé và ổn định chỗ ngồi.</li>" +
        "<li>Không mang thức ăn, đồ uống có mùi nồng hoặc đồ uống có cồn từ bên ngoài vào phòng chiếu.</li>" +
        "<li>Trẻ em đi cùng người lớn cần được giám sát để đảm bảo an toàn và không làm gián đoạn trải nghiệm chung của phòng chiếu.</li>" +
        "</ul>"
    },
    {
      id: "reg-ban",
      icon: "bi-camera-video-off",
      title: "8. Hành vi bị cấm & tài sản cá nhân",
      html:
        "<ul>" +
        "<li>Nghiêm cấm quay phim, chụp ảnh màn hình chiếu, livestream hoặc ghi âm nội dung phim dưới mọi hình thức nhằm tôn trọng bản quyền tác phẩm.</li>" +
        "<li>Cấm hút thuốc lá (kể cả thuốc lá điện tử) trong toàn bộ khuôn viên rạp và phòng chiếu.</li>" +
        "<li>Khán giả tự bảo quản tư trang, ví tiền, điện thoại; rạp hỗ trợ lưu giữ đồ thất lạc tìm thấy tại quầy chăm sóc khách hàng trong khả năng cho phép.</li>" +
        "</ul>"
    },
    {
      id: "reg-support",
      icon: "bi-headset",
      title: "9. Liên hệ hỗ trợ khách hàng",
      html:
        "<p class=\"mb-2\">Mọi thắc mắc hoặc yêu cầu hỗ trợ về vé điện tử và quy chế rạp chiếu, vui lòng liên hệ:</p>" +
        "<ul class=\"mb-0\">" +
        "<li><b>Email hỗ trợ:</b> hotro@soacinema.vn</li>" +
        "<li><b>Tổng đài:</b> 1900 8888 (1.000đ/phút)</li>" +
        "<li><b>Thời gian làm việc:</b> 08:00 – 22:00 hàng ngày</li>" +
        "</ul>"
    }
  ];

  window.SOA_PAGES.regulations = function (ctx) {
    var tocHtml = SECTIONS.map(function (s, idx) {
      return '<a href="javascript:void(0)" class="reg-toc-link' + (idx === 0 ? " active" : "") + '" data-target="' + s.id + '">' +
        '<i class="bi ' + s.icon + ' me-2"></i><span>' + ctx.esc(s.title) + "</span></a>";
    }).join("");

    var desktopSectionsHtml = SECTIONS.map(function (s) {
      return '<article id="' + s.id + '" class="reg-card">' +
        '<h2 class="reg-card-title"><i class="bi ' + s.icon + ' text-warning me-2"></i>' + ctx.esc(s.title) + "</h2>" +
        '<div class="reg-card-body">' + s.html + "</div>" +
        "</article>";
    }).join("");

    var mobileAccordionHtml =
      '<div class="accordion reg-accordion d-lg-none" id="regAccordion">' +
      SECTIONS.map(function (s, idx) {
        var cid = "reg-acc-" + idx;
        return '<div class="accordion-item">' +
          '<h2 class="accordion-header">' +
          '<button class="accordion-button' + (idx === 0 ? "" : " collapsed") + '" type="button" data-bs-toggle="collapse" data-bs-target="#' + cid + '" aria-expanded="' + (idx === 0 ? "true" : "false") + '" aria-controls="' + cid + '">' +
          '<i class="bi ' + s.icon + ' text-warning me-2"></i>' + ctx.esc(s.title) +
          "</button></h2>" +
          '<div id="' + cid + '" class="accordion-collapse collapse' + (idx === 0 ? " show" : "") + '" data-bs-parent="#regAccordion">' +
          '<div class="accordion-body">' + s.html + "</div>" +
          "</div></div>";
      }).join("") +
      "</div>";

    ctx.show(
      '<div class="reg-page">' +
      ctx.back("#/", "Trang chủ") +
      '<header class="reg-hero mb-4">' +
      '<div class="d-flex flex-wrap justify-content-between align-items-start gap-3">' +
      '<div>' +
      '<span class="badge bg-warning-subtle text-warning mb-2 px-3 py-1 rounded-pill"><i class="bi bi-journal-text me-1"></i>Nội quy &amp; Hướng dẫn</span>' +
      '<h1 class="mb-1">Quy chế rạp chiếu SOA Cinema</h1>' +
      '<p class="text-secondary mb-0">Cập nhật lần cuối: 29/11/2026 · Quy chế có thể được cập nhật theo thông báo của rạp.</p>' +
      "</div>" +
      '<div class="d-flex gap-2 reg-actions">' +
      '<button type="button" class="btn btn-outline-light btn-sm px-3" id="regPrintBtn"><i class="bi bi-printer me-1"></i>In quy chế</button>' +
      "</div>" +
      "</div>" +
      "</header>" +
      '<div class="reg-layout">' +
      '<aside class="reg-sidebar d-none d-lg-block" aria-label="Mục lục quy chế">' +
      '<div class="reg-toc-box">' +
      '<div class="reg-toc-head">Mục lục</div>' +
      '<nav class="reg-toc-nav">' + tocHtml + "</nav>" +
      '<button type="button" class="btn btn-outline-warning btn-sm w-100 mt-3" id="regTopBtn"><i class="bi bi-arrow-up me-1"></i>Về đầu trang</button>' +
      "</div>" +
      "</aside>" +
      '<div class="reg-content">' +
      '<div class="d-none d-lg-flex flex-column gap-3 reg-desktop-list">' + desktopSectionsHtml + "</div>" +
      mobileAccordionHtml +
      '<div class="text-center mt-4 d-lg-none reg-actions">' +
      '<button type="button" class="btn btn-outline-warning btn-sm px-4" id="regTopMobileBtn"><i class="bi bi-arrow-up me-1"></i>Về đầu trang</button>' +
      "</div>" +
      "</div>" +
      "</div>" +
      "</div>"
    );

    var printBtn = ctx.$("#regPrintBtn");
    if (printBtn) printBtn.onclick = function () { window.print(); };

    function scrollTopSmooth() { window.scrollTo({ top: 0, behavior: "smooth" }); }
    var topBtn = ctx.$("#regTopBtn");
    var topMobileBtn = ctx.$("#regTopMobileBtn");
    if (topBtn) topBtn.onclick = scrollTopSmooth;
    if (topMobileBtn) topMobileBtn.onclick = scrollTopSmooth;

    var tocLinks = ctx.$$(".reg-toc-link");
    tocLinks.forEach(function (link) {
      link.onclick = function (ev) {
        ev.preventDefault();
        var targetId = link.getAttribute("data-target");
        var el = document.getElementById(targetId);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      };
    });

    if (typeof IntersectionObserver !== "undefined" && tocLinks.length) {
      var alive = ctx.current();
      var observer = new IntersectionObserver(function (entries) {
        if (!alive()) { observer.disconnect(); return; }
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            var id = entry.target.id;
            tocLinks.forEach(function (l) {
              l.classList.toggle("active", l.getAttribute("data-target") === id);
            });
          }
        });
      }, { rootMargin: "-20% 0px -65% 0px", threshold: 0.05 });

      SECTIONS.forEach(function (s) {
        var el = document.getElementById(s.id);
        if (el) observer.observe(el);
      });
    }
  };

  window.SOA_PAGES.privacy = function (ctx) {
    ctx.show(
      '<div class="reg-page">' +
      ctx.back("#/", "Trang chủ") +
      '<header class="reg-hero mb-4">' +
      '<span class="badge bg-info-subtle text-info mb-2 px-3 py-1 rounded-pill"><i class="bi bi-shield-lock me-1"></i>Bảo mật thông tin</span>' +
      '<h1 class="mb-1">Chính sách bảo mật</h1>' +
      '<p class="text-secondary mb-0">Cập nhật lần cuối: 29/11/2026</p>' +
      "</header>" +
      '<div class="d-flex flex-column gap-3">' +
      '<article class="reg-card"><h2 class="reg-card-title">1. Thông tin hệ thống thu thập</h2><div class="reg-card-body"><p>Khi bạn đăng ký và đặt vé tại SOA Cinema, hệ thống chỉ thu thập các thông tin cần thiết gồm: <b>tên đăng nhập</b>, <b>địa chỉ email</b> và <b>thông tin đơn đặt vé</b> (phim, suất chiếu, ghế ngồi, thời gian giao dịch).</p></div></article>' +
      '<article class="reg-card"><h2 class="reg-card-title">2. Mục đích sử dụng email &amp; dữ liệu thanh toán</h2><div class="reg-card-body"><ul><li>Địa chỉ email được sử dụng để gửi thông báo xác nhận đặt vé thành công và gửi mã xác thực <b>OTP</b> khi thực hiện thanh toán trực tuyến.</li><li>Đối với thanh toán, hệ thống chỉ lưu nhận dạng giao dịch, số tiền, phương thức và trạng thái thanh toán (không lưu mật khẩu ngân hàng hay thông tin thẻ nhạy cảm).</li></ul></div></article>' +
      '<article class="reg-card"><h2 class="reg-card-title">3. Cam kết bảo vệ dữ liệu</h2><div class="reg-card-body"><p class="mb-0">SOA Cinema không bán hoặc chia sẻ thông tin cá nhân của bạn cho bên thứ ba phục vụ mục đích quảng cáo. Mọi thắc mắc về tài khoản hoặc dữ liệu cá nhân vui lòng liên hệ <b>hotro@soacinema.vn</b>.</p></div></article>' +
      "</div></div>"
    );
  };

  window.SOA_PAGES.terms = function (ctx) {
    ctx.show(
      '<div class="reg-page">' +
      ctx.back("#/", "Trang chủ") +
      '<header class="reg-hero mb-4">' +
      '<span class="badge bg-primary-subtle text-primary mb-2 px-3 py-1 rounded-pill"><i class="bi bi-file-earmark-text me-1"></i>Điều khoản</span>' +
      '<h1 class="mb-1">Điều khoản sử dụng</h1>' +
      '<p class="text-secondary mb-0">Cập nhật lần cuối: 29/11/2026</p>' +
      "</header>" +
      '<div class="d-flex flex-column gap-3">' +
      '<article class="reg-card"><h2 class="reg-card-title">1. Tài khoản &amp; trách nhiệm người dùng</h2><div class="reg-card-body"><p>Người dùng tự chịu trách nhiệm bảo mật thông tin đăng nhập, email nhận OTP và mã vạch vé điện tử của mình. Không sử dụng hệ thống để đặt giữ ghế hàng loạt gây ảnh hưởng đến khán giả khác.</p></div></article>' +
      '<article class="reg-card"><h2 class="reg-card-title">2. Đặt vé, thanh toán &amp; hủy đơn</h2><div class="reg-card-body"><p>Mỗi đơn giữ ghế có hiệu lực <b>10 phút</b> trước khi tự động hủy nếu chưa thanh toán. Đơn chưa thanh toán có thể hủy trực tuyến; vé đã thanh toán thành công không hỗ trợ hủy hoặc hoàn trực tuyến (xem chi tiết tại <a href="#/regulations" class="text-warning">Quy chế rạp chiếu</a>).</p></div></article>' +
      '<article class="reg-card"><h2 class="reg-card-title">3. Cập nhật điều khoản</h2><div class="reg-card-body"><p class="mb-0">Điều khoản sử dụng có thể được cập nhật để phù hợp với vận hành thực tế của hệ thống. Khi cần hỗ trợ, vui lòng liên hệ <b>hotro@soacinema.vn</b> hoặc tổng đài <b>1900 8888</b> (08:00 – 22:00 hàng ngày).</p></div></article>' +
      "</div></div>"
    );
  };
})();
