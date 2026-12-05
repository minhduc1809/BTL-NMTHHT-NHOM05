"""Compile unified Master Academic Report (.md, .docx, .pdf) for Topic 06 — Group 05 (G5-07).

Reads all 6 chapters + Appendices A & B from docs/report/, harmonizes cross-chapter
terminology and a single unified 12-item IEEE bibliography (without mutating team
members' individual chapter files), numbers all tables & figures, rasterizes SVG
diagrams at 300 DPI via PyMuPDF, and outputs:
  1. docs/report/BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.md
  2. docs/report/BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.docx
  3. docs/report/BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.pdf

Usage:
    python scripts/build_final_report.py
"""

from __future__ import annotations

import html
import re
import tempfile
from pathlib import Path

import fitz  # PyMuPDF for 300-DPI SVG -> PNG rasterization & PDF QA
from docx import Document as DocxDocument
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image as PilImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph as RLParagraph,
    Preformatted,
    Spacer,
    Table as RLTable,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents as RLTableOfContents

REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = REPO_ROOT / "docs" / "report"
LOGO_PTIT = REPORT_DIR / "assets" / "logo_ptit.png"

OUT_MD = REPORT_DIR / "BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.md"
OUT_DOCX = REPORT_DIR / "BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.docx"
OUT_PDF = REPORT_DIR / "BAO_CAO_HOAN_CHINH_NHOM05_CHU_DE_06.pdf"

ABSTRACT_TEXT = (
    "Báo cáo này trình bày nghiên cứu lý thuyết và đánh giá thực nghiệm đối chứng giữa hai mô hình tích hợp hệ thống phân tán phổ biến: "
    "tích hợp đồng bộ qua REST API và tích hợp bất đồng bộ qua Message-Oriented Middleware (RabbitMQ/AMQP), trên bài toán thực tế truyền yêu cầu "
    "tạo khoản học phí từ phân hệ Đào tạo (Academic Service) sang phân hệ Tài chính (Finance Service). "
    "Nhóm thực hiện xây dựng hạ tầng thực nghiệm gồm 6 Docker Containers độc lập (Python FastAPI, PostgreSQL 16, RabbitMQ 3.13) theo kiến trúc Database-per-Service, "
    "đồng bộ mốc thời gian UTC nhằm tách bạch 4 chỉ số độ trễ (API Response Time, Queue Wait Time, Processing Time, End-to-End Latency) "
    "qua 8 kịch bản đối chứng với 549 giao dịch có truy vết request_id 1–1 cùng 42/42 kiểm thử tự động đạt chuẩn. "
    "Kết quả thực nghiệm chứng minh tích hợp bất đồng bộ rút ngắn thời gian phản hồi API (trung vị P50) gấp ~72 lần ở tải cơ sở "
    "(4,31 ms so với 310,41 ms, độ trễ Finance 300 ms) và giữ độ trễ phản hồi P95 dưới tải đột biến 150 yêu cầu đồng thời chỉ 249,81 ms "
    "(P50 229,34 ms) — nhanh hơn 1,96 lần so với REST không retry (488,63 ms) và 4,90 lần so với REST bật sync_retry 2 lần (1.223,38 ms). "
    "Khi phân hệ Tài chính ngừng hoạt động (Kịch bản 2), REST thất bại 10/10 trong pha downtime trong khi RabbitMQ tiếp nhận và tự động xử lý hoàn tất 10/10 (100%); "
    "khi khởi động lại RabbitMQ ~20,6 giây (Kịch bản 3), cấu hình bền vững bảo toàn nguyên vẹn 10/10 thông điệp. "
    "Bên cạnh đó, thực nghiệm cũng định lượng khách quan các đánh đổi bắt buộc của kiến trúc hàng đợi: hiện tượng tạo 2 hóa đơn trùng theo ngữ nghĩa At-least-once "
    "khi consumer gặp sự cố trước bước ACK (triệt tiêu hoàn toàn bằng bảng khóa processed_requests nguyên tử với chi phí dưới 1 ms), "
    "cách ly Poison Message qua Dead Letter Queue (tuition.dlq), và rủi ro điểm lỗi đơn (SPOF) khi chính RabbitMQ ngừng hoạt động "
    "(5/5 Async trả 503 PUBLISH_FAILED trong khi 2/2 Sync vẫn hoàn tất 200 OK sau 325,75 ms). Từ đó, báo cáo đề xuất Ma trận quyết định lựa chọn kiến trúc "
    "(Sync, Async, Hybrid) cùng lộ trình nâng cấp Production với Transactional Outbox Pattern và Quorum Queues."
)

KEYWORDS_TEXT = (
    "Tích hợp hệ thống (System Integration); REST API đồng bộ; RabbitMQ bất đồng bộ (MOM); "
    "Lũy đẳng (Idempotent Consumer); Chịu lỗi và Dead Letter Queue (DLQ)."
)

GITHUB_REPO_URL = "https://github.com/minhduc1809/BTL-NMTHHT-NHOM05"
DEMO_VIDEO_URL = "https://drive.google.com/drive/folders/1R75f07T4eyv-MnVAMmO7hXM0Plv3I5NM?usp=drive_link"

ABBREVIATIONS_ROWS = [
    ("ACK / NACK", "Acknowledgement / Negative Acknowledgement — Xác nhận / Từ chối xử lý thông điệp AMQP"),
    ("AMQP", "Advanced Message Queuing Protocol — Giao thức hàng đợi thông điệp nâng cao (0-9-1)"),
    ("API", "Application Programming Interface — Giao diện lập trình ứng dụng"),
    ("CSV", "Comma-Separated Values — Định dạng tệp dữ liệu bảng phân tách bằng dấu phẩy"),
    ("DLQ / DLX", "Dead Letter Queue / Dead Letter Exchange — Hàng đợi / Bộ định tuyến cách ly thông điệp lỗi"),
    ("E2E", "End-to-End Latency — Tổng độ trễ đầu cuối từ lúc gửi yêu cầu đến khi hoàn tất ghi CSDL"),
    ("HTTP", "Hypertext Transfer Protocol — Giao thức truyền tải siêu văn bản"),
    ("MOM", "Message-Oriented Middleware — Phần mềm trung gian hướng thông điệp"),
    ("REST", "Representational State Transfer — Kiến trúc dịch vụ web hướng tài nguyên"),
    ("SPOF", "Single Point of Failure — Điểm lỗi đơn làm gián đoạn toàn tuyến tích hợp"),
    ("TTL", "Time-To-Live — Thời gian sống của thông điệp trong hàng đợi trước khi định tuyến lại"),
    ("UTC", "Coordinated Universal Time — Giờ phối hợp quốc tế (chuẩn ISO-8601 mili-giây)"),
]

UNIFIED_IEEE_BIBLIOGRAPHY = """# DANH MỤC TÀI LIỆU THAM KHẢO (CHUẨN IEEE)

- `[1]` G. Hohpe and B. Woolf, *Enterprise Integration Patterns: Designing, Building, and Deploying Messaging Solutions*. Boston, MA, USA: Addison-Wesley Professional, 2003.
- `[2]` M. Kleppmann, *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems* (Ch. 8: *The Trouble with Distributed Systems*; Ch. 11: *Stream Processing*). Sebastopol, CA, USA: O'Reilly Media, 2017.
- `[3]` C. Richardson, *Microservices Patterns: With examples in Java* (Ch. 3: *Transactional Outbox & Idempotent Consumer*). Shelter Island, NY, USA: Manning Publications, 2018.
- `[4]` RabbitMQ Official Documentation, *AMQP 0-9-1 Model Explained & Reliability Guide (Publisher Confirms, Consumer Acknowledgements, Persistence & Dead Letter Exchanges)*. [Online]. Available: https://www.rabbitmq.com/docs/reliability
- `[5]` R. T. Fielding, *Architectural Styles and the Design of Network-based Software Architectures*, Ph.D. dissertation, Dept. Inf. Comput. Sci., Univ. of California, Irvine, CA, USA, 2000.
- `[6]` P. A. Bernstein and E. Newcomer, *Principles of Transaction Processing*, 2nd ed. Burlington, MA, USA: Morgan Kaufmann, 2009.
- `[7]` P. Helland, "Idempotence Is Not a Medical Condition," *ACM Queue*, vol. 10, no. 4, pp. 30–46, Apr. 2012.
- `[8]` RabbitMQ Official Documentation, *Quorum Queues: Raft-based Replication, Delivery Guarantees and Performance Characteristics*. [Online]. Available: https://www.rabbitmq.com/docs/quorum-queues
- `[9]` PostgreSQL Global Development Group, *PostgreSQL 16 Documentation: Concurrency Control (MVCC), Date/Time Types (TIMESTAMPTZ) & INSERT ON CONFLICT*. [Online]. Available: https://www.postgresql.org/docs/16/
- `[10]` Cloud Native Computing Foundation (CNCF), *OpenTelemetry Specification: Context Propagation & Distributed Tracing for Messaging Systems*. [Online]. Available: https://opentelemetry.io/docs/specs/otel/
- `[11]` Redis Ltd., *Redis Documentation: SET with NX/EX Options and Distributed Locks*. [Online]. Available: https://redis.io/docs/latest/commands/set/
- `[12]` S. Ramírez, *FastAPI Official Documentation: Async SQL Databases, Lifespan Events & OpenAPI 3.1 Generation*. [Online]. Available: https://fastapi.tiangolo.com/
"""


