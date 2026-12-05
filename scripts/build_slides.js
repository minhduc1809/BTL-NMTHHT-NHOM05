/**
 * Build 18-slide Defense Presentation Deck for Topic 06 — Group 05 (G6-01).
 *
 * Usage:
 *   $env:NODE_PATH = "...\scratch\slide_gen\node_modules"
 *   $env:SLIDE_ASSETS_DIR = "...\scratch\slide_gen\assets"
 *   node scripts/build_slides.js
 */

"use strict";

const fs = require("fs");
const path = require("path");
const PptxGenJS = require("pptxgenjs");

const REPO_ROOT = path.resolve(__dirname, "..");
const CHARTS_DIR = path.join(REPO_ROOT, "docs", "evidence", "charts");
const LOGO_PTIT = path.join(REPO_ROOT, "docs", "report", "assets", "logo_ptit.png");
const ASSETS_DIR = process.env.SLIDE_ASSETS_DIR || path.join(REPO_ROOT, "docs", "slides", "assets");
const OUT_DIR = path.join(REPO_ROOT, "docs", "slides");
const OUT_PPTX = path.join(OUT_DIR, "Slide_Bao_Ve_Nhom05_ChuDe06.pptx");

// Systems Engineering Blueprint Palette (NO leading '#' for PptxGenJS)
const C = {
  NAVY: "0F172A",
  NAVY_MID: "1E293B",
  SLATE_BG: "F8FAFC",
  WHITE: "FFFFFF",
  BORDER: "CBD5E1",
  BORDER_LIGHT: "E2E8F0",
  TEXT: "0F172A",
  MUTED: "475569",
  LIGHT_MUTED: "94A3B8",
  BLUE: "2563EB",
  BLUE_SOFT: "EFF6FF",
  AMBER: "D97706",
  AMBER_SOFT: "FFFBEB",
  GREEN: "059669",
  GREEN_SOFT: "ECFDF5",
  RED: "DC2626",
  RED_SOFT: "FEF2F2",
  CYAN: "0891B2",
};

const FONT = "Arial";

function makeShadow() {
  return {
    type: "outer",
    color: "0F172A",
    blur: 6,
    offset: 2,
    angle: 135,
    opacity: 0.08,
  };
}

function assetPath(filename) {
  const p = path.join(ASSETS_DIR, filename);
  if (!fs.existsSync(p)) {
    throw new Error(`Missing slide asset: ${p}`);
  }
  return p;
}

function chartPath(filename) {
  const p = path.join(CHARTS_DIR, filename);
  if (!fs.existsSync(p)) {
    throw new Error(`Missing chart image: ${p}`);
  }
  return p;
}

function addHeader(slide, kicker, title, slideNo, speaker) {
  slide.background = { color: C.SLATE_BG };
  slide.addText(kicker.toUpperCase(), {
    x: 0.55,
    y: 0.28,
    w: 9.5,
    h: 0.28,
    fontFace: FONT,
    fontSize: 10,
    bold: true,
    color: C.BLUE,
    margin: 0,
  });
  slide.addText(title, {
    x: 0.55,
    y: 0.54,
    w: 11.2,
    h: 0.52,
    fontFace: FONT,
    fontSize: 22,
    bold: true,
    color: C.TEXT,
    margin: 0,
  });
  // Speaker badge top-right
  slide.addShape("rect", {
    x: 11.45,
    y: 0.32,
    w: 1.35,
    h: 0.34,
    fill: { color: C.BLUE_SOFT },
    line: { color: C.BLUE, width: 0.75 },
  });
  slide.addText(speaker, {
    x: 11.45,
    y: 0.32,
    w: 1.35,
    h: 0.34,
    fontFace: FONT,
    fontSize: 9.5,
    bold: true,
    color: C.BLUE,
    align: "center",
    valign: "middle",
    margin: 0,
  });
  // Subtle footer
  slide.addText(
    "PTIT · Nhập môn Tích hợp Hệ thống · Nhóm 05 · Chủ đề 06 (Sync REST vs Async RabbitMQ)",
    {
      x: 0.55,
      y: 7.12,
      w: 10.2,
      h: 0.25,
      fontFace: FONT,
      fontSize: 9,
      color: C.LIGHT_MUTED,
      margin: 0,
    }
  );
  slide.addText(`${slideNo} / 18`, {
    x: 11.8,
    y: 7.12,
    w: 1.0,
    h: 0.25,
    fontFace: FONT,
    fontSize: 9.5,
    bold: true,
    color: C.MUTED,
    align: "right",
    margin: 0,
  });
}

function addCard(slide, x, y, w, h, opts = {}) {
  slide.addShape("rect", {
    x,
    y,
    w,
    h,
    fill: { color: opts.fill || C.WHITE },
    line: { color: opts.line || C.BORDER_LIGHT, width: opts.lineWidth || 1 },
    shadow: makeShadow(),
  });
  if (opts.accentColor) {
    slide.addShape("rect", {
      x,
      y,
      w: 0.08,
      h,
      fill: { color: opts.accentColor },
      line: { color: opts.accentColor, width: 0 },
    });
  }
}

function addKpiBox(slide, x, y, w, h, value, label, sub, accentColor) {
  addCard(slide, x, y, w, h, { accentColor });
  slide.addText(value, {
    x: x + 0.22,
    y: y + 0.16,
    w: w - 0.34,
    h: 0.52,
    fontFace: FONT,
    fontSize: 26,
    bold: true,
    color: accentColor,
    margin: 0,
  });
  slide.addText(label, {
    x: x + 0.22,
    y: y + 0.72,
    w: w - 0.34,
    h: 0.3,
    fontFace: FONT,
    fontSize: 11.5,
    bold: true,
    color: C.TEXT,
    margin: 0,
  });
  if (sub) {
    slide.addText(sub, {
      x: x + 0.22,
      y: y + 1.02,
      w: w - 0.34,
      h: 0.44,
      fontFace: FONT,
      fontSize: 9.5,
      color: C.MUTED,
      margin: 0,
    });
  }
}

function bulletItems(items, fontSize = 12.5, color = C.TEXT) {
  return items.map((item) => {
    if (typeof item === "string") {
      return {
        text: item,
        options: {
          bullet: true,
          fontFace: FONT,
          fontSize,
          color,
          paraSpaceAfter: 6,
        },
      };
    }
    return {
      text: item.text,
      options: {
        bullet: true,
        fontFace: FONT,
        fontSize: item.fontSize || fontSize,
        bold: Boolean(item.bold),
        color: item.color || color,
        paraSpaceAfter: item.spaceAfter ?? 6,
      },
    };
  });
}

function styledTable(slide, rows, opts) {
  const formatted = rows.map((row, rIdx) =>
    row.map((cell) => {
      const isObj = typeof cell === "object" && cell !== null;
      const text = isObj ? cell.text : String(cell);
      const base =
        rIdx === 0
          ? {
              fill: { color: C.NAVY },
              color: C.WHITE,
              bold: true,
              fontSize: opts.headerFontSize || 10.5,
              align: "center",
            }
          : {
              fill: { color: rIdx % 2 === 1 ? C.WHITE : "F1F5F9" },
              color: C.TEXT,
              bold: false,
              fontSize: opts.fontSize || 10,
              align: "left",
            };
      return {
        text,
        options: {
          fontFace: FONT,
          valign: "middle",
          margin: [4, 6, 4, 6],
          ...base,
          ...(isObj ? cell.options : {}),
        },
      };
    })
  );
  slide.addTable(formatted, {
    x: opts.x,
    y: opts.y,
    w: opts.w,
    colW: opts.colW,
    border: { type: "solid", color: C.BORDER, pt: 0.6 },
    autoPage: false,
  });
}

