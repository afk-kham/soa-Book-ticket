/**
 * Trang Quy chế rạp chiếu (#/regulations), Chính sách bảo mật (#/privacy) và Điều khoản sử dụng (#/terms).
 */
(function () {
  "use strict";

  window.SOA_PAGES = window.SOA_PAGES || {};

  var REG_SECTIONS = [
    {
      id: "quy-dinh-chung",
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
      id: "phan-loai-do-tuoi",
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
      id: "dat-ve-giu-ghe",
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
      id: "thanh-toan-otp",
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
      id: "ve-dien-tu",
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
      id: "doi-huy-hoan-ve",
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
      id: "vao-rap-muon",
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
      id: "hanh-vi-bi-cam",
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
      id: "lien-he-ho-tro",
      icon: "bi-headset",
      title: "9. Liên hệ hỗ trợ khách hàng",
      html:
        "<p class=\"mb-2\">Mọi thắc mắc hoặc yêu cầu hỗ trợ về vé điện tử và quy chế rạp chiếu, vui lòng liên hệ:</p>" +
        "<ul class=\"mb-0\">" +
        '<li><b>Email hỗ trợ:</b> <a href="mailto:hotro@soacinema.vn" class="text-warning">hotro@soacinema.vn</a></li>' +
        '<li><b>Tổng đài:</b> <a href="tel:19008888" class="text-warning">1900 8888</a> (1.000đ/phút)</li>' +
        "<li><b>Thời gian làm việc:</b> 08:00 – 22:00 hàng ngày</li>" +
        "</ul>"
    }
  ];

  var PRIVACY_SECTIONS = [
    {
      id: "du-lieu-thu-thap",
      icon: "bi-database-check",
      title: "1. Thông tin hệ thống thu thập",
      html: "<p class=\"mb-0\">Khi bạn đăng ký và đặt vé tại SOA Cinema, hệ thống chỉ thu thập các thông tin cần thiết gồm: <b>tên đăng nhập</b>, <b>địa chỉ email</b> và <b>thông tin đơn đặt vé</b> (phim, suất chiếu, ghế ngồi, thời gian giao dịch).</p>"
    },
    {
      id: "muc-dich-su-dung",
      icon: "bi-envelope-check",
      title: "2. Mục đích sử dụng email & dữ liệu thanh toán",
      html: "<ul class=\"mb-0\"><li>Địa chỉ email được sử dụng để gửi thông báo xác nhận đặt vé thành công và gửi mã xác thực <b>OTP</b> khi thực hiện thanh toán trực tuyến.</li><li>Đối với thanh toán, hệ thống chỉ lưu nhận dạng giao dịch, số tiền, phương thức và trạng thái thanh toán (không lưu mật khẩu ngân hàng hay thông tin thẻ nhạy cảm).</li></ul>"
    },
    {
      id: "bao-ve-du-lieu",
      icon: "bi-shield-check",
      title: "3. Cam kết bảo vệ dữ liệu",
      html: '<p class="mb-0">SOA Cinema không bán hoặc chia sẻ thông tin cá nhân của bạn cho bên thứ ba phục vụ mục đích quảng cáo. Mọi thắc mắc vui lòng liên hệ <a href="mailto:hotro@soacinema.vn" class="text-warning">hotro@soacinema.vn</a>.</p>'
    }
  ];

  var TERMS_SECTIONS = [
    {
      id: "trach-nhiem-tai-khoan",
      icon: "bi-person-check",
      title: "1. Tài khoản & trách nhiệm người dùng",
      html: "<p class=\"mb-0\">Người dùng tự chịu trách nhiệm bảo mật thông tin đăng nhập, email nhận OTP và mã vạch vé điện tử của mình. Không sử dụng hệ thống để đặt giữ ghế hàng loạt gây ảnh hưởng đến khán giả khác.</p>"
    },
    {
      id: "dat-ve-thanh-toan",
      icon: "bi-ticket-detailed",
      title: "2. Đặt vé, thanh toán & hủy đơn",
      html: '<p class="mb-0">Mỗi đơn giữ ghế có hiệu lực <b>10 phút</b> trước khi tự động hủy nếu chưa thanh toán. Đơn chưa thanh toán có thể hủy trực tuyến; vé đã thanh toán thành công không hỗ trợ hủy hoặc hoàn trực tuyến (xem chi tiết tại <a href="#/regulations" class="text-warning">Quy chế rạp chiếu</a>).</p>'
    },
    {
      id: "cap-nhat-dieu-khoan",
      icon: "bi-arrow-clockwise",
      title: "3. Cập nhật điều khoản",
      html: '<p class="mb-0">Điều khoản sử dụng có thể được cập nhật để phù hợp với vận hành thực tế của hệ thống. Khi cần hỗ trợ, vui lòng liên hệ <a href="mailto:hotro@soacinema.vn" class="text-warning">hotro@soacinema.vn</a> hoặc tổng đài <a href="tel:19008888" class="text-warning">1900 8888</a> (08:00 – 22:00 hàng ngày).</p>'
    }
  ];

  function prefersReducedMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function renderTocPage(ctx, opts) {
    var alive = ctx.current();
    var sections = opts.sections;
    var baseRoute = opts.baseRoute;
    var initialSlug = opts.slug || sections[0].id;

    var tocLinksHtml = sections.map(function (s, idx) {
      var active = s.id === initialSlug || (!opts.slug && idx === 0);
      return '<button type="button" class="reg-toc-link' + (active ? " active" : "") + '" data-target="' + s.id + '"' +
        (active ? ' aria-current="location"' : "") + ">" +
        '<i class="bi ' + s.icon + ' mt-1"></i><span>' + ctx.esc(s.title) + "</span></button>";
    }).join("");

    var sectionsHtml = sections.map(function (s) {
      return '<article id="' + s.id + '" class="reg-card">' +
        '<h2 class="reg-card-title"><i class="bi ' + s.icon + ' text-warning me-2"></i>' + ctx.esc(s.title) + "</h2>" +
        '<div class="reg-card-body">' + s.html + "</div>" +
        "</article>";
    }).join("");

    var offcanvasId = "regMobileOffcanvas";
    var mobileLinksHtml = sections.map(function (s, idx) {
      var active = s.id === initialSlug || (!opts.slug && idx === 0);
      return '<button type="button" class="reg-toc-link' + (active ? " active" : "") + '" data-target="' + s.id + '" data-bs-dismiss="offcanvas"' +
        (active ? ' aria-current="location"' : "") + ">" +
        '<i class="bi ' + s.icon + ' mt-1"></i><span>' + ctx.esc(s.title) + "</span></button>";
    }).join("");

    ctx.show(
      '<div class="reg-page">' +
      ctx.back("#/", "Trang chủ") +
      '<header class="reg-hero mb-4">' +
      '<div class="d-flex flex-wrap justify-content-between align-items-start gap-3">' +
      '<div>' +
      '<span class="badge ' + opts.badgeCls + ' mb-2 px-3 py-1 rounded-pill"><i class="bi ' + opts.badgeIcon + ' me-1"></i>' + ctx.esc(opts.badgeText) + "</span>" +
      '<h1 class="mb-1">' + ctx.esc(opts.title) + "</h1>" +
      '<p class="text-secondary mb-0">' + ctx.esc(opts.subtitle) + "</p>" +
      "</div>" +
      (opts.printable ? '<div class="d-flex gap-2 reg-actions"><button type="button" class="btn btn-outline-light btn-sm px-3" id="regPrintBtn"><i class="bi bi-printer me-1"></i>In quy chế</button></div>' : "") +
      "</div>" +
      "</header>" +

      // Thanh mục lục gọn dính dưới navbar cho tablet & mobile
      '<div class="reg-mobile-bar d-lg-none" aria-label="Điều hướng mục lục nhanh">' +
      '<div class="reg-mobile-bar-inner">' +
      '<span class="reg-mobile-current" id="regMobileCurrent">' + ctx.esc(sections[0].title) + "</span>" +
      '<button type="button" class="btn btn-sm btn-outline-warning flex-shrink-0" data-bs-toggle="offcanvas" data-bs-target="#' + offcanvasId + '" aria-controls="' + offcanvasId + '">' +
      '<i class="bi bi-list-ul me-1"></i>Mục lục</button>' +
      "</div>" +
      '<div class="reg-progress-track" aria-hidden="true"><div class="reg-progress-bar" id="regProgressBar"></div></div>' +
      "</div>" +

      '<div class="reg-layout">' +
      '<aside class="reg-sidebar d-none d-lg-block" aria-label="Mục lục">' +
      '<div class="reg-toc-box" id="regTocBox">' +
      '<div class="reg-toc-head">Mục lục</div>' +
      '<nav class="reg-toc-nav">' + tocLinksHtml + "</nav>" +
      '<button type="button" class="btn btn-outline-warning btn-sm w-100 mt-3" id="regTopBtn"><i class="bi bi-arrow-up me-1"></i>Về đầu trang</button>' +
      "</div>" +
      "</aside>" +
      '<div class="reg-content">' +
      '<div class="d-flex flex-column gap-3 reg-desktop-list">' + sectionsHtml + "</div>" +
      "</div>" +
      "</div>" +

      // Offcanvas mục lục trên mobile/tablet
      '<div class="offcanvas offcanvas-bottom h-auto" tabindex="-1" id="' + offcanvasId + '" aria-labelledby="' + offcanvasId + 'Label">' +
      '<div class="offcanvas-header border-bottom border-secondary">' +
      '<h5 class="offcanvas-title fs-6" id="' + offcanvasId + 'Label"><i class="bi bi-list-ul text-warning me-2"></i>Mục lục</h5>' +
      '<button type="button" class="btn-close" data-bs-dismiss="offcanvas" aria-label="Đóng"></button>' +
      "</div>" +
      '<div class="offcanvas-body"><nav class="reg-toc-nav">' + mobileLinksHtml + "</nav></div>" +
      "</div>" +

      '<button type="button" class="btn btn-warning btn-sm reg-float-top" id="regFloatTopBtn" aria-label="Về đầu trang">' +
      '<i class="bi bi-arrow-up me-1"></i>Đầu trang</button>' +
      "</div>"
    );

    if (typeof ctx.syncNavHeight === "function") ctx.syncNavHeight();

    var printBtn = ctx.$("#regPrintBtn");
    if (printBtn) printBtn.onclick = function () { window.print(); };

    function scrollBehavior() { return prefersReducedMotion() ? "auto" : "smooth"; }
    function scrollTopSmooth() { window.scrollTo({ top: 0, behavior: scrollBehavior() }); }
    var topBtn = ctx.$("#regTopBtn");
    var floatTopBtn = ctx.$("#regFloatTopBtn");
    if (topBtn) topBtn.onclick = scrollTopSmooth;
    if (floatTopBtn) floatTopBtn.onclick = scrollTopSmooth;

    var allTocBtns = ctx.$$(".reg-toc-link");
    var mobileCurrentEl = ctx.$("#regMobileCurrent");
    var progressBarEl = ctx.$("#regProgressBar");
    var tocBoxEl = ctx.$("#regTocBox");

    function setActiveSection(id, updateUrl) {
      var matched = sections.filter(function (s) { return s.id === id; })[0];
      if (!matched) return;
      allTocBtns.forEach(function (btn) {
        var isCur = btn.getAttribute("data-target") === id;
        btn.classList.toggle("active", isCur);
        if (isCur) btn.setAttribute("aria-current", "location");
        else btn.removeAttribute("aria-current");
      });
      if (mobileCurrentEl) mobileCurrentEl.textContent = matched.title;
      if (tocBoxEl && tocBoxEl.scrollHeight > tocBoxEl.clientHeight) {
        var activeInside = tocBoxEl.querySelector('.reg-toc-link[data-target="' + id + '"]');
        if (activeInside) activeInside.scrollIntoView({ block: "nearest" });
      }
      if (updateUrl && window.history && window.history.replaceState) {
        window.history.replaceState(null, "", baseRoute + "/" + id);
      }
    }

    function jumpToSection(targetId, updateUrl) {
      var el = document.getElementById(targetId);
      if (!el) return;
      el.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
      setActiveSection(targetId, updateUrl);
    }

    allTocBtns.forEach(function (btn) {
      btn.onclick = function () {
        var tid = btn.getAttribute("data-target");
        jumpToSection(tid, true);
      };
    });

    if (opts.slug) {
      setTimeout(function () {
        if (alive()) jumpToSection(opts.slug, false);
      }, 60);
    }

    function updateProgressAndFloat() {
      if (!alive()) {
        window.removeEventListener("scroll", updateProgressAndFloat);
        return;
      }
      var maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      var pct = Math.min(100, Math.max(0, (window.scrollY / maxScroll) * 100));
      if (progressBarEl) progressBarEl.style.width = pct.toFixed(1) + "%";
      if (floatTopBtn) floatTopBtn.classList.toggle("visible", window.scrollY > 320);
    }
    window.addEventListener("scroll", updateProgressAndFloat, { passive: true });
    updateProgressAndFloat();

    if (typeof IntersectionObserver !== "undefined") {
      var observer = new IntersectionObserver(function (entries) {
        if (!alive()) { observer.disconnect(); return; }
        entries.forEach(function (entry) {
          if (entry.isIntersecting) setActiveSection(entry.target.id, false);
        });
      }, { rootMargin: "-20% 0px -65% 0px", threshold: 0.05 });

      sections.forEach(function (s) {
        var el = document.getElementById(s.id);
        if (el) observer.observe(el);
      });
    }
  }

  window.SOA_PAGES.regulations = function (ctx, slug) {
    renderTocPage(ctx, {
      sections: REG_SECTIONS,
      baseRoute: "#/regulations",
      slug: slug,
      badgeCls: "bg-warning-subtle text-warning",
      badgeIcon: "bi-journal-text",
      badgeText: "Nội quy & Hướng dẫn",
      title: "Quy chế rạp chiếu SOA Cinema",
      subtitle: "Cập nhật lần cuối: 29/11/2026 · Quy chế có thể được cập nhật theo thông báo của rạp.",
      printable: true
    });
  };

  window.SOA_PAGES.privacy = function (ctx, slug) {
    renderTocPage(ctx, {
      sections: PRIVACY_SECTIONS,
      baseRoute: "#/privacy",
      slug: slug,
      badgeCls: "bg-info-subtle text-info",
      badgeIcon: "bi-shield-lock",
      badgeText: "Bảo mật thông tin",
      title: "Chính sách bảo mật",
      subtitle: "Cập nhật lần cuối: 29/11/2026",
      printable: false
    });
  };

  window.SOA_PAGES.terms = function (ctx, slug) {
    renderTocPage(ctx, {
      sections: TERMS_SECTIONS,
      baseRoute: "#/terms",
      slug: slug,
      badgeCls: "bg-primary-subtle text-primary",
      badgeIcon: "bi-file-earmark-text",
      badgeText: "Điều khoản",
      title: "Điều khoản sử dụng",
      subtitle: "Cập nhật lần cuối: 29/11/2026",
      printable: false
    });
  };
})();