def _strip_front_banner_and_refs(raw: str) -> str:
    """Drop per-file task metadata banner before the real `# CHƯƠNG X.` / `# PHỤ LỤC A.` heading and trailing refs."""
    lines = raw.splitlines()
    start_idx = 0
    for i, ln in enumerate(lines):
        if re.match(r"^#\s+(CHƯƠNG\s+\d+\.|PHỤ LỤC\s+A\.)", ln):
            start_idx = i
            break
    trimmed = "\n".join(lines[start_idx:])
    # Remove per-chapter reference section at bottom
    trimmed = re.split(r"\n---\s*\n+##\s+(?:Danh mục\s+)?Tài liệu tham khảo.*$", trimmed, flags=re.DOTALL)[0]
    return trimmed.strip()


def _strip_internal_notes_for_submission(text: str) -> str:
    """Remove internal project tracking codes (G1-xx..G6-xx, CHK-xx) and private Q&A defense notes
    from the compiled submission report while keeping academic prose clean and grammatical."""
    # 1. Remove Appendix B.3 ("Các Truy vấn SQL Đối soát Nhanh khi Vấn đáp Bảo vệ")
    text = re.sub(
        r"\n*##\s+B\.3\..*?(?=\n##\s+B\.|\n#\s+|\Z)",
        "\n",
        text,
        flags=re.DOTALL,
    )
    # 2. Restructure Table 4.3 (drop internal 'Mã công việc' column) & Appendix A.2 (renumber CHK-01..15 -> 01..15)
    text = text.replace(
        "| Kịch bản | Mã công việc | Số mẫu | Chỉ số định lượng nổi bật | Thuộc tính chất lượng được kiểm chứng |\n"
        "| :--- | :---: | :---: | :--- | :--- |",
        "| Kịch bản | Số mẫu | Chỉ số định lượng nổi bật | Thuộc tính chất lượng được kiểm chứng |\n"
        "| :--- | :---: | :--- | :--- |",
    )
    text = re.sub(
        r"^(\|\s*\*\*KB\d:[^|]+\*\*)\s*\|\s*`?G4-\d{2}`?\s*\|",
        r"\1 |",
        text,
        flags=re.MULTILINE,
    )
    text = re.sub(
        r"^##\s+A\.2\.\s+Bảng Kiểm chứng 15 Hạng mục Kỹ thuật & Chống Bẫy Demo\s*\([^)]*\)",
        "## A.2. Bảng Kiểm chứng 15 Hạng mục Kỹ thuật & Chống Bẫy Demo",
        text,
        flags=re.MULTILINE,
    )
    text = text.replace(
        "| Mã CHK | Hạng mục kỹ thuật |",
        "| STT | Hạng mục kỹ thuật |",
    )
    text = re.sub(
        r"^\|\s*`?CHK-(\d{2})`?\s*\|",
        r"| **\1** |",
        text,
        flags=re.MULTILINE,
    )
    # 3. Smooth specific prose phrases referencing internal codes before generic stripping
    text = text.replace("theo quy ước `G1-08`, ", "theo quy ước thống nhất, ")
    text = text.replace(
        "vượt qua kiểm toán `CHK-08` (UTC `.mmmZ`, độ trễ không âm) và `CHK-14` (truy vết `request_id` 1–1)",
        "vượt qua kiểm toán chuẩn thời gian UTC `.mmmZ`, độ trễ không âm và truy vết `request_id` 1–1",
    )
    text = text.replace(
        "Đây là bẫy `CHK-01` mà đồ án cố tình tránh.",
        "Đây là bẫy thiết kế mà đồ án chủ động phòng tránh.",
    )
    # 4. Remove parenthetical internal code lists like (`G4-04`), (`CHK-01`), (`G1-08`, `CHK-08`), (`CHK-01` → `CHK-15`)
    text = re.sub(
        r"\s*\((?:`?(?:G[1-6]-\d{2}|CHK-\d{2}(?:\s*,\s*\d{2})*)`?(?:\s*(?:[,/–—&+→]|và)\s*`?(?:G[1-6]-\d{2}|CHK-\d{2}(?:\s*,\s*\d{2})*)`?)*)\)",
        "",
        text,
    )
    # 5. Remove leading/trailing internal codes inside non-empty parentheses without touching code `()` like `ack()`
    text = re.sub(r"\(`?(?:G[1-6]-\d{2}|CHK-\d{2})`?\s*[—–\-:]\s*", "(", text)
    text = re.sub(r"(?:,\s*`?(?:G[1-6]-\d{2}|CHK-\d{2})`?)+\)", ")", text)
    # 6. Remove remaining inline code mentions like "theo `CHK-01`", "và 5 checklist `CHK-04, 06, 12, 13, 15`"
    text = re.sub(r"\s*và\s+\d+\s+checklist\s+`?CHK-[0-9,\s]+`?", "", text)
    text = re.sub(r"\s*(?:theo|tại|đạt|ở|của)\s+`?(?:G[1-6]-\d{2}|CHK-\d{2})`?", "", text)
    text = re.sub(r"`?(?:G[1-6]-\d{2}|CHK-\d{2})`?", "", text)
    # 7. Clean up stray double spaces (preserving leading list indentation) and space before punctuation
    text = re.sub(r"(?<=\S)[ \t]{2,}", " ", text)
    text = re.sub(r" +([,.;:)])", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _harmonize_chapters() -> str:
    c12 = _strip_front_banner_and_refs(
        (REPORT_DIR / "chuong-1-2-dat-van-de-va-co-so-ly-thuyet.md").read_text(encoding="utf-8")
    )
    c3 = _strip_front_banner_and_refs(
        (REPORT_DIR / "chuong-3-thiet-ke-kien-truc.md").read_text(encoding="utf-8")
    )
    c4 = _strip_front_banner_and_refs(
        (REPORT_DIR / "chuong-4-ket-qua-thuc-nghiem.md").read_text(encoding="utf-8")
    )
    c5 = _strip_front_banner_and_refs(
        (REPORT_DIR / "chuong-5-thao-luan-chuyen-sau.md").read_text(encoding="utf-8")
    )
    c6 = _strip_front_banner_and_refs(
        (REPORT_DIR / "chuong-6-ket-luan-khuyen-nghi.md").read_text(encoding="utf-8")
    )
    appx = _strip_front_banner_and_refs(
        (REPORT_DIR / "phu-luc-ky-thuat-va-ma-tran-de.md").read_text(encoding="utf-8")
    )

    # Editorial harmonization for Chapter 3
    c3 = c3.replace("(`backoff = 0.2s`)", "(`backoff = 0.15s`)")
    c3 = c3.replace("tại [`processing.py`](../../finance-service/app/processing.py) `[6]`:", "tại [`processing.py`](../../finance-service/app/processing.py) `[9]`:")
    c3 = c3.replace(
        "Xóa sạch 3 hàng đợi RabbitMQ trước (chờ `0.2s`) rồi `TRUNCATE ... RESTART IDENTITY` cả 2 CSDL (có lớp bảo vệ `X-Monitor-Token` hoặc chỉ nhận `Host`/`Origin` cục bộ); xuất CSV UTF-8 có khử *CSV Formula Injection*",
        "Xóa sạch 3 hàng đợi RabbitMQ trước rồi chờ `messages_unacknowledged == 0` trên cả 3 queue (timeout `3.0s`) trước khi `TRUNCATE ... RESTART IDENTITY` cả 2 CSDL (`MONITOR_RESET_TOKEN` là lớp xác thực chính, kiểm tra `Host`/`Origin` cục bộ chỉ là chốt chống lộ nhầm ra LAN); xuất CSV UTF-8 kèm cột `warnings`, header `X-Finance-Online` và khử *CSV Formula Injection*",
    )

    # Editorial harmonization for Chapter 5 (citations + P50 vs Avg label)
    c5 = c5.replace("(`197,30 ms` (P50))", "(`229,34 ms` P50; trung bình `197,30 ms`)")
    c5 = c5.replace("trong `197,30 ms` (P50)", "trong `229,34 ms` (P50; trung bình `197,30 ms`)")
    c5 = c5.replace(
        "Quorum Queue (RabbitMQ 3.8+, mặc định từ 3.13/4.0) `[4]`",
        "Quorum Queue (RabbitMQ 3.8+, mặc định từ 3.13/4.0) `[8]`",
    )
    c5 = c5.replace(
        "cần giao thức **2PC/XA**:",
        "cần giao thức **2PC/XA** `[6]`:",
    )
    c5 = c5.replace(
        "Trong mô hình AMQP 0-9-1, Broker chỉ biết một điều về consumer: **đã nhận hay chưa nhận ACK**.",
        "Trong mô hình AMQP 0-9-1 `[4]`, Broker chỉ biết một điều về consumer: **đã nhận hay chưa nhận ACK**.",
    )
    c5 = c5.replace(
        "Bảng `processed_requests` với `request_id` là khóa chính, được chèn **trong cùng transaction** với `tuition_invoices`:",
        "Bảng `processed_requests` với `request_id` là khóa chính, được chèn **trong cùng transaction** với `tuition_invoices` `[1]`, `[9]`:",
    )
    c5 = c5.replace(
        "**Kết luận:** Redis `SET NX` nhanh hơn",
        "**Kết luận:** Redis `SET NX` `[11]` nhanh hơn",
    )

    # Editorial harmonization for Appendix B CLI arguments
    appx = appx.replace("--scenario baseline --baseline-count 20", "--scenario 1 --baseline-count 20")
    appx = appx.replace("--scenario spike --spike-count 150", "--scenario 4 --spike-count 150")

    header_md = """# BÁO CÁO BÀI TẬP LỚN HỌC PHẦN NHẬP MÔN TÍCH HỢP HỆ THỐNG

- **Chủ đề 06:** *So sánh tích hợp đồng bộ (REST API) và bất đồng bộ (RabbitMQ) thông qua Middleware*
- **Bài toán thực nghiệm:** *Truyền yêu cầu tạo khoản học phí từ phân hệ Đào tạo (`Academic Service`) sang phân hệ Tài chính (`Finance Service`)*
- **Giảng viên hướng dẫn:** Nguyễn Huy Trung
- **Nhóm thực hiện:** **Nhóm 05** (Vũ Thị Diệu Linh – `B24DCCC181` · Đoàn Vũ Phúc – `B24DCCC226` · Trần Lê Minh Đức – `B24DCCC073`)
- **Quy mô thực nghiệm:** 6 Docker Containers · 8 Kịch bản đối chứng · 549 Giao dịch định lượng (`request_id` truy vết 1–1) · 42/42 Kiểm thử tự động đạt chuẩn
"""
    abstract_md = (
        "## TÓM TẮT\n\n"
        f"{ABSTRACT_TEXT}\n\n"
        f"**Từ khóa:** *{KEYWORDS_TEXT}*\n\n"
        f"**Mã nguồn GitHub:** {GITHUB_REPO_URL}  \n"
        f"**Video Demo dự phòng (Google Drive):** {DEMO_VIDEO_URL}\n\n"
        "## DANH MỤC TỪ VIẾT TẮT\n\n"
        "| Từ viết tắt | Giải thích đầy đủ |\n"
        "| :--- | :--- |\n"
        + "\n".join(f"| `{k}` | {v} |" for k, v in ABBREVIATIONS_ROWS)
    )
    parts = [header_md, abstract_md, c12, c3, c4, c5, c6, UNIFIED_IEEE_BIBLIOGRAPHY.strip(), appx]
    compiled = "\n\n---\n\n".join(parts) + "\n"
    return _strip_internal_notes_for_submission(compiled) + "\n"


def _clean_latex_inline(text: str) -> str:
    """Convert inline $...$ LaTeX expressions into clean Unicode typography for Word & PDF."""
    def _repl(match: re.Match) -> str:
        expr = match.group(1)
        expr = re.sub(r"\\text\{([^}]*)\}", r"\1", expr)
        expr = expr.replace(r"\_", "_")
        expr = expr.replace(r"\max", "max")
        expr = expr.replace(r"\times", "×")
        expr = expr.replace(r"\dots", "…")
        expr = expr.replace(r"\ge", "≥")
        expr = expr.replace(r"\le", "≤")
        expr = expr.replace(r"\neq", "≠")
        expr = expr.replace(r"\pm", "±")
        expr = expr.replace(r"\;", " ")
        expr = expr.replace("{,}", ",")
        expr = re.sub(r"_\{([^}]*)\}", r"_\1", expr)
        expr = expr.replace(" - ", " − ")
        return expr.strip()

    return re.sub(r"\$([^$]+)\$", _repl, text)


def _strip_md_links(text: str) -> str:
    """Convert [label](url) -> label while preserving ![alt](path)."""
    return re.sub(r"(?<!!)\[([^\]]+)\]\([^)]+\)", r"\1", text)


def _resolve_image_to_png(rel_path: str, tmp_dir: Path) -> Path | None:
    img_path = (REPORT_DIR / rel_path).resolve()
    if not img_path.exists():
        return None
    if img_path.suffix.lower() == ".png":
        return img_path
    if img_path.suffix.lower() == ".svg":
        out_png = tmp_dir / (img_path.stem + "_300dpi.png")
        if not out_png.exists():
            src_svg = img_path
            if img_path.name == "scenario8_publish_failed_log.svg":
                # Shrink monospace log font-size in a temp copy so duration_ms is never clipped on right edge
                svg_txt = img_path.read_text(encoding="utf-8")
                svg_txt = svg_txt.replace('font-size="12.2"', 'font-size="9.5"')
                tmp_svg = tmp_dir / img_path.name
                tmp_svg.write_text(svg_txt, encoding="utf-8")
                src_svg = tmp_svg
            doc = fitz.open(str(src_svg))
            pix = doc[0].get_pixmap(dpi=300, alpha=False)
            pix.save(str(out_png))
            doc.close()
        return out_png
    return img_path


# =============================================================================
# Markdown Block Parser (Headings, Paragraphs, Lists, Blockquotes, Code, Tables, Images)
# =============================================================================

def _parse_blocks(md_text: str) -> list[tuple[str, object]]:
    lines = md_text.splitlines()
    blocks: list[tuple[str, object]] = []
    i = 0
    n = len(lines)

    while i < n:
        ln = lines[i]
        stripped = ln.strip()

        if not stripped:
            i += 1
            continue

        if stripped == "---":
            blocks.append(("hr", None))
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            blocks.append(("code", (lang, "\n".join(code_lines))))
            continue

        # Heading
        m_head = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m_head:
            level = len(m_head.group(1))
            title = _clean_latex_inline(_strip_md_links(m_head.group(2).strip()))
            blocks.append(("heading", (level, title)))
            i += 1
            continue

        # Image: ![alt](path)
        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if m_img:
            alt, rel_path = m_img.group(1).strip(), m_img.group(2).strip()
            caption = ""
            # Peek ahead for italic caption line `*Hình ...*`
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n and re.match(r"^\*Hình\s+.*\*$", lines[j].strip()):
                caption = _clean_latex_inline(_strip_md_links(lines[j].strip()[1:-1].strip()))
                i = j + 1
            else:
                i += 1
            blocks.append(("image", (alt, rel_path, caption)))
            continue

        # Markdown Table (accept single-dash centered columns like | :-: | as well as multi-dash)
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|\s*:?-+:?\s*\|", lines[i + 1].strip()):
            tbl_rows: list[list[str]] = []
            headers = [
                _clean_latex_inline(_strip_md_links(c.strip()))
                for c in stripped.strip("|").split("|")
            ]
            tbl_rows.append(headers)
            i += 2  # skip header + separator
            while i < n and lines[i].strip().startswith("|"):
                cells = [
                    _clean_latex_inline(_strip_md_links(c.strip()))
                    for c in lines[i].strip().strip("|").split("|")
                ]
                # Pad or trim to match header count
                if len(cells) < len(headers):
                    cells.extend([""] * (len(headers) - len(cells)))
                elif len(cells) > len(headers):
                    cells = cells[: len(headers)]
                tbl_rows.append(cells)
                i += 1
            blocks.append(("table", tbl_rows))
            continue

        # Blockquote
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            q_text = _clean_latex_inline(_strip_md_links(" ".join(q_lines)))
            blocks.append(("quote", q_text))
            continue

        # Bullet or numbered list item (with optional indented sub-items)
        m_list = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", ln)
        if m_list:
            indent_spaces = len(m_list.group(1))
            marker = m_list.group(2)
            is_num = marker.endswith(".")
            item_text = m_list.group(3).strip()
            i += 1
            # Continuation lines (indented plain lines that aren't new list items)
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    break
                if re.match(r"^(\s*)([-*]|\d+\.)\s+", nxt) or nxt.strip().startswith(("#", "|", "```", ">", "---", "![")):
                    break
                if nxt.startswith("  "):
                    item_text += " " + nxt.strip()
                    i += 1
                else:
                    break
            item_text = _clean_latex_inline(_strip_md_links(item_text))
            blocks.append(("list_item", (1 if indent_spaces >= 2 else 0, is_num, marker, item_text)))
            continue

        # Normal paragraph (collect consecutive plain lines)
        p_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt == "---"
                or nxt.startswith(("#", "|", "```", ">", "!["))
                or re.match(r"^(\s*)([-*]|\d+\.)\s+", lines[i])
            ):
                break
            p_lines.append(nxt)
            i += 1
        para_text = _clean_latex_inline(_strip_md_links(" ".join(p_lines)))
        blocks.append(("para", para_text))

    return blocks