function buildDeck() {
  const pptx = new PptxGenJS();
  pptx.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
  pptx.author = "Nhóm 05 — PTIT";
  pptx.company = "Học viện Công nghệ Bưu chính Viễn thông (PTIT)";
  pptx.subject = "Nhập môn Tích hợp Hệ thống — Chủ đề 06";
  pptx.title = "So sánh tích hợp Đồng bộ (REST API) và Bất đồng bộ (RabbitMQ) thông qua Middleware";

  // =========================================================================
  // SLIDE 1: DARK COVER WITH PTIT LOGO
  // =========================================================================
  {
    const s = pptx.addSlide();
    s.background = { color: C.NAVY };

    // Left vertical accent stripe
    s.addShape("rect", {
      x: 0,
      y: 0,
      w: 0.22,
      h: 7.5,
      fill: { color: C.BLUE },
      line: { color: C.BLUE, width: 0 },
    });

    // PTIT Logo in clean white framed badge top-right (preserves 4.11:5.21 aspect ratio)
    if (fs.existsSync(LOGO_PTIT)) {
      s.addShape("rect", {
        x: 11.35,
        y: 0.42,
        w: 1.42,
        h: 1.72,
        fill: { color: C.WHITE },
        line: { color: C.BORDER, width: 1 },
      });
      s.addImage({
        path: LOGO_PTIT,
        x: 11.48,
        y: 0.52,
        w: 1.16,
        h: 1.48,
      });
    }

    s.addText("HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG · VIỆN KHKT BƯU ĐIỆN", {
      x: 0.8,
      y: 0.62,
      w: 9.8,
      h: 0.32,
      fontFace: FONT,
      fontSize: 11.5,
      bold: true,
      color: "93C5FD",
      margin: 0,
    });
    s.addText("BÁO CÁO BÀI TẬP LỚN · NHẬP MÔN TÍCH HỢP HỆ THỐNG", {
      x: 0.8,
      y: 0.96,
      w: 9.8,
      h: 0.3,
      fontFace: FONT,
      fontSize: 11,
      color: C.LIGHT_MUTED,
      margin: 0,
    });

    // Topic pill
    s.addShape("rect", {
      x: 0.8,
      y: 1.55,
      w: 1.85,
      h: 0.4,
      fill: { color: C.AMBER },
      line: { color: C.AMBER, width: 0 },
    });
    s.addText("CHỦ ĐỀ 06", {
      x: 0.8,
      y: 1.55,
      w: 1.85,
      h: 0.4,
      fontFace: FONT,
      fontSize: 12,
      bold: true,
      color: C.WHITE,
      align: "center",
      valign: "middle",
      margin: 0,
    });

    s.addText(
      "SO SÁNH TÍCH HỢP ĐỒNG BỘ (REST API)\nVÀ BẤT ĐỒNG BỘ (RABBITMQ)\nTHÔNG QUA MIDDLEWARE",
      {
        x: 0.8,
        y: 2.15,
        w: 10.6,
        h: 2.15,
        fontFace: FONT,
        fontSize: 31,
        bold: true,
        color: C.WHITE,
        lineSpacingMultiple: 1.15,
        margin: 0,
      }
    );

    s.addText(
      "Bài toán thực nghiệm: Truyền yêu cầu tạo khoản học phí từ phân hệ Đào tạo (Academic)\nsang phân hệ Tài chính (Finance) trên kiến trúc 6 Docker Containers",
      {
        x: 0.8,
        y: 4.35,
        w: 10.8,
        h: 0.72,
        fontFace: FONT,
        fontSize: 14,
        italic: true,
        color: "CBD5E1",
        margin: 0,
      }
    );

    // Bottom metrics strip (3 boxes)
    const strip = [
      { k: "6 CONTAINERS · 8 KỊCH BẢN", v: "549 giao dịch định lượng truy vết 1–1 bằng request_id" },
      { k: "42/42 PYTEST · 15/15 CHK", v: "18/18 Smoke Test · 39 offline + 3 Live E2E PASS" },
      { k: "NHÓM 05 THỰC HIỆN", v: "Vũ Thị Diệu Linh (B24DCCC181) · Đoàn Vũ Phúc (B24DCCC226) · Trần Lê Minh Đức (B24DCCC073)" },
    ];
    strip.forEach((item, i) => {
      const bx = 0.8 + i * 4.02;
      s.addShape("rect", {
        x: bx,
        y: 5.55,
        w: 3.82,
        h: 1.18,
        fill: { color: C.NAVY_MID },
        line: { color: "334155", width: 1 },
      });
      s.addText(item.k, {
        x: bx + 0.18,
        y: 5.7,
        w: 3.46,
        h: 0.3,
        fontFace: FONT,
        fontSize: 10,
        bold: true,
        color: "60A5FA",
        margin: 0,
      });
      s.addText(item.v, {
        x: bx + 0.18,
        y: 6.02,
        w: 3.46,
        h: 0.58,
        fontFace: FONT,
        fontSize: 10,
        color: "E2E8F0",
        margin: 0,
      });
    });

    s.addNotes(
      "Đức mở đầu (30s): Kính chào thầy/cô. Nhóm 05 xin trình bày Chủ đề 06 — So sánh tích hợp Đồng bộ (REST API) và Bất đồng bộ (RabbitMQ) thông qua bài toán Academic sang Finance trên 6 Docker containers với 8 kịch bản, 549 giao dịch thực nghiệm và 42/42 bài kiểm thử tự động PASS."
    );
  }

  // =========================================================================
  // SLIDE 2: BÀI TOÁN THỰC TẾ & ĐỘNG LỰC NGHIÊN CỨU
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 1 · Đặt vấn đề", "Bài toán thực tế: Đăng ký tín chỉ (Academic) → Tính học phí (Finance)", 2, "Đức");

    addCard(s, 0.55, 1.3, 6.05, 5.45, { accentColor: C.RED });
    s.addText("Điểm nghẽn khi tích hợp điểm–điểm (REST trực tiếp)", {
      x: 0.82,
      y: 1.5,
      w: 5.5,
      h: 0.4,
      fontFace: FONT,
      fontSize: 15,
      bold: true,
      color: C.RED,
      margin: 0,
    });
    s.addText(
      bulletItems([
        "Ghép nối chặt theo thời gian (Temporal Coupling): Academic giữ kết nối chờ Finance xử lý xong mới phản hồi sinh viên.",
        "Đột biến tải ngày mở đăng ký (Burst Traffic): Hàng trăm yêu cầu dồn vào cùng giây làm cạn luồng và kéo dài thời gian phản hồi.",
        "Lỗi dây chuyền (Cascading Failure): Khi Finance bảo trì hoặc nghẽn CSDL, toàn bộ yêu cầu đăng ký đồng bộ thất bại 100%.",
        "Retry ngắn hạn không cứu được sự cố kéo dài: Thử lại 2 lần cách nhau 150 ms vẫn rơi vào đúng cửa sổ dịch vụ đang sập.",
      ]),
      { x: 0.82, y: 2.05, w: 5.5, h: 4.4 }
    );

    addCard(s, 6.8, 1.3, 5.98, 5.45, { accentColor: C.GREEN });
    s.addText("Mục tiêu thực nghiệm khách quan của Nhóm 05", {
      x: 7.08,
      y: 1.5,
      w: 5.45,
      h: 0.4,
      fontFace: FONT,
      fontSize: 15,
      bold: true,
      color: C.GREEN,
      margin: 0,
    });
    s.addText(
      bulletItems([
        "Đo đạc đối chứng cùng 1 payload, cùng 1 hạ tầng 6 container và cùng 1 hàm nghiệp vụ Finance giữa REST Sync và RabbitMQ Async.",
        "Tách bạch 4 chỉ số độ trễ chuẩn UTC: API Response Time, Queue Wait Time, Processing Time và End-to-End Latency.",
        "Kiểm chứng đủ mặt mạnh lẫn đánh đổi của MOM: At-least-once gây trùng hóa đơn nếu thiếu Idempotency, Poison Message và RabbitMQ SPOF.",
        "Rút ra Ma trận quyết định kiến trúc thực chiến cho kỹ sư tích hợp.",
      ]),
      { x: 7.08, y: 2.05, w: 5.45, h: 4.4 }
    );

    s.addNotes(
      "Đức trình bày (45s): Đặt vấn đề từ bài toán thực tế tại trường đại học khi mở cổng đăng ký tín chỉ. Nhấn mạnh nhóm không thiên vị Async mà đo đạc đối chứng cả điểm mạnh lẫn cái giá phải trả như trùng hóa đơn hay SPOF ở Broker."
    );
  }

  // =========================================================================
  // SLIDE 3: CƠ SỞ LÝ THUYẾT — SYNC REST VS ASYNC MOM
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 1 · Cơ sở lý thuyết", "So sánh bản chất: Đồng bộ (REST/HTTP) và Bất đồng bộ (RabbitMQ/AMQP)", 3, "Đức");

    styledTable(
      s,
      [
        ["Tiêu chí kiến trúc", "Tích hợp Đồng bộ (REST API)", "Tích hợp Bất đồng bộ (RabbitMQ MOM)"],
        ["Ghép nối thời gian", "Chặt (Temporal Coupling) — 2 bên phải sống đồng thời", "Lỏng (Decoupled) — Broker lưu đệm trên đĩa"],
        ["Trải nghiệm API", "Client chờ trọn quá trình xử lý (200 OK)", "Phản hồi tức thời sau Publisher Confirm (202 Accepted)"],
        ["Điều tiết đột biến tải", "Dồn thẳng vào Finance, dễ quá tải / timeout", "Queue hấp thụ tải đỉnh (Load Leveling)"],
        ["Mô hình nhất quán", "Nhất quán tức thời (Immediate Consistency)", "Nhất quán cuối cùng (Eventual Consistency)"],
        ["Ngữ nghĩa giao tin", "At-most-once / Retry ở client", "At-least-once — BẮT BUỘC có Idempotent Consumer"],
        ["Độ phức tạp vận hành", "Thấp, dễ truy vết bằng HTTP status", "Cao hơn: cần Broker HA, DLQ, giám sát hàng đợi"],
      ],
      {
        x: 0.55,
        y: 1.3,
        w: 12.23,
        colW: [2.8, 4.71, 4.72],
        fontSize: 11,
        headerFontSize: 11.5,
      }
    );

    addCard(s, 0.55, 5.62, 12.23, 1.2, { fill: C.BLUE_SOFT, line: C.BLUE });
    s.addText(
      "Nguyên lý cốt lõi (Hohpe & Woolf / Richardson): Không có mô hình nào 'tốt hơn tuyệt đối'. REST tối ưu cho truy vấn cần kết quả tức thời và độ phức tạp thấp; MOM tối ưu cho tác vụ nền có đột biến tải và yêu cầu chịu lỗi cao.",
      {
        x: 0.8,
        y: 5.76,
        w: 11.75,
        h: 0.9,
        fontFace: FONT,
        fontSize: 12,
        bold: true,
        color: C.NAVY,
        valign: "middle",
        margin: 0,
      }
    );

    s.addNotes(
      "Đức trình bày (45s): Tóm tắt nhanh 6 trục lý thuyết khác biệt giữa REST và MOM để làm nền tảng cho kiến trúc 6 container mà Linh sẽ giới thiệu ở Slide tiếp theo."
    );
  }

  // =========================================================================
  // SLIDE 4: KIẾN TRÚC TỔNG THỂ 6 DOCKER CONTAINERS
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 2 · Thiết kế hệ thống", "Kiến trúc thực nghiệm 6 Docker Containers tách biệt DB-per-Service", 4, "Linh");

    const archImg = assetPath("architecture-6-containers.png");
    if (archImg) {
      addCard(s, 0.55, 1.25, 8.25, 5.55);
      s.addImage({ path: archImg, x: 0.68, y: 1.38, w: 8.0, h: 5.28, sizing: { type: "contain", w: 8.0, h: 5.28 } });
    }

    addCard(s, 9.0, 1.25, 3.78, 5.55, { accentColor: C.BLUE });
    s.addText("Điểm nhấn kiến trúc", {
      x: 9.25,
      y: 1.45,
      w: 3.3,
      h: 0.38,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.BLUE,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Database-per-Service: academic-db & finance-db hoàn toàn độc lập, đồng bộ TZ=UTC.",
          "Tách riêng finance-api (:8002) và finance-consumer để đo độc lập kênh Sync và Async.",
          "Dùng chung 1 hàm lõi process_tuition_request() → so sánh công bằng tuyệt đối.",
          "Mạng nội bộ btl_net + Healthcheck chuẩn, đạt 18/18 Smoke Test PASS.",
          "Correlation ID (request_id UUID v4) xuyên suốt HTTP, AMQP và NDJSON logs.",
        ],
        11
      ),
      { x: 9.25, y: 1.95, w: 3.32, h: 4.65 }
    );

    s.addNotes(
      "Linh trình bày (1 phút): Giải thích kiến trúc 6 container. Nhấn mạnh nguyên tắc Database-per-Service, tách finance-api và finance-consumer nhưng gọi cùng một logic nghiệp vụ, và gắn request_id xuyên suốt mọi container."
    );
  }

  // =========================================================================
  // SLIDE 5: RABBITMQ TOPOLOGY & 5 CHỐT CHẶN BỀN VỮNG
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 2 · Thiết kế Middleware", "RabbitMQ Topology 2 Exchange – 3 Queue & 5 chốt chặn không mất tin", 5, "Phúc");

    styledTable(
      s,
      [
        ["Thành phần AMQP", "Thuộc tính", "Định tuyến & Vai trò"],
        ["tuition.exchange", "direct · durable=true", "Điểm vào chính từ Academic và điểm quay vòng sau TTL"],
        ["tuition.dlx", "direct · durable=true", "Dead Letter Exchange cách ly thông điệp độc hại / vượt retry"],
        ["tuition.queue", "classic · durable=true", "Nhận routing key tuition.created; dead-letter sang tuition.dlx"],
        ["tuition.retry", "durable · TTL=3000ms", "Nhận tuition.retry; tự hồi về tuition.queue sau 3 giây (tối đa 3 vòng)"],
        ["tuition.dlq", "classic · durable=true", "Nhận tuition.dead; lưu nguyên vẹn payload lỗi + header x-death"],
      ],
      {
        x: 0.55,
        y: 1.28,
        w: 12.23,
        colW: [2.5, 2.73, 7.0],
        fontSize: 10.5,
      }
    );

    const guards = [
      { n: "1", t: "Cố định Nodename", d: "RABBITMQ_NODENAME=rabbit@rabbitmq + volume dữ liệu giữ nguyên Mnesia qua restart (CHK-02)." },
      { n: "2", t: "Publisher Confirms", d: "delivery_mode=2 + mandatory=True + confirm <= 3.0s; Broker tắt trả ngay 503 PUBLISH_FAILED." },
      { n: "3", t: "Manual ACK + Prefetch=1", d: "Chỉ basic.ack sau khi PostgreSQL COMMIT thành công; không mất tin nếu consumer crash." },
      { n: "4", t: "Idempotent Consumer", d: "INSERT INTO processed_requests ON CONFLICT DO NOTHING trong cùng 1 SQL transaction." },
      { n: "5", t: "Retry có biên + DLQ", d: "Phân loại lỗi tạm thời (tuition.retry, x-death <= 3) vs Poison Message (nack → tuition.dlq)." },
    ];
    guards.forEach((g, idx) => {
      const gx = 0.55 + idx * 2.48;
      addCard(s, gx, 4.35, 2.33, 2.45, { accentColor: C.AMBER });
      s.addText(`Chốt ${g.n}`, {
        x: gx + 0.18,
        y: 4.5,
        w: 1.98,
        h: 0.28,
        fontFace: FONT,
        fontSize: 10,
        bold: true,
        color: C.AMBER,
        margin: 0,
      });
      s.addText(g.t, {
        x: gx + 0.18,
        y: 4.8,
        w: 1.98,
        h: 0.42,
        fontFace: FONT,
        fontSize: 11.5,
        bold: true,
        color: C.TEXT,
        margin: 0,
      });
      s.addText(g.d, {
        x: gx + 0.18,
        y: 5.26,
        w: 1.98,
        h: 1.42,
        fontFace: FONT,
        fontSize: 9.5,
        color: C.MUTED,
        margin: 0,
      });
    });

    s.addNotes(
      "Phúc trình bày (1 phút): Trình bày Topology 2 Exchange – 3 Queue khai báo tự động qua definitions.json và 5 chốt chặn kỹ thuật bảo đảm dữ liệu không mất và không lặp vô hạn."
    );
  }

  // =========================================================================
  // SLIDE 6: HỢP ĐỒNG API, IDEMPOTENCY SCHEMA & FALLBACK GIÁM SÁT
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 2 · Thiết kế chi tiết", "Hợp đồng API chuẩn hóa, CSDL chống trùng & Giám sát Fallback 0,4s", 6, "Linh");

    addCard(s, 0.55, 1.3, 6.0, 5.5, { accentColor: C.BLUE });
    s.addText("Hợp đồng dữ liệu & 4 chỉ số độ trễ chuẩn UTC", {
      x: 0.82,
      y: 1.48,
      w: 5.45,
      h: 0.36,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.BLUE,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Pydantic v2 dùng chung tại shared/schemas.py, xuất tự động OpenAPI 3.1 (academic & finance).",
          "5 mốc ISO-8601 UTC (.mmmZ): sent_at, response_received_at, broker_confirmed_at, received_at, processed_at.",
          "4 chỉ số tách bạch: API Response Time, Queue Wait Time (Sync luôn = 0 ms), Processing Time và E2E Latency.",
          "Hàm biên calc_duration_ms = round(max(0.0, dt * 1000), 3) chống sai số đồng hồ.",
        ],
        11.2
      ),
      { x: 0.82, y: 1.96, w: 5.45, h: 4.55 }
    );

    addCard(s, 6.75, 1.3, 6.03, 2.62, { accentColor: C.GREEN });
    s.addText("Thiết kế Idempotency bật/tắt được (CHK-01)", {
      x: 7.02,
      y: 1.48,
      w: 5.5,
      h: 0.36,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.GREEN,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "KHÔNG đặt UNIQUE(request_id) trên tuition_invoices để tái hiện trung thực lỗi trùng lặp ở Kịch bản 5.",
          "Khóa chống trùng đặt riêng ở bảng processed_requests, chèn trong cùng transaction khi idempotency_enabled = TRUE.",
        ],
        11
      ),
      { x: 7.02, y: 1.92, w: 5.5, h: 1.85 }
    );

    addCard(s, 6.75, 4.12, 6.03, 2.68, { accentColor: C.AMBER });
    s.addText("Giám sát chống treo & Reset an toàn (G3-13)", {
      x: 7.02,
      y: 4.3,
      w: 5.5,
      h: 0.36,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.AMBER,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "GET /monitor/overview: asyncio.gather timeout 0,4s — Finance tắt vẫn trả 200 OK kèm finance_online=false.",
          "POST /monitor/reset: purge 3 queue → chờ messages_unacknowledged == 0 (timeout 3s) → TRUNCATE 2 DB.",
          "Xác thực bằng MONITOR_RESET_TOKEN + chốt Host/Origin; Export CSV gắn cột warnings & chống formula injection.",
        ],
        10.8
      ),
      { x: 7.02, y: 4.74, w: 5.5, h: 1.95 }
    );

    s.addNotes(
      "Linh trình bày (1 phút): Giải thích tại sao không đặt UNIQUE trên tuition_invoices mà tách sang processed_requests, cách đo 4 chỉ số UTC, và cơ chế Monitor Overview 0.4s cùng Reset chờ unacked == 0 mới truncate DB."
    );
  }

  // =========================================================================
  // SLIDE 7: PHƯƠNG PHÁP THỰC NGHIỆM & 8 KỊCH BẢN ĐỐI CHỨNG
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Kết quả thực nghiệm", "Tổng quan 8 Kịch bản đối chứng & 549 giao dịch định lượng", 7, "Đức");

    styledTable(
      s,
      [
        ["KB", "Tên kịch bản", "Mục tiêu đo lường", "Số GD", "Phát hiện chính"],
        ["KB1", "Baseline (delay 300ms)", "Độ trễ cơ sở 10 Sync vs 10 Async", "20", "Async API nhanh gấp 19,2 lần (16,7 vs 320,3 ms)"],
        ["KB2", "Finance Down", "Chịu lỗi khi tắt finance-api & consumer", "12", "Sync lỗi 100%; Async nhận 100% & tự hồi phục"],
        ["KB3", "Finance Slow (3500ms)", "Nghẽn dài vượt timeout Sync 3,0s", "10", "Sync 504 Timeout 100%; Async vẫn 100% thành công"],
        ["KB4", "Burst Traffic (150 req)", "Đột biến tải 50 concurrent mỗi kênh", "300", "Async API P50 nhanh gấp 117 lần (25,1 vs 2949 ms)"],
        ["KB5", "Crash + Idemp OFF", "Tái hiện At-least-once gây trùng", "1", "1 request sinh 2 hóa đơn (redelivered=true)"],
        ["KB6", "Crash + Idemp ON", "Chứng minh khóa processed_requests", "1", "Chặn trùng tuyệt đối: 1 hóa đơn + DUPLICATE_SKIPPED"],
        ["KB7", "Poison Message → DLQ", "Cách ly payload lỗi không chặn luồng", "7", "2 tin lỗi vào tuition.dlq; 5 tin hợp lệ chạy thông"],
        ["KB8", "Broker Failure (SPOF)", "Dừng chính RabbitMQ & đối chứng Sync", "13", "Async 503 PUBLISH_FAILED; Sync vẫn 200 OK (325,8 ms)"],
      ],
      {
        x: 0.55,
        y: 1.28,
        w: 12.23,
        colW: [0.7, 2.35, 3.1, 0.88, 5.2],
        fontSize: 9.8,
        headerFontSize: 10.2,
      }
    );

    s.addText(
      "Ghi chú tổng số giao dịch: 364 giao dịch từ 8 kịch bản chính + 185 giao dịch mở rộng / kiểm chứng bổ sung = 549 bản ghi định lượng lưu nguyên vẹn CSV & bằng chứng trong docs/evidence/.",
      {
        x: 0.55,
        y: 6.42,
        w: 12.23,
        h: 0.48,
        fontFace: FONT,
        fontSize: 10,
        italic: true,
        color: C.MUTED,
        margin: 0,
      }
    );

    s.addNotes(
      "Đức trình bày (45s): Giới thiệu bản đồ 8 kịch bản phủ kín mọi chiều: hiệu năng bình thường, đột biến tải, lỗi downstream, lỗi consumer, dữ liệu độc hại và lỗi chính RabbitMQ."
    );
  }

  // =========================================================================
  // SLIDE 8: KB1 BASELINE — API RESPONSE VS E2E LATENCY
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Thực nghiệm hiệu năng", "Kịch bản 1 (Baseline): Async phản hồi nhanh gấp 19,2×, E2E tương đương", 8, "Đức");

    addKpiBox(s, 0.55, 1.28, 2.9, 1.48, "16,71 ms", "Async API (Avg)", "P50 = 16,25 ms · HTTP 202", C.GREEN);
    addKpiBox(s, 3.65, 1.28, 2.9, 1.48, "320,31 ms", "Sync API (Avg)", "P50 = 319,05 ms · HTTP 200", C.BLUE);
    addKpiBox(s, 6.75, 1.28, 2.9, 1.48, "19,2×", "Tốc độ phản hồi API", "Async nhanh hơn Sync ở tải thường", C.AMBER);
    addKpiBox(s, 9.85, 1.28, 2.93, 1.48, "+11,0 ms", "Phí E2E của Broker", "Async E2E 331,3 ms vs Sync 320,3 ms", C.CYAN);

    addCard(s, 0.55, 3.0, 7.6, 3.85, { accentColor: C.BLUE });
    s.addText("Bảng phân rã 4 chỉ số độ trễ KB1 (n = 10 mỗi kênh, delay = 300 ms)", {
      x: 0.8,
      y: 3.16,
      w: 7.1,
      h: 0.34,
      fontFace: FONT,
      fontSize: 12.5,
      bold: true,
      color: C.TEXT,
      margin: 0,
    });
    styledTable(
      s,
      [
        ["Chỉ số (ms)", "Sync Avg", "Sync P50", "Async Avg", "Async P50"],
        ["API Response Time", "320,31", "319,05", "16,71", "16,25"],
        ["Queue Wait Time", "0,00", "0,00", "5,45", "4,44"],
        ["Processing Time", "306,47", "306,07", "309,15", "308,42"],
        ["End-to-End Latency", "320,31", "319,05", "331,31", "330,02"],
      ],
      {
        x: 0.8,
        y: 3.62,
        w: 7.1,
        colW: [2.5, 1.15, 1.15, 1.15, 1.15],
        fontSize: 10.5,
      }
    );

    addCard(s, 8.35, 3.0, 4.43, 3.85, { accentColor: C.GREEN });
    s.addText("Kết luận kỹ thuật KB1", {
      x: 8.62,
      y: 3.16,
      w: 3.9,
      h: 0.36,
      fontFace: FONT,
      fontSize: 13.5,
      bold: true,
      color: C.GREEN,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Processing Time gần như đồng nhất (~306–309 ms), chứng minh điều kiện đối chứng công bằng.",
          "Async tách hoàn toàn trải nghiệm người dùng khỏi thời gian xử lý nền của Finance.",
          "Đánh đổi ở tải thấp: E2E của Async chỉ cao hơn Sync ~11 ms (+3,4%) do thêm bước định tuyến AMQP.",
        ],
        11.2
      ),
      { x: 8.62, y: 3.65, w: 3.9, h: 3.0 }
    );

    s.addNotes(
      "Đức trình bày (45s): Ở tải cơ sở 300ms, Async giúp API phản hồi nhanh gấp 19,2 lần (16,71 ms vs 320,31 ms), trong khi chi phí phụ trội E2E qua RabbitMQ chỉ khoảng 11 ms."
    );
  }

  // =========================================================================
  // SLIDE 9: KB4 BURST TRAFFIC — BIỂU ĐỒ 1 & 2
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Đột biến tải (150 req / 50 concurrent)", "Kịch bản 4: Async giảm API P50 tới 117× và hấp thụ tải bằng Queue", 9, "Đức");

    const c1 = chartPath("chart1_response_vs_e2e.png");
    const c2 = chartPath("chart2_latency_breakdown.png");
    if (c1) {
      addCard(s, 0.55, 1.25, 6.0, 4.45);
      s.addImage({ path: c1, x: 0.65, y: 1.35, w: 5.8, h: 4.25, sizing: { type: "contain", w: 5.8, h: 4.25 } });
    }
    if (c2) {
      addCard(s, 6.78, 1.25, 6.0, 4.45);
      s.addImage({ path: c2, x: 6.88, y: 1.35, w: 5.8, h: 4.25, sizing: { type: "contain", w: 5.8, h: 4.25 } });
    }

    addCard(s, 0.55, 5.85, 12.23, 1.05, { fill: C.AMBER_SOFT, line: C.AMBER });
    s.addText(
      "Phát hiện quan trọng (Biểu đồ 1 & 2): Dưới tải 150 request đồng thời (delay 300ms), Sync phải giữ kết nối (API P50 = 2.949,4 ms, 42,7% request quá hạn 3s bị 504 Timeout). Async trả 202 trong P50 = 25,1 ms (nhanh gấp 117×), nhưng E2E kéo dài lên P50 = 24.477 ms do 1 consumer (prefetch=1) xả tuần tự — minh chứng rõ đánh đổi giữa độ phản hồi tức thời và độ trễ hoàn tất.",
      {
        x: 0.78,
        y: 5.95,
        w: 11.78,
        h: 0.85,
        fontFace: FONT,
        fontSize: 10.5,
        color: C.TEXT,
        valign: "middle",
        margin: 0,
      }
    );

    s.addNotes(
      "Đức trình bày (1 phút): Phân tích 2 biểu đồ thực đo của KB4. Nhấn mạnh 2 vế công bằng: Async thắng tuyệt đối về API Response Time (25 ms vs 2.949 ms) và tỷ lệ nhận 100%, nhưng với 1 consumer đơn lẻ thì Queue Wait tăng tuyến tính (~24 giây E2E) — muốn giảm E2E phải scale ngang nhiều consumer."
    );
  }

  // =========================================================================
  // SLIDE 10: KB2 & KB3 — CHỊU LỖI KHI FINANCE DOWN / SLOW (BIỂU ĐỒ 3 & 4)
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Khả năng chịu lỗi Downstream", "Kịch bản 2 (Finance Down) & Kịch bản 3 (Finance Slow 3.500ms)", 10, "Phúc");

    const c3 = chartPath("chart3_downtime_success_rate.png");
    const c4 = chartPath("chart4_spike_load_150.png");
    if (c3) {
      addCard(s, 0.55, 1.25, 6.0, 4.45);
      s.addImage({ path: c3, x: 0.65, y: 1.35, w: 5.8, h: 4.25, sizing: { type: "contain", w: 5.8, h: 4.25 } });
    }
    if (c4) {
      addCard(s, 6.78, 1.25, 6.0, 4.45);
      s.addImage({ path: c4, x: 6.88, y: 1.35, w: 5.8, h: 4.25, sizing: { type: "contain", w: 5.8, h: 4.25 } });
    }

    addCard(s, 0.55, 5.85, 12.23, 1.05, { fill: C.GREEN_SOFT, line: C.GREEN });
    s.addText(
      "Kết quả định lượng KB2, KB3 & KB4 (Biểu đồ 3 & 4): Khi Finance tắt (KB2), Sync thất bại 100% (503) ngay cả khi bật sync_retry=2; Async tiếp nhận 100% (6/6), lưu đĩa an toàn và tự xả sạch 6/6 hóa đơn khi bật lại. Khi Finance chậm 3.500ms (KB3), Sync 504 Timeout 100%, Async vẫn 100%. Ở tải đột biến 150 req (Biểu đồ 4), Async nhận 100% ổn định còn Sync gặp 42,7% lỗi 504.",
      {
        x: 0.78,
        y: 5.95,
        w: 11.78,
        h: 0.85,
        fontFace: FONT,
        fontSize: 10.5,
        color: C.TEXT,
        valign: "middle",
        margin: 0,
      }
    );

    s.addNotes(
      "Phúc trình bày (1 phút): Trình bày Biểu đồ 3 (tỷ lệ thành công qua các kịch bản) và Biểu đồ 4 (đường cong tự xả hàng đợi khi bật lại Finance ở KB2). Khẳng định giá trị lớn nhất của MOM là tách lỗi của downstream khỏi trải nghiệm upstream."
    );
  }

  // =========================================================================
  // SLIDE 11: KB5 & KB6 — CRASH TRƯỚC ACK & ĐỐI CHỨNG IDEMPOTENCY
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Đảm bảo độ tin cậy", "Kịch bản 5 & 6: Consumer Crash trước ACK và vai trò bắt buộc của Idempotency", 11, "Phúc");

    const seq4 = assetPath("seq-04-async-crash-before-ack-idempotency.png");
    if (seq4) {
      addCard(s, 0.55, 1.25, 7.65, 5.55);
      s.addImage({ path: seq4, x: 0.65, y: 1.35, w: 7.45, h: 5.35, sizing: { type: "contain", w: 7.45, h: 5.35 } });
    }

    addCard(s, 8.4, 1.25, 4.38, 2.62, { fill: C.RED_SOFT, line: C.RED });
    s.addText("KB5: idempotency_enabled = FALSE", {
      x: 8.62,
      y: 1.42,
      w: 3.95,
      h: 0.34,
      fontFace: FONT,
      fontSize: 12.5,
      bold: true,
      color: C.RED,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Consumer COMMIT hóa đơn #1 rồi os._exit(1) trước khi gửi basic.ack.",
          "RabbitMQ giao lại (redelivered=true) → sinh HÓA ĐƠN THỨ 2 trùng lặp (thu học phí 2 lần!).",
        ],
        10.5
      ),
      { x: 8.62, y: 1.84, w: 3.95, h: 1.9 }
    );

    addCard(s, 8.4, 4.08, 4.38, 2.72, { fill: C.GREEN_SOFT, line: C.GREEN });
    s.addText("KB6: idempotency_enabled = TRUE", {
      x: 8.62,
      y: 4.25,
      w: 3.95,
      h: 0.34,
      fontFace: FONT,
      fontSize: 12.5,
      bold: true,
      color: C.GREEN,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Lần giao lại gặp khóa request_id đã có trong bảng processed_requests.",
          "Bỏ qua INSERT hóa đơn, ghi kiểm toán DUPLICATE_SKIPPED và ACK làm sạch hàng đợi.",
          "Đảm bảo Exactly-once Effect trên nền At-least-once Delivery.",
        ],
        10.5
      ),
      { x: 8.62, y: 4.66, w: 3.95, h: 2.05 }
    );

    s.addNotes(
      "Phúc trình bày (1 phút): Giải thích thực nghiệm KB5 và KB6 bằng sơ đồ tuần tự. Đây là bằng chứng sống động rằng RabbitMQ cung cấp At-least-once delivery — muốn không thu trùng học phí, lập trình viên bắt buộc phải tự xây Idempotent Consumer nguyên tử trong DB."
    );
  }

  // =========================================================================
  // SLIDE 12: BIỂU ĐỒ 5 — ĐỊNH LƯỢNG TRÙNG LẶP & PHÒNG CHỐNG
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Bằng chứng định lượng", "Biểu đồ 5: Tác động định lượng của Idempotency khi Consumer gặp sự cố", 12, "Đức");

    const c5 = chartPath("chart5_idempotency_comparison.png");
    if (c5) {
      addCard(s, 0.55, 1.25, 7.6, 5.55);
      s.addImage({ path: c5, x: 0.68, y: 1.38, w: 7.34, h: 5.28, sizing: { type: "contain", w: 7.34, h: 5.28 } });
    }

    addCard(s, 8.38, 1.25, 4.4, 5.55, { accentColor: C.BLUE });
    s.addText("Phân tích kỹ thuật từ Biểu đồ 5", {
      x: 8.65,
      y: 1.48,
      w: 3.9,
      h: 0.38,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.BLUE,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "100% sự cố crash trước ACK dẫn tới giao lại thông điệp — không phải trường hợp hiếm mà là hành vi tất yếu của AMQP.",
          "Khi tắt Idempotency (KB5): tỷ lệ nhân đôi hóa đơn là 200% (2 bản ghi cho 1 request_id).",
          "Khi bật Idempotency (KB6): duy trì chính xác 1 hóa đơn duy nhất + nhật ký kiểm toán DUPLICATE_SKIPPED.",
          "Tại sao chọn PostgreSQL ON CONFLICT thay vì Redis SET NX? Đảm bảo tính nguyên tử ACID trong cùng transaction với tuition_invoices, tránh cửa sổ lệch giữa cache và DB.",
        ],
        11
      ),
      { x: 8.65, y: 2.0, w: 3.9, h: 4.55 }
    );

    s.addNotes(
      "Đức trình bày (45s): Chốt lại bằng Biểu đồ 5 với chú giải 3 màu rõ ràng (trùng lặp, bình thường, đã chặn trùng) và giải thích nhanh trade-off chọn PostgreSQL processed_requests thay vì Redis."
    );
  }

  // =========================================================================
  // SLIDE 13: KB7 — POISON MESSAGE & RETRY QUEUE / DLQ
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Xử lý dữ liệu lỗi", "Kịch bản 7: Cách ly Poison Message sang tuition.dlq — Không nghẽn luồng chính", 13, "Phúc");

    const seq5 = assetPath("seq-05-poison-message-retry-dlq.png");
    if (seq5) {
      addCard(s, 0.55, 1.25, 7.65, 5.55);
      s.addImage({ path: seq5, x: 0.65, y: 1.35, w: 7.45, h: 5.35, sizing: { type: "contain", w: 7.45, h: 5.35 } });
    }

    addCard(s, 8.4, 1.25, 4.38, 5.55, { accentColor: C.AMBER });
    s.addText("Kết quả đo đạc Kịch bản 7 (n = 7)", {
      x: 8.65,
      y: 1.48,
      w: 3.9,
      h: 0.36,
      fontFace: FONT,
      fontSize: 13.5,
      bold: true,
      color: C.AMBER,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Gửi xen kẽ 5 yêu cầu hợp lệ + 2 thông điệp lỗi (credits = 0, amount = -500000).",
          "2/2 Poison Message bị nack(requeue=False) tức thì sang tuition.dlq (kèm x-death.reason = rejected).",
          "5/5 yêu cầu hợp lệ chạy thông suốt không đứt đoạn (invoice_id 1 → 5, E2E ~107 ms).",
          "Lỗi tạm thời (simulate_transient_db_error) đi qua tuition.retry (TTL 3s), tối đa 3 lần (x-death <= 3) trước khi vào DLQ.",
        ],
        11
      ),
      { x: 8.65, y: 2.0, w: 3.9, h: 4.55 }
    );

    s.addNotes(
      "Phúc trình bày (45s): Nhấn mạnh sự khác biệt giữa lỗi nghiệp vụ vĩnh viễn (nack thẳng sang DLQ) và lỗi hạ tầng tạm thời (retry có biên 3 lần qua TTL 3 giây). Nhờ đó 5 đơn hợp lệ vẫn hoàn tất bình thường."
    );
  }

  // =========================================================================
  // SLIDE 14: PHÂN TÍCH CHUYÊN SÂU — OUTBOX, QUORUM QUEUE & 2PC
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 4 · Thảo luận chuyên sâu", "Khắc phục Dual-Write & SPOF ở Production: Outbox Pattern & Quorum Queues", 14, "Phúc");

    addCard(s, 0.55, 1.3, 6.0, 5.5, { accentColor: C.BLUE });
    s.addText("Bài toán Dual-Write & Transactional Outbox", {
      x: 0.82,
      y: 1.48,
      w: 5.45,
      h: 0.38,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.BLUE,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Vấn đề hiện tại: Academic ghi academic_db xong mới publish sang RabbitMQ — nếu Broker chết giữa chừng sẽ phát sinh lệch trạng thái (Dual-Write).",
          "Giải pháp chuẩn Production: Ghi tuition_requests + outbox_events trong CÙNG 1 transaction PostgreSQL.",
          "Tiến trình Relay (hoặc Debezium CDC) đọc bảng outbox_events và đẩy lên RabbitMQ theo chế độ At-least-once.",
          "Không cần 2PC/XA nặng nề gây khóa phân tán và giảm thông lượng.",
        ],
        11.2
      ),
      { x: 0.82, y: 2.0, w: 5.45, h: 4.55 }
    );

    addCard(s, 6.78, 1.3, 6.0, 5.5, { accentColor: C.GREEN });
    s.addText("Nâng cấp độ sẵn sàng cao (HA) cho RabbitMQ", {
      x: 7.05,
      y: 1.48,
      w: 5.45,
      h: 0.38,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.GREEN,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Chuyển từ Classic Queue đơn node sang Quorum Queue (đồng thuận Raft trên cụm 3 hoặc 5 node).",
          "Chịu được sự cố chết 1 node (cụm 3) hoặc 2 node (cụm 5) mà không mất tin đã Publisher Confirm.",
          "Tăng throughput E2E dưới tải đỉnh bằng cách scale ngang nhiều finance-consumer (Competing Consumers).",
          "Đánh đổi minh bạch: Tăng chi phí hạ tầng, độ trễ mạng nội cụm Raft và độ phức tạp vận hành.",
        ],
        11.2
      ),
      { x: 7.05, y: 2.0, w: 5.45, h: 4.55 }
    );

    s.addNotes(
      "Phúc trình bày (1 phút): Trình bày kiến thức nâng cao Chương 5 — làm thế nào để đưa kiến trúc thực nghiệm của nhóm lên môi trường Production thực tế bằng Transactional Outbox + Quorum Queues + Competing Consumers."
    );
  }

  // =========================================================================
  // SLIDE 15: KB8 — BROKER FAILURE (SPOF) & ĐỐI CHỨNG KHÁCH QUAN
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 3 · Phản biện khách quan (SPOF)", "Kịch bản 8: Khi chính RabbitMQ tắt — Async 503, Sync vẫn 200 OK (325,75 ms)", 15, "Linh");

    const kb8Img = assetPath("scenario8_publish_failed_log.png");
    if (kb8Img) {
      addCard(s, 0.55, 1.25, 6.45, 5.55);
      s.addImage({ path: kb8Img, x: 0.65, y: 1.35, w: 6.25, h: 5.35, sizing: { type: "contain", w: 6.25, h: 5.35 } });
    }

    styledTable(
      s,
      [
        ["Pha", "Broker", "Kênh", "HTTP", "API / E2E Avg"],
        ["1. Trước sự cố", "healthy", "ASYNC (3)", "202", "14,0 / 607,0 ms"],
        ["2. Dừng Broker", "exited", "ASYNC (5)", "503", "1005,0 ms (FAIL)"],
        ["3. Đối chứng", "exited", "SYNC (2)", "200", "325,75 / 325,75 ms"],
        ["4. Bật lại", "healthy", "ASYNC (3)", "202", "14,3 / 602,2 ms"],
      ],
      {
        x: 7.2,
        y: 1.28,
        w: 5.58,
        colW: [1.35, 0.85, 1.15, 0.65, 1.58],
        fontSize: 9.5,
        headerFontSize: 9.8,
      }
    );

    addCard(s, 7.2, 4.15, 5.58, 2.65, { fill: C.RED_SOFT, line: C.RED });
    s.addText("Bài học khách quan từ Kịch bản 8", {
      x: 7.45,
      y: 4.32,
      w: 5.1,
      h: 0.34,
      fontFace: FONT,
      fontSize: 13,
      bold: true,
      color: C.RED,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Không báo thành công giả: Nhờ Publisher Confirm (CHK-10), 5/5 đơn Async trả 503 PUBLISH_FAILED sau ~1,0s.",
          "Sync thắng khi Broker chết: 2/2 đơn Sync vẫn hoàn tất 200 OK (325,75 ms) vì gọi trực tiếp Finance.",
          "Khi bật lại RabbitMQ, aio_pika.connect_robust tự phục hồi kết nối tức thì (Pha 4: 3/3 thành công).",
        ],
        10.2
      ),
      { x: 7.45, y: 4.72, w: 5.1, h: 1.98 }
    );

    s.addNotes(
      "Linh trình bày (1 phút): Nhấn mạnh tính khách quan khoa học của nhóm: khi dừng chính RabbitMQ, kênh Async trở thành SPOF và trả 503 PUBLISH_FAILED (nhờ Publisher Confirms không nuốt lỗi), trong khi kênh Sync vẫn chạy 200 OK trong 325,75 ms."
    );
  }

  // =========================================================================
  // SLIDE 16: MA TRẬN QUYẾT ĐỊNH CHỌN KIẾN TRÚC (REST VS MOM VS HYBRID)
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 4 · Khuyến nghị kỹ thuật", "Ma trận quyết định: Khi nào chọn REST Sync, RabbitMQ Async hay Hybrid?", 16, "Phúc");

    styledTable(
      s,
      [
        ["Đặc tính bài toán", "Chọn REST Đồng bộ", "Chọn RabbitMQ Bất đồng bộ", "Chọn Kết hợp (Hybrid)"],
        ["Nhu cầu phản hồi", "Cần kết quả tức thời (đăng nhập, kiểm tra số dư)", "Cho phép xử lý nền (tạo hóa đơn, gửi email, PDF)", "Ghi nhận tức thời + tác vụ hậu kỳ bất đồng bộ"],
        ["Đặc thù lưu lượng", "Đều, thấp/trung bình, dễ dự đoán", "Đột biến mạnh theo đợt (mở đăng ký tín chỉ)", "Đa tầng tải: API đọc nhanh + ghi qua hàng đợi"],
        ["Độ ổn định đối tác", "Downstream SLA rất cao, cùng nội bộ", "Downstream dễ chậm, hay bảo trì hoặc bên thứ 3", "Cách ly dịch vụ cốt lõi khỏi phụ trợ"],
        ["Ngân sách vận hành", "Đội nhỏ, ưu tiên triển khai nhanh", "Đội đủ năng lực quản trị Broker HA, DLQ, Monitor", "Hệ thống doanh nghiệp / đại học quy mô lớn"],
      ],
      {
        x: 0.55,
        y: 1.3,
        w: 12.23,
        colW: [2.35, 3.29, 3.29, 3.3],
        fontSize: 10.5,
      }
    );

    addCard(s, 0.55, 5.45, 12.23, 1.35, { fill: C.BLUE_SOFT, line: C.BLUE });
    s.addText(
      "Khuyến nghị trực tiếp cho bài toán Academic ↔ Finance: Dùng REST Đồng bộ cho thao tác kiểm tra điều kiện tiên quyết / số dư trước khi cho đăng ký; dùng RabbitMQ Bất đồng bộ (kèm Idempotent Consumer + DLQ + Outbox) cho luồng phát sinh hóa đơn học phí và thông báo hàng loạt.",
      {
        x: 0.8,
        y: 5.6,
        w: 11.75,
        h: 1.05,
        fontFace: FONT,
        fontSize: 11.8,
        bold: true,
        color: C.NAVY,
        valign: "middle",
        margin: 0,
      }
    );

    s.addNotes(
      "Phúc trình bày (45s): Đưa ra ma trận quyết định thực tiễn để trả lời câu hỏi 'khi nào dùng cái gì'. Nhấn mạnh mô hình Hybrid là lựa chọn tối ưu nhất cho hệ thống quản lý đào tạo thực tế."
    );
  }

  // =========================================================================
  // SLIDE 17: KỊCH BẢN LIVE DEMO (6 PHÚT TRỰC TIẾP TRÊN 6 CONTAINERS)
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 5 · Trình diễn trực tiếp", "Kịch bản Live Demo 6 phút trên Demo Dashboard (:8001) & RabbitMQ UI (:15672)", 17, "Phúc");

    const steps = [
      { m: "Màn 1 (1,5p)", t: "Đối chứng Baseline", d: "Gửi 1 Sync & 1 Async (delay 300ms) trên Dashboard → So sánh trực tiếp ~320ms vs ~17ms và mã request_id khớp 1–1." },
      { m: "Màn 2 (1,5p)", t: "Finance Down & Tự phục hồi", d: "docker stop finance-api finance-consumer → Sync báo 503 đỏ; Async báo 202 xanh, tin nằm Ready trên RabbitMQ → start lại thấy tự xả sạch." },
      { m: "Màn 3 (1,5p)", t: "Crash trước ACK & Idempotency", d: "Bật simulate_crash_before_ack: tắt Idempotency thấy 2 hóa đơn trùng; bật Idempotency thấy chặn trùng (DUPLICATE_SKIPPED)." },
      { m: "Màn 4 (1,5p)", t: "Poison Message → DLQ & Export CSV", d: "Gửi credits = 0 → kiểm tra tuition.dlq có tin lỗi kèm x-death, gửi đơn hợp lệ vẫn chạy bình thường, bấm Export CSV." },
    ];
    steps.forEach((st, i) => {
      const col = i % 2;
      const row = Math.floor(i / 2);
      const x = 0.55 + col * 6.23;
      const y = 1.32 + row * 2.38;
      addCard(s, x, y, 6.0, 2.15, { accentColor: i % 2 === 0 ? C.BLUE : C.GREEN });
      s.addText(`${st.m} · ${st.t}`, {
        x: x + 0.25,
        y: y + 0.2,
        w: 5.5,
        h: 0.36,
        fontFace: FONT,
        fontSize: 13.5,
        bold: true,
        color: i % 2 === 0 ? C.BLUE : C.GREEN,
        margin: 0,
      });
      s.addText(st.d, {
        x: x + 0.25,
        y: y + 0.68,
        w: 5.5,
        h: 1.3,
        fontFace: FONT,
        fontSize: 11.2,
        color: C.TEXT,
        margin: 0,
      });
    });

    addCard(s, 0.55, 6.12, 12.23, 0.72, { fill: C.AMBER_SOFT, line: C.AMBER });
    s.addText(
      "Phương án dự phòng: Toàn bộ 4 màn demo đã được quay sẵn thành video dự phòng (docs/demo/demo-backup.mp4) và có lệnh Reset an toàn ngay trên giao diện.",
      {
        x: 0.8,
        y: 6.22,
        w: 11.75,
        h: 0.52,
        fontFace: FONT,
        fontSize: 11,
        bold: true,
        color: C.NAVY,
        valign: "middle",
        margin: 0,
      }
    );

    s.addNotes(
      "Phúc giới thiệu (30s) trước khi chuyển sang trình diễn trực tiếp 6 phút trên trình duyệt (http://localhost:8001 và http://localhost:15672) theo docs/demo/demo-script.md."
    );
  }

  // =========================================================================
  // SLIDE 18: KẾT LUẬN, HẠN CHẾ, HƯỚNG PHÁT TRIỂN & Q&A
  // =========================================================================
  {
    const s = pptx.addSlide();
    addHeader(s, "Phần 6 · Tổng kết", "Kết luận, Hạn chế & Hướng phát triển — Sẵn sàng Hỏi đáp (Q&A)", 18, "Linh");

    addCard(s, 0.55, 1.3, 6.0, 4.3, { accentColor: C.GREEN });
    s.addText("Kết quả đạt được của Nhóm 05", {
      x: 0.82,
      y: 1.48,
      w: 5.45,
      h: 0.36,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.GREEN,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Hệ thống thực nghiệm 6 container hoàn chỉnh, tái lập 100% bằng 1 lệnh Docker Compose.",
          "8 kịch bản đối chứng công bằng (549 giao dịch, 5 biểu đồ định lượng) chứng minh đủ ưu & nhược điểm của cả REST và RabbitMQ.",
          "42/42 bài kiểm thử tự động PASS (39 offline + 3 Live E2E) và 15/15 Checklist kỹ thuật đạt chuẩn.",
          "Xây dựng bộ Ma trận quyết định thực chiến (Sync vs Async vs Hybrid).",
        ],
        11.2
      ),
      { x: 0.82, y: 1.98, w: 5.45, h: 3.45 }
    );

    addCard(s, 6.78, 1.3, 6.0, 4.3, { accentColor: C.AMBER });
    s.addText("Hạn chế hiện tại & Hướng phát triển", {
      x: 7.05,
      y: 1.48,
      w: 5.45,
      h: 0.36,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.AMBER,
      margin: 0,
    });
    s.addText(
      bulletItems(
        [
          "Triển khai RabbitMQ đơn node (Classic Queue) — cần nâng cấp lên cụm 3–5 node Quorum Queues để triệt tiêu SPOF (KB8).",
          "Áp dụng Transactional Outbox Pattern + CDC để loại bỏ rủi ro Dual-Write tại Academic Service.",
          "Tích hợp OpenTelemetry Tracing, Prometheus/Grafana và KEDA auto-scaling cho finance-consumer.",
          "Bổ sung lớp xác thực mTLS / OAuth2 cho các endpoint tích hợp liên phân hệ.",
        ],
        11.2
      ),
      { x: 7.05, y: 1.98, w: 5.45, h: 3.45 }
    );

    // Closing banner
    s.addShape("rect", {
      x: 0.55,
      y: 5.82,
      w: 12.23,
      h: 1.05,
      fill: { color: C.NAVY },
      line: { color: C.NAVY, width: 0 },
    });
    s.addText("TRÂN TRỌNG CẢM ƠN THẦY/CÔ ĐÃ LẮNG NGHE — NHÓM 05 SẴN SÀNG TRẢ LỜI CÂU HỎI PHẢN BIỆN!", {
      x: 0.8,
      y: 5.98,
      w: 11.73,
      h: 0.72,
      fontFace: FONT,
      fontSize: 14,
      bold: true,
      color: C.WHITE,
      align: "center",
      valign: "middle",
      margin: 0,
    });

    s.addNotes(
      "Linh kết thúc (45s): Tóm lược 4 thành tựu chính, thừa nhận thẳng thắn hạn chế đơn node và nêu hướng phát triển Production, sau đó mời hội đồng đặt câu hỏi phản biện."
    );
  }

  fs.mkdirSync(OUT_DIR, { recursive: true });
  return pptx.writeFile({ fileName: OUT_PPTX }).then(() => {
    const stat = fs.statSync(OUT_PPTX);
    console.log(`Generated ${OUT_PPTX} (${stat.size.toLocaleString()} bytes, 18 slides)`);
  });
}

buildDeck().catch((err) => {
  console.error(err);
  process.exit(1);
});