# =============================================================================
# Inline Rich Text Tokenizer (`code`, **bold**, *italic*)
# =============================================================================

_INLINE_TOKEN_RE = re.compile(
    r"(`[^`]+`|\*\*\*(?:(?!\*\*\*).)+\*\*\*|\*\*(?:(?!\*\*).)+\*\*|\*[^*\n]+\*)"
)


def _iter_inline_tokens(text: str) -> list[tuple[str, str]]:
    """Yield (kind, content) where kind in {'plain','code','bold','italic','bold_italic'}, supporting nested *italic* or `code` inside **bold**."""
    out: list[tuple[str, str]] = []
    pos = 0
    for m in _INLINE_TOKEN_RE.finditer(text):
        if m.start() > pos:
            out.append(("plain", text[pos : m.start()]))
        tok = m.group(0)
        if tok.startswith("`"):
            out.append(("code", tok[1:-1]))
        elif tok.startswith("***"):
            out.append(("bold_italic", tok[3:-3].replace("*", "")))
        elif tok.startswith("**"):
            inner = tok[2:-2]
            # Parse nested *italic* or `code` inside **bold** cleanly
            sub_pos = 0
            for sm in re.finditer(r"(`[^`]+`|\*[^*\n]+\*)", inner):
                if sm.start() > sub_pos:
                    out.append(("bold", inner[sub_pos : sm.start()]))
                stok = sm.group(0)
                if stok.startswith("`"):
                    out.append(("code", stok[1:-1]))
                else:
                    out.append(("bold_italic", stok[1:-1]))
                sub_pos = sm.end()
            if sub_pos < len(inner):
                out.append(("bold", inner[sub_pos:]))
        else:
            inner = tok[1:-1]
            sub_pos = 0
            for sm in re.finditer(r"`[^`]+`", inner):
                if sm.start() > sub_pos:
                    out.append(("italic", inner[sub_pos : sm.start()]))
                out.append(("code", sm.group(0)[1:-1]))
                sub_pos = sm.end()
            if sub_pos < len(inner):
                out.append(("italic", inner[sub_pos:]))
        pos = m.end()
    if pos < len(text):
        out.append(("plain", text[pos:]))
    return out


# =============================================================================
# DOCX Builder (python-docx with Native Word TOC Field, Styled Tables & 300-DPI Images)
# =============================================================================

def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _set_cell_margins(cell, top=90, bottom=90, left=130, right=130) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_table_borders(table, color_hex: str = "CBD5E1") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color_hex}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="94A3B8"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _add_docx_runs(para, text: str, *, base_size_pt: float = 11.0, base_color: RGBColor | None = None, force_bold: bool = False) -> None:
    for kind, val in _iter_inline_tokens(text):
        run = para.add_run(val)
        if kind == "code":
            run.font.name = "Consolas"
            run.font.size = Pt(max(8.5, base_size_pt - 1.0))
            run.font.color.rgb = base_color or RGBColor(0x0F, 0x17, 0x2A)
            if force_bold:
                run.bold = True
        else:
            run.font.name = "Times New Roman"
            run.font.size = Pt(base_size_pt)
            if base_color is not None:
                run.font.color.rgb = base_color
            if force_bold or kind in ("bold", "bold_italic"):
                run.bold = True
            if kind in ("italic", "bold_italic"):
                run.italic = True


def _add_word_toc_field(doc: DocxDocument) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    end_run = p.add_run()
    end_run._r.append(fld_end)

    # Enable updateFields on open in Word settings.xml
    settings_el = doc.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings_el.append(update_fields)


def _add_page_number_footer(section) -> None:
    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = fp.add_run("BTL Nhập môn Tích hợp Hệ thống — Nhóm 05 (Chủ đề 06)   |   Trang ")
    r1.font.name = "Times New Roman"
    r1.font.size = Pt(9.0)
    r1.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    fld_run = fp.add_run()
    fld_run.font.name = "Times New Roman"
    fld_run.font.size = Pt(9.0)
    fld_run.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
    b = OxmlElement("w:fldChar")
    b.set(qn("w:fldCharType"), "begin")
    i = OxmlElement("w:instrText")
    i.set(qn("xml:space"), "preserve")
    i.text = "PAGE"
    s = OxmlElement("w:fldChar")
    s.set(qn("w:fldCharType"), "separate")
    e = OxmlElement("w:fldChar")
    e.set(qn("w:fldCharType"), "end")
    fld_run._r.extend([b, i, s, e])


def build_docx(blocks: list[tuple[str, object]], tmp_dir: Path) -> None:
    doc = DocxDocument()

    # Configure A4 page & margins (2.2cm top/bottom, 2.5cm left, 2.0cm right)
    section = doc.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.0)
    section.different_first_page_header_footer = True

    header = section.header
    hp = header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run("CHỦ ĐỀ 06: TÍCH HỢP ĐỒNG BỘ (REST) VÀ BẤT ĐỒNG BỘ (RABBITMQ) — NHÓM 05")
    hr.font.name = "Times New Roman"
    hr.font.size = Pt(9.0)
    hr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    _add_page_number_footer(section)

    # Normal & Heading styles (Times New Roman Unicode standard)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    normal.paragraph_format.line_spacing = 1.3

    for lvl, sz, color_rgb, sp_before, sp_after in (
        (1, 16, RGBColor(0x0F, 0x17, 0x2A), 16, 8),
        (2, 14, RGBColor(0x1E, 0x3A, 0x8A), 14, 6),
        (3, 12.5, RGBColor(0x0F, 0x17, 0x2A), 10, 4),
    ):
        st = doc.styles[f"Heading {lvl}"]
        st.font.name = "Times New Roman"
        st.font.size = Pt(sz)
        st.font.bold = True
        st.font.color.rgb = color_rgb
        st.paragraph_format.space_before = Pt(sp_before)
        st.paragraph_format.space_after = Pt(sp_after)

    # ---------------- Cover Page (PTIT Standard Template) ----------------
    def _add_cover_p(text: str, size_pt: float, *, bold: bool = False, color: RGBColor | None = None, sb: float = 0, sa: float = 0):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(sb)
        p.paragraph_format.space_after = Pt(sa)
        r = p.add_run(text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(size_pt)
        r.bold = bold
        if color is not None:
            r.font.color.rgb = color
        return p

    ptit_blue = RGBColor(0x1F, 0x4E, 0x79)

    _add_cover_p("HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG", 14, bold=True, sb=16, sa=3)
    _add_cover_p("VIỆN KHOA HỌC KỸ THUẬT BƯU ĐIỆN", 13, bold=True, sb=0, sa=4)
    _add_cover_p("--------oOo--------", 12, bold=False, sb=1, sa=11)

    if LOGO_PTIT.exists():
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_logo.paragraph_format.space_before = Pt(4)
        p_logo.paragraph_format.space_after = Pt(14)
        p_logo.add_run().add_picture(str(LOGO_PTIT), width=Cm(4.11), height=Cm(5.21))

    _add_cover_p("BÁO CÁO NHÓM BÀI TẬP LỚN", 19, bold=True, color=ptit_blue, sb=6, sa=4)
    _add_cover_p("HỌC PHẦN: NHẬP MÔN TÍCH HỢP HỆ THỐNG", 14, bold=True, sb=0, sa=12)
    _add_cover_p("CHỦ ĐỀ 06", 13, bold=True, color=ptit_blue, sb=2, sa=3)
    _add_cover_p(
        "SO SÁNH TÍCH HỢP ĐỒNG BỘ (REST API) VÀ BẤT ĐỒNG BỘ (RABBITMQ)\nTHÔNG QUA MIDDLEWARE",
        14,
        bold=True,
        sb=0,
        sa=18,
    )

    # Borderless centered 2-column group info table (matches PTIT cover template)
    cover_rows_data = [
        ("Giảng viên hướng dẫn:", "Nguyễn Huy Trung"),
        ("Nhóm / Chủ đề:", "Nhóm 05 – Chủ đề 06"),
        ("Bài toán thực nghiệm:", "Academic ↔ Finance (6 Docker Containers)"),
        ("Kiến trúc & Academic:", "Vũ Thị Diệu Linh – B24DCCC181"),
        ("RabbitMQ & Finance:", "Đoàn Vũ Phúc – B24DCCC226"),
        ("Monitor, QA & Báo cáo:", "Trần Lê Minh Đức – B24DCCC073"),
    ]
    cover_tbl = doc.add_table(rows=len(cover_rows_data), cols=2)
    cover_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_pr = cover_tbl._tbl.tblPr
    tbl_borders = parse_xml(
        f"<w:tblBorders {nsdecls('w')}>"
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
    )
    tbl_pr.append(tbl_borders)

    col_widths_cm = (Cm(5.6), Cm(8.9))
    for idx, (k, v) in enumerate(cover_rows_data):
        row_cells = cover_tbl.rows[idx].cells
        for c_i, txt_val in enumerate((k, v)):
            row_cells[c_i].width = col_widths_cm[c_i]
            _set_cell_margins(row_cells[c_i], top=60, bottom=60, left=80, right=80)
            cp = row_cells[c_i].paragraphs[0]
            cp.paragraph_format.space_before = Pt(0)
            cp.paragraph_format.space_after = Pt(2)
            r = cp.add_run(txt_val)
            r.font.name = "Times New Roman"
            r.font.size = Pt(13)
            r.bold = c_i == 0

    _add_cover_p("HÀ NỘI – 2026", 13, bold=True, sb=42, sa=0)

    doc.add_page_break()

    # ---------------- Abstract, Keywords & Abbreviations ----------------
    abs_h = doc.add_paragraph("TÓM TẮT", style="Heading 1")
    abs_h.paragraph_format.space_before = Pt(0)
    p_abs = doc.add_paragraph()
    p_abs.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_abs.paragraph_format.space_after = Pt(8)
    _add_docx_runs(p_abs, ABSTRACT_TEXT, base_size_pt=12.0)

    p_kw = doc.add_paragraph()
    p_kw.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_kw.paragraph_format.space_after = Pt(6)
    _add_docx_runs(p_kw, f"**Từ khóa:** *{KEYWORDS_TEXT}*", base_size_pt=11.5)

    p_links = doc.add_paragraph()
    p_links.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_links.paragraph_format.space_after = Pt(12)
    _add_docx_runs(
        p_links,
        f"**Mã nguồn GitHub:** {GITHUB_REPO_URL}\n**Video Demo thực nghiệm:** {DEMO_VIDEO_URL}",
        base_size_pt=10.5,
        base_color=RGBColor(0x1F, 0x4E, 0x79),
    )

    abb_h = doc.add_paragraph("DANH MỤC TỪ VIẾT TẮT", style="Heading 1")
    abb_h.paragraph_format.space_before = Pt(6)
    abb_tbl = doc.add_table(rows=len(ABBREVIATIONS_ROWS) + 1, cols=2)
    abb_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(abb_tbl, "CBD5E1")
    for c_i, htxt in enumerate(("Từ viết tắt", "Giải thích đầy đủ")):
        cell = abb_tbl.rows[0].cells[c_i]
        cell.width = Cm(3.4) if c_i == 0 else Cm(13.2)
        _set_cell_shading(cell, "1F4E79")
        _set_cell_margins(cell, top=70, bottom=70, left=100, right=100)
        cp = cell.paragraphs[0]
        cp.paragraph_format.space_after = Pt(0)
        _add_docx_runs(cp, htxt, base_size_pt=10.5, base_color=RGBColor(0xFF, 0xFF, 0xFF), force_bold=True)
    for r_i, (k, v) in enumerate(ABBREVIATIONS_ROWS, start=1):
        for c_i, val in enumerate((k, v)):
            cell = abb_tbl.rows[r_i].cells[c_i]
            cell.width = Cm(3.4) if c_i == 0 else Cm(13.2)
            _set_cell_shading(cell, "F8FAFC" if r_i % 2 == 0 else "FFFFFF")
            _set_cell_margins(cell, top=55, bottom=55, left=100, right=100)
            cp = cell.paragraphs[0]
            cp.paragraph_format.space_after = Pt(0)
            _add_docx_runs(cp, val, base_size_pt=10.5, force_bold=(c_i == 0))

    doc.add_page_break()

    # ---------------- Table of Contents & List of Figures ----------------
    toc_h = doc.add_paragraph()
    toc_h.paragraph_format.space_before = Pt(0)
    toc_h.paragraph_format.space_after = Pt(8)
    _add_docx_runs(toc_h, "MỤC LỤC TỔNG QUÁT", base_size_pt=16.0, base_color=RGBColor(0x0F, 0x17, 0x2A), force_bold=True)
    _add_word_toc_field(doc)

    # List of Figures
    fig_captions = [b_val[2] for b_type, b_val in blocks if b_type == "image" and b_val[2]]
    if fig_captions:
        fh = doc.add_paragraph("DANH MỤC HÌNH VẼ VÀ BIỂU ĐỒ THỰC NGHIỆM", style="Heading 2")
        fh.paragraph_format.space_before = Pt(14)
        for cap in fig_captions:
            fp = doc.add_paragraph()
            fp.paragraph_format.left_indent = Cm(0.5)
            fp.paragraph_format.space_after = Pt(2)
            _add_docx_runs(fp, f"• {cap}", base_size_pt=9.8, base_color=RGBColor(0x33, 0x41, 0x55))

    # ---------------- Body Content ----------------
    first_h1_seen = False
    max_content_width_cm = 16.4

    for b_type, b_val in blocks:
        if b_type == "heading":
            lvl, h_txt = b_val
            if h_txt.startswith("BÁO CÁO BÀI TẬP LỚN"):
                continue
            if lvl == 1:
                doc.add_page_break()
                first_h1_seen = True
            elif not first_h1_seen:
                continue
            style_name = f"Heading {min(lvl, 3)}"
            hp = doc.add_paragraph(style=style_name)
            _add_docx_runs(hp, h_txt, base_size_pt={1: 15.5, 2: 13.0, 3: 11.5}.get(lvl, 11.0), force_bold=True)

        elif not first_h1_seen:
            # Skip metadata bullets before CHƯƠNG 1 (already on Cover Page)
            continue

        elif b_type == "para":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.22
            _add_docx_runs(p, b_val, base_size_pt=10.8)

        elif b_type == "list_item":
            sub_lvl, is_num, marker, item_txt = b_val
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Cm(0.75 + sub_lvl * 0.65)
            p.paragraph_format.first_line_indent = Cm(-0.45)
            p.paragraph_format.space_after = Pt(3.5)
            p.paragraph_format.line_spacing = 1.2
            prefix = f"{marker} " if is_num else "• "
            r_pre = p.add_run(prefix)
            r_pre.bold = is_num
            r_pre.font.name = "Times New Roman"
            r_pre.font.size = Pt(10.8)
            _add_docx_runs(p, item_txt, base_size_pt=10.8)

        elif b_type == "quote":
            # Styled callout box (single-cell table with left accent border & light slate/amber tint)
            qtbl = doc.add_table(rows=1, cols=1)
            qtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            cell = qtbl.cell(0, 0)
            cell.width = Cm(max_content_width_cm)
            _set_cell_shading(cell, "F8FAFC")
            _set_cell_margins(cell, top=100, bottom=100, left=180, right=140)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_pr.append(
                parse_xml(
                    f'<w:tcBorders {nsdecls("w")}>'
                    f'<w:left w:val="single" w:sz="18" w:space="0" w:color="2563EB"/>'
                    f'<w:top w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
                    f'<w:right w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
                    f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
                    f"</w:tcBorders>"
                )
            )
            qtbl.rows[0]._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            qp = cell.paragraphs[0]
            qp.paragraph_format.space_after = Pt(0)
            qp.paragraph_format.line_spacing = 1.18
            _add_docx_runs(qp, b_val, base_size_pt=10.0, base_color=RGBColor(0x33, 0x41, 0x55))
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(4)

        elif b_type == "code":
            _, code_str = b_val
            ctbl = doc.add_table(rows=1, cols=1)
            ctbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            cell = ctbl.cell(0, 0)
            cell.width = Cm(max_content_width_cm)
            _set_cell_shading(cell, "F1F5F9")
            _set_cell_margins(cell, top=90, bottom=90, left=140, right=140)
            _set_table_borders(ctbl, "CBD5E1")
            cp = cell.paragraphs[0]
            cp.paragraph_format.space_after = Pt(0)
            cp.paragraph_format.line_spacing = 1.12
            cr = cp.add_run(code_str)
            cr.font.name = "Consolas"
            cr.font.size = Pt(8.8)
            cr.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(4)

        elif b_type == "table":
            rows_data: list[list[str]] = b_val
            n_cols = len(rows_data[0])
            # Proportional column widths based on max text length per column (clamped cleanly)
            col_weights = []
            for c_idx in range(n_cols):
                max_len = max(len(r[c_idx]) for r in rows_data)
                col_weights.append(max(10.0, min(float(max_len), 52.0)))
            total_w = sum(col_weights)
            col_cm = [max_content_width_cm * (w / total_w) for w in col_weights]

            tbl = doc.add_table(rows=len(rows_data), cols=n_cols)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            _set_table_borders(tbl, "CBD5E1")

            font_pt = 8.6 if n_cols >= 7 else (9.2 if n_cols >= 5 else 9.8)
            for r_idx, r_vals in enumerate(rows_data):
                tr = tbl.rows[r_idx]
                if r_idx == 0:
                    tr_pr = tr._tr.get_or_add_trPr()
                    tr_pr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
                bg = "1E293B" if r_idx == 0 else ("F8FAFC" if r_idx % 2 == 0 else "FFFFFF")
                txt_col = RGBColor(0xFF, 0xFF, 0xFF) if r_idx == 0 else RGBColor(0x1E, 0x29, 0x3B)
                for c_idx, val in enumerate(r_vals):
                    cell = tr.cells[c_idx]
                    cell.width = Cm(col_cm[c_idx])
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    _set_cell_shading(cell, bg)
                    _set_cell_margins(cell, top=65, bottom=65, left=85, right=85)
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.space_after = Pt(0)
                    cp.paragraph_format.line_spacing = 1.12
                    _add_docx_runs(
                        cp,
                        val,
                        base_size_pt=font_pt,
                        base_color=txt_col,
                        force_bold=(r_idx == 0),
                    )
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(5)

        elif b_type == "image":
            alt, rel_path, caption = b_val
            png_path = _resolve_image_to_png(rel_path, tmp_dir)
            if png_path and png_path.exists():
                with PilImage.open(png_path) as im:
                    w_px, h_px = im.size
                aspect = h_px / max(1, w_px)
                target_w_in = min(6.35, 4.6 / max(0.35, aspect))
                ip = doc.add_paragraph()
                ip.alignment = WD_ALIGN_PARAGRAPH.CENTER
                ip.paragraph_format.space_before = Pt(6)
                ip.paragraph_format.space_after = Pt(3)
                ip.paragraph_format.keep_with_next = True
                ip.add_run().add_picture(str(png_path), width=Inches(target_w_in))

                cap_txt = caption or alt
                if cap_txt:
                    cp = doc.add_paragraph()
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    cp.paragraph_format.space_after = Pt(8)
                    _add_docx_runs(cp, cap_txt, base_size_pt=9.5, base_color=RGBColor(0x47, 0x55, 0x69))
                    for r in cp.runs:
                        r.italic = True

    doc.save(str(OUT_DOCX))


# =============================================================================
# PDF Builder (ReportLab Platypus + Registered Arial/Consolas UTF-8 Fonts + 2-Pass TOC)
# =============================================================================

def _register_pdf_fonts() -> None:
    fonts_dir = Path(r"C:\Windows\Fonts")
    pdfmetrics.registerFont(TTFont("ArialVN", str(fonts_dir / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("ArialVN-Bold", str(fonts_dir / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("ArialVN-Italic", str(fonts_dir / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("ArialVN-BoldItalic", str(fonts_dir / "arialbi.ttf")))
    pdfmetrics.registerFontFamily(
        "ArialVN",
        normal="ArialVN",
        bold="ArialVN-Bold",
        italic="ArialVN-Italic",
        boldItalic="ArialVN-BoldItalic",
    )
    pdfmetrics.registerFont(TTFont("ConsolasVN", str(fonts_dir / "consola.ttf")))
    pdfmetrics.registerFont(TTFont("ConsolasVN-Bold", str(fonts_dir / "consolab.ttf")))
    pdfmetrics.registerFont(TTFont("TimesVN", str(fonts_dir / "times.ttf")))
    pdfmetrics.registerFont(TTFont("TimesVN-Bold", str(fonts_dir / "timesbd.ttf")))
    pdfmetrics.registerFont(TTFont("TimesVN-Italic", str(fonts_dir / "timesi.ttf")))
    pdfmetrics.registerFont(TTFont("TimesVN-BoldItalic", str(fonts_dir / "timesbi.ttf")))
    pdfmetrics.registerFontFamily(
        "TimesVN",
        normal="TimesVN",
        bold="TimesVN-Bold",
        italic="TimesVN-Italic",
        boldItalic="TimesVN-BoldItalic",
    )


def _to_rl_markup(text: str, *, code_color: str = "#0f172a") -> str:
    parts: list[str] = []
    for kind, val in _iter_inline_tokens(text):
        esc_val = html.escape(val)
        if kind == "code":
            parts.append(f'<font name="ConsolasVN" color="{code_color}">{esc_val}</font>')
        elif kind == "bold":
            parts.append(f"<b>{esc_val}</b>")
        elif kind == "italic":
            parts.append(f"<i>{esc_val}</i>")
        elif kind == "bold_italic":
            parts.append(f"<b><i>{esc_val}</i></b>")
        else:
            parts.append(esc_val)
    return "".join(parts)


class _NumberedReportCanvas(rl_canvas.Canvas):
    """Two-pass canvas rendering running header and 'Trang X / Y' footer on content pages."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if self._pageNumber > 1:
                self._draw_header_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_header_footer(self, total_pages: int) -> None:
        w, h = A4
        self.saveState()
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.5)
        self.line(2.0 * cm, h - 1.55 * cm, w - 1.8 * cm, h - 1.55 * cm)
        self.line(2.0 * cm, 1.55 * cm, w - 1.8 * cm, 1.55 * cm)

        self.setFont("TimesVN", 8.8)
        self.setFillColor(colors.HexColor("#64748b"))
        self.drawRightString(
            w - 1.8 * cm,
            h - 1.35 * cm,
            "CHỦ ĐỀ 06: TÍCH HỢP ĐỒNG BỘ (REST) VÀ BẤT ĐỒNG BỘ (RABBITMQ) — NHÓM 05",
        )
        self.drawString(2.0 * cm, 1.12 * cm, "BTL Nhập môn Tích hợp Hệ thống — Nhóm 05")
        self.drawRightString(w - 1.8 * cm, 1.12 * cm, f"Trang {self._pageNumber} / {total_pages}")
        self.restoreState()


class _ReportDocTemplate:
    """Wrapper around SimpleDocTemplate feeding Heading 1/2/3 into ReportLab TableOfContents."""


def build_pdf(blocks: list[tuple[str, object]], tmp_dir: Path) -> int:
    from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate

    _register_pdf_fonts()
    page_w, page_h = A4
    left_m, right_m, top_m, bot_m = 2.0 * cm, 1.8 * cm, 2.0 * cm, 2.0 * cm
    usable_w = page_w - left_m - right_m

    class _AcademicDocTemplate(BaseDocTemplate):
        def afterFlowable(self, flowable):
            if isinstance(flowable, RLParagraph):
                st_name = flowable.style.name
                if st_name in ("H1", "H2", "H3"):
                    lvl = {"H1": 0, "H2": 1, "H3": 2}[st_name]
                    key = f"sec_{ id(flowable) }"
                    self.canv.bookmarkPage(key)
                    plain_txt = re.sub(r"<[^>]+>", "", flowable.getPlainText())
                    self.canv.addOutlineEntry(plain_txt, key, level=lvl, closed=(lvl >= 1))
                    self.notify("TOCEntry", (lvl, plain_txt, self.page, key))

    doc = _AcademicDocTemplate(
        str(OUT_PDF),
        pagesize=A4,
        leftMargin=left_m,
        rightMargin=right_m,
        topMargin=top_m,
        bottomMargin=bot_m,
        title="Báo cáo BTL Nhập môn Tích hợp Hệ thống — Nhóm 05 (Chủ đề 06)",
        author="Nhóm 05 (Linh, Phúc, Đức)",
    )
    frame = Frame(left_m, bot_m, usable_w, page_h - top_m - bot_m, id="main_frame")
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame])])

    base_styles = getSampleStyleSheet()
    st_body = ParagraphStyle(
        "BodyVN",
        parent=base_styles["Normal"],
        fontName="TimesVN",
        fontSize=10.8,
        leading=15.5,
        textColor=colors.HexColor("#1e293b"),
        alignment=TA_JUSTIFY,
        spaceAfter=5.5,
    )
    st_h1 = ParagraphStyle(
        "H1",
        parent=st_body,
        fontName="TimesVN-Bold",
        fontSize=15.5,
        leading=21.0,
        textColor=colors.HexColor("#0f172a"),
        alignment=TA_LEFT,
        spaceBefore=6,
        spaceAfter=9,
        keepWithNext=True,
    )
    st_h2 = ParagraphStyle(
        "H2",
        parent=st_body,
        fontName="TimesVN-Bold",
        fontSize=13.0,
        leading=17.5,
        textColor=colors.HexColor("#1F4E79"),
        alignment=TA_LEFT,
        spaceBefore=11,
        spaceAfter=6,
        keepWithNext=True,
    )
    st_h3 = ParagraphStyle(
        "H3",
        parent=st_body,
        fontName="TimesVN-Bold",
        fontSize=11.5,
        leading=15.5,
        textColor=colors.HexColor("#0f172a"),
        alignment=TA_LEFT,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True,
    )
    st_quote = ParagraphStyle(
        "QuoteVN",
        parent=st_body,
        fontSize=10.0,
        leading=14.5,
        textColor=colors.HexColor("#334155"),
        alignment=TA_JUSTIFY,
        spaceAfter=0,
    )
    st_code = ParagraphStyle(
        "CodeVN",
        fontName="ConsolasVN",
        fontSize=8.0,
        leading=10.8,
        textColor=colors.HexColor("#0f172a"),
    )
    st_caption = ParagraphStyle(
        "CapVN",
        parent=st_body,
        fontName="TimesVN-Italic",
        fontSize=9.8,
        leading=13.5,
        textColor=colors.HexColor("#475569"),
        alignment=TA_CENTER,
        spaceBefore=3,
        spaceAfter=9,
    )

    story: list = []

    # ---------------- Cover Page (PTIT Standard Template) ----------------
    ptit_navy = colors.HexColor("#1F4E79")
    story.append(Spacer(1, 0.55 * cm))
    story.append(
        RLParagraph(
            "<b>HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG</b>",
            ParagraphStyle("CovUni1", fontName="TimesVN-Bold", fontSize=14.0, leading=19, alignment=TA_CENTER, textColor=colors.black, spaceAfter=3),
        )
    )
    story.append(
        RLParagraph(
            "<b>VIỆN KHOA HỌC KỸ THUẬT BƯU ĐIỆN</b>",
            ParagraphStyle("CovUni2", fontName="TimesVN-Bold", fontSize=13.0, leading=18, alignment=TA_CENTER, textColor=colors.black, spaceAfter=4),
        )
    )
    story.append(
        RLParagraph(
            "--------oOo--------",
            ParagraphStyle("CovSep", fontName="TimesVN", fontSize=12.0, leading=16, alignment=TA_CENTER, textColor=colors.black, spaceAfter=14),
        )
    )
    if LOGO_PTIT.exists():
        logo_img = RLImage(str(LOGO_PTIT), width=4.11 * cm, height=5.21 * cm)
        logo_img.hAlign = "CENTER"
        story.append(logo_img)
        story.append(Spacer(1, 0.65 * cm))
    else:
        story.append(Spacer(1, 1.0 * cm))
    story.append(
        RLParagraph(
            "<b>BÁO CÁO NHÓM BÀI TẬP LỚN</b>",
            ParagraphStyle("CovMain", fontName="TimesVN-Bold", fontSize=19.0, leading=25, alignment=TA_CENTER, textColor=ptit_navy, spaceAfter=5),
        )
    )
    story.append(
        RLParagraph(
            "<b>HỌC PHẦN: NHẬP MÔN TÍCH HỢP HỆ THỐNG</b>",
            ParagraphStyle("CovCourse", fontName="TimesVN-Bold", fontSize=14.0, leading=20, alignment=TA_CENTER, textColor=colors.black, spaceAfter=14),
        )
    )
    story.append(
        RLParagraph(
            "<b>CHỦ ĐỀ 06</b>",
            ParagraphStyle("CovTopicNo", fontName="TimesVN-Bold", fontSize=13.0, leading=18, alignment=TA_CENTER, textColor=ptit_navy, spaceAfter=4),
        )
    )
    story.append(
        RLParagraph(
            "<b>SO SÁNH TÍCH HỢP ĐỒNG BỘ (REST API) VÀ BẤT ĐỒNG BỘ (RABBITMQ)<br/>THÔNG QUA MIDDLEWARE</b>",
            ParagraphStyle("CovTitle", fontName="TimesVN-Bold", fontSize=14.0, leading=20, alignment=TA_CENTER, textColor=colors.black, spaceAfter=22),
        )
    )

    cov_lbl_st = ParagraphStyle("CovLbl", fontName="TimesVN-Bold", fontSize=13.0, leading=18.5, textColor=colors.black)
    cov_val_st = ParagraphStyle("CovVal", fontName="TimesVN", fontSize=13.0, leading=18.5, textColor=colors.black)
    cov_data = [
        [RLParagraph("Giảng viên hướng dẫn:", cov_lbl_st), RLParagraph("Nguyễn Huy Trung", cov_val_st)],
        [RLParagraph("Nhóm / Chủ đề:", cov_lbl_st), RLParagraph("Nhóm 05 – Chủ đề 06", cov_val_st)],
        [RLParagraph("Bài toán thực nghiệm:", cov_lbl_st), RLParagraph("Academic ↔ Finance (6 Docker Containers)", cov_val_st)],
        [RLParagraph("Kiến trúc &amp; Academic:", cov_lbl_st), RLParagraph("Vũ Thị Diệu Linh – B24DCCC181", cov_val_st)],
        [RLParagraph("RabbitMQ &amp; Finance:", cov_lbl_st), RLParagraph("Đoàn Vũ Phúc – B24DCCC226", cov_val_st)],
        [RLParagraph("Monitor, QA &amp; Báo cáo:", cov_lbl_st), RLParagraph("Trần Lê Minh Đức – B24DCCC073", cov_val_st)],
    ]
    cov_tbl = RLTable(cov_data, colWidths=[5.6 * cm, 8.9 * cm])
    cov_tbl.hAlign = "CENTER"
    cov_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(cov_tbl)
    story.append(Spacer(1, 1.5 * cm))
    story.append(
        RLParagraph(
            "<b>HÀ NỘI – 2026</b>",
            ParagraphStyle("CovDate", fontName="TimesVN-Bold", fontSize=13.0, alignment=TA_CENTER, textColor=colors.black),
        )
    )
    story.append(PageBreak())

    # ---------------- Abstract, Keywords & Abbreviations ----------------
    story.append(RLParagraph("TÓM TẮT", st_h1))
    story.append(HRFlowable(width="100%", thickness=1.0, color=colors.HexColor("#cbd5e1"), spaceAfter=8))
    story.append(RLParagraph(html.escape(ABSTRACT_TEXT), st_body))
    story.append(
        RLParagraph(
            f"<b>Từ khóa:</b> <i>{html.escape(KEYWORDS_TEXT)}</i>",
            ParagraphStyle("KwVN", parent=st_body, spaceBefore=4, spaceAfter=6),
        )
    )
    story.append(
        RLParagraph(
            f'<b>Mã nguồn GitHub:</b> <a href="{GITHUB_REPO_URL}" color="#1F4E79"><u>{GITHUB_REPO_URL}</u></a><br/>'
            f'<b>Video Demo thực nghiệm:</b> <a href="{DEMO_VIDEO_URL}" color="#1F4E79"><u>{DEMO_VIDEO_URL}</u></a>',
            ParagraphStyle("LinksVN", parent=st_body, fontSize=10.0, leading=14.5, alignment=TA_LEFT, spaceBefore=0, spaceAfter=10),
        )
    )

    story.append(RLParagraph("DANH MỤC TỪ VIẾT TẮT", st_h1))
    story.append(HRFlowable(width="100%", thickness=1.0, color=colors.HexColor("#cbd5e1"), spaceAfter=8))
    abb_th_st = ParagraphStyle("AbbTH", fontName="TimesVN-Bold", fontSize=9.8, leading=13.5, textColor=colors.white)
    abb_td_st = ParagraphStyle("AbbTD", fontName="TimesVN", fontSize=9.6, leading=13.5, textColor=colors.HexColor("#1e293b"))
    abb_rows = [[RLParagraph("Từ viết tắt", abb_th_st), RLParagraph("Giải thích đầy đủ", abb_th_st)]]
    for k, v in ABBREVIATIONS_ROWS:
        abb_rows.append([RLParagraph(f"<b>{html.escape(k)}</b>", abb_td_st), RLParagraph(html.escape(v), abb_td_st)])
    abb_tbl = RLTable(abb_rows, colWidths=[3.4 * cm, usable_w - 3.4 * cm], repeatRows=1)
    abb_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(abb_tbl)
    story.append(PageBreak())

    # ---------------- Auto-Numbered Table of Contents ----------------
    story.append(
        RLParagraph(
            "MỤC LỤC TỔNG QUÁT",
            ParagraphStyle("TOCTitle", fontName="TimesVN-Bold", fontSize=15.5, leading=21, textColor=colors.HexColor("#0f172a"), spaceAfter=10),
        )
    )
    toc = RLTableOfContents()
    toc.levelStyles = [
        ParagraphStyle("TOCLvl0", fontName="TimesVN-Bold", fontSize=10.8, leading=15.5, leftIndent=0, firstLineIndent=0, spaceBefore=4, textColor=colors.HexColor("#0f172a")),
        ParagraphStyle("TOCLvl1", fontName="TimesVN", fontSize=10.0, leading=14.0, leftIndent=14, firstLineIndent=0, spaceBefore=1, textColor=colors.HexColor("#334155")),
        ParagraphStyle("TOCLvl2", fontName="TimesVN", fontSize=9.4, leading=13.0, leftIndent=28, firstLineIndent=0, spaceBefore=0, textColor=colors.HexColor("#475569")),
    ]
    story.append(toc)

    # ---------------- Body Blocks ----------------
    first_h1_seen = False

    for b_type, b_val in blocks:
        if b_type == "heading":
            lvl, h_txt = b_val
            if h_txt.startswith("BÁO CÁO BÀI TẬP LỚN"):
                continue
            if lvl == 1:
                story.append(PageBreak())
                first_h1_seen = True
                story.append(RLParagraph(_to_rl_markup(h_txt), st_h1))
                story.append(HRFlowable(width="100%", thickness=1.0, color=colors.HexColor("#cbd5e1"), spaceAfter=8))
            elif first_h1_seen:
                st = st_h2 if lvl == 2 else st_h3
                story.append(RLParagraph(_to_rl_markup(h_txt), st))

        elif not first_h1_seen:
            continue

        elif b_type == "para":
            story.append(RLParagraph(_to_rl_markup(b_val), st_body))

        elif b_type == "list_item":
            sub_lvl, is_num, marker, item_txt = b_val
            bullet_prefix = f"<b>{html.escape(marker)}</b> " if is_num else "• "
            li_st = ParagraphStyle(
                f"LI_{sub_lvl}",
                parent=st_body,
                leftIndent=14 + sub_lvl * 14,
                firstLineIndent=-9,
                spaceAfter=3.5,
            )
            story.append(RLParagraph(bullet_prefix + _to_rl_markup(item_txt), li_st))

        elif b_type == "quote":
            q_para = RLParagraph(_to_rl_markup(b_val), st_quote)
            q_tbl = RLTable([[q_para]], colWidths=[usable_w])
            q_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor("#2563eb")),
                        ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                    ]
                )
            )
            story.append(q_tbl)
            story.append(Spacer(1, 5))

        elif b_type == "code":
            _, code_str = b_val
            # Soft-wrap lines > 94 chars so wide SQL/bash commands never overflow right margin
            wrapped_lines: list[str] = []
            for raw_ln in code_str.splitlines():
                while len(raw_ln) > 94:
                    wrapped_lines.append(raw_ln[:94] + " ↩")
                    raw_ln = "    " + raw_ln[94:]
                wrapped_lines.append(raw_ln)
            pre = Preformatted("\n".join(wrapped_lines), st_code)
            c_tbl = RLTable([[pre]], colWidths=[usable_w])
            c_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
                        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(c_tbl)
            story.append(Spacer(1, 5))

        elif b_type == "table":
            rows_data: list[list[str]] = b_val
            n_cols = len(rows_data[0])
            font_sz = 7.4 if n_cols >= 8 else (8.0 if n_cols >= 6 else (8.6 if n_cols >= 4 else 9.2))
            lead_sz = font_sz + 3.0
            th_st = ParagraphStyle("TH", fontName="TimesVN-Bold", fontSize=font_sz, leading=lead_sz, textColor=colors.white, alignment=TA_LEFT)
            td_st = ParagraphStyle("TD", fontName="TimesVN", fontSize=font_sz, leading=lead_sz, textColor=colors.HexColor("#1e293b"), alignment=TA_LEFT)

            col_weights = []
            for c_idx in range(n_cols):
                max_len = max(len(r[c_idx]) for r in rows_data)
                col_weights.append(max(9.0, min(float(max_len), 48.0)))
            tot_w = sum(col_weights)
            col_widths = [usable_w * (w / tot_w) for w in col_weights]

            rl_rows = []
            for r_idx, r_vals in enumerate(rows_data):
                st_cell = th_st if r_idx == 0 else td_st
                c_col = "#ffffff" if r_idx == 0 else "#0f172a"
                rl_rows.append([RLParagraph(_to_rl_markup(v, code_color=c_col), st_cell) for v in r_vals])

            t = RLTable(rl_rows, colWidths=col_widths, repeatRows=1)
            cmds = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
            for r_i in range(1, len(rl_rows)):
                bg_c = colors.HexColor("#f8fafc") if r_i % 2 == 0 else colors.white
                cmds.append(("BACKGROUND", (0, r_i), (-1, r_i), bg_c))
            t.setStyle(TableStyle(cmds))
            story.append(t)
            story.append(Spacer(1, 6))

        elif b_type == "image":
            alt, rel_path, caption = b_val
            png_path = _resolve_image_to_png(rel_path, tmp_dir)
            if png_path and png_path.exists():
                with PilImage.open(png_path) as im:
                    w_px, h_px = im.size
                aspect = h_px / max(1, w_px)
                img_w = min(usable_w * 0.96, (11.5 * cm) / max(0.35, aspect))
                img_h = img_w * aspect
                rl_img = RLImage(str(png_path), width=img_w, height=img_h)
                rl_img.hAlign = "CENTER"
                flow_items = [Spacer(1, 4), rl_img]
                cap_txt = caption or alt
                if cap_txt:
                    flow_items.append(RLParagraph(_to_rl_markup(cap_txt), st_caption))
                story.append(KeepTogether(flow_items))

    doc.multiBuild(story, canvasmaker=_NumberedReportCanvas)
    with fitz.open(str(OUT_PDF)) as pdf_check:
        return len(pdf_check)


def main() -> None:
    master_md = _harmonize_chapters()
    OUT_MD.write_text(master_md, encoding="utf-8", newline="\n")
    blocks = _parse_blocks(master_md)
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp_dir = Path(tmp_str)
        build_docx(blocks, tmp_dir)
        pdf_pages = build_pdf(blocks, tmp_dir)
    print(f"Generated {OUT_MD.relative_to(REPO_ROOT)} ({len(master_md):,} chars)")
    print(f"Generated {OUT_DOCX.relative_to(REPO_ROOT)} ({OUT_DOCX.stat().st_size:,} bytes)")
    print(f"Generated {OUT_PDF.relative_to(REPO_ROOT)} ({OUT_PDF.stat().st_size:,} bytes, {pdf_pages} pages)")


if __name__ == "__main__":
    main()
