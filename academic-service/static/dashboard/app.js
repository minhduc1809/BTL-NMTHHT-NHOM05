(() => {
  'use strict';

  const POLL_INTERVAL_MS = 1000;
  let pollEnabled = true;
  let pollTimer = null;
  let isPolling = false;
  let currentFilter = 'ALL';
  let latestOverview = null;
  let studentCounter = 1;
  let configPatchInFlight = false;
  let delayDebounce = null;
  let invoicesOpen = false;

  const $ = (id) => document.getElementById(id);

  function esc(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtMs(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    return Number(val).toFixed(1);
  }

  function fmtVnd(val) {
    const num = Number(val);
    if (Number.isNaN(num)) return esc(val);
    return num.toLocaleString('vi-VN') + ' ₫';
  }

  function fmtShortTime(iso) {
    if (!iso) return '—';
    const idx = iso.indexOf('T');
    return idx >= 0 ? iso.slice(idx + 1) : iso;
  }

  function showToast(message, tone = 'info') {
    const box = $('toast-box');
    const msg = $('toast-msg');
    const styles = {
      info: 'border-blue-200 bg-blue-50 text-blue-900',
      success: 'border-emerald-200 bg-emerald-50 text-emerald-900',
      warn: 'border-amber-300 bg-amber-50 text-amber-950',
      error: 'border-rose-300 bg-rose-50 text-rose-900',
    };
    box.className = `rounded-xl border px-4 py-2.5 text-xs sm:text-sm font-medium flex items-center justify-between gap-3 ${styles[tone] || styles.info}`;
    msg.textContent = message;
    box.classList.remove('hidden');
  }

  function setLed(el, label, state) {
    const map = {
      online: ['bg-emerald-50 text-emerald-700 border-emerald-200', 'bg-emerald-500 pulse-dot'],
      offline: ['bg-rose-50 text-rose-700 border-rose-300', 'bg-rose-600'],
      warn: ['bg-amber-50 text-amber-800 border-amber-300', 'bg-amber-500'],
    };
    const [pillCls, dotCls] = map[state] || map.offline;
    el.className = `inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${pillCls}`;
    el.innerHTML = `<span class="w-2 h-2 rounded-full ${dotCls}"></span>${esc(label)}`;
  }

  function statusBadge(status) {
    const styles = {
      COMPLETED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      PROCESSED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      QUEUED: 'bg-amber-50 text-amber-800 border-amber-200',
      PENDING: 'bg-slate-100 text-slate-600 border-slate-200',
      DUPLICATE_SKIPPED: 'bg-teal-50 text-teal-800 border-teal-300',
      CRASH_BEFORE_ACK: 'bg-orange-50 text-orange-800 border-orange-300',
      TRANSIENT_RETRY: 'bg-violet-50 text-violet-800 border-violet-300',
      VALIDATION_REJECTED: 'bg-rose-50 text-rose-700 border-rose-300',
      TIMEOUT: 'bg-rose-50 text-rose-700 border-rose-300',
      CONNECTION_REFUSED: 'bg-rose-50 text-rose-700 border-rose-300',
      HTTP_4XX: 'bg-rose-50 text-rose-700 border-rose-300',
      HTTP_5XX: 'bg-rose-50 text-rose-700 border-rose-300',
      PUBLISH_FAILED: 'bg-rose-100 text-rose-800 border-rose-400',
    };
    const cls = styles[status] || 'bg-slate-100 text-slate-700 border-slate-200';
    return `<span class="inline-flex items-center px-2 py-0.5 rounded-md border text-[11px] font-semibold mono ${cls}">${esc(status)}</span>`;
  }

  function renderOverview(data) {
    latestOverview = data;

    // 1. LEDs
    setLed($('led-academic'), data.academic_online ? 'Academic: ONLINE' : 'Academic: DB ERR', data.academic_online ? 'online' : 'offline');
    setLed($('led-finance'), data.finance_online ? 'Finance: ONLINE' : 'Finance: OFFLINE', data.finance_online ? 'online' : 'offline');
    setLed($('led-rabbitmq'), data.rabbitmq_online ? 'RabbitMQ: ONLINE' : 'RabbitMQ: OFFLINE', data.rabbitmq_online ? 'online' : 'offline');

    const consumers = data.rabbitmq?.consumers ?? 0;
    const consEl = $('led-consumers');
    consEl.textContent = `Consumers: ${consumers}`;
    consEl.className = consumers > 0
      ? 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border mono bg-emerald-50 text-emerald-700 border-emerald-200'
      : 'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border mono bg-rose-50 text-rose-700 border-rose-200';

    // 2. Warning / Fallback Banner (CHK-04)
    const banner = $('warning-banner');
    if (data.warnings && data.warnings.length > 0) {
      $('warning-text').textContent = data.warnings.join(' · ');
      $('last-sync-ts').textContent = `UTC ${fmtShortTime(data.timestamp)}`;
      banner.classList.remove('hidden');
    } else {
      banner.classList.add('hidden');
    }

    // 3. Queue & Summary KPIs
    const ready = data.rabbitmq?.ready ?? 0;
    const unacked = data.rabbitmq?.unacked ?? 0;
    const retryReady = data.rabbitmq?.retry_ready ?? 0;
    const dlqReady = data.rabbitmq?.dlq_ready ?? 0;

    $('kpi-ready').textContent = String(ready);
    $('card-ready').className = ready > 0
      ? 'bg-amber-50 rounded-xl border-2 border-amber-400 p-3.5 transition'
      : 'bg-white rounded-xl border border-slate-200 p-3.5 transition';

    $('kpi-unacked').textContent = String(unacked);
    $('kpi-retry').textContent = String(retryReady);
    $('card-retry').className = retryReady > 0
      ? 'bg-violet-50 rounded-xl border-2 border-violet-400 p-3.5 transition'
      : 'bg-white rounded-xl border border-slate-200 p-3.5 transition';

    $('kpi-dlq').textContent = String(dlqReady);
    $('card-dlq').className = dlqReady > 0
      ? 'bg-rose-50 rounded-xl border-2 border-rose-400 p-3.5 transition'
      : 'bg-white rounded-xl border border-slate-200 p-3.5 transition';

    const invCount = data.summary?.invoice_count;
    $('kpi-invoices').textContent = invCount === null || invCount === undefined ? 'OFFLINE' : String(invCount);
    $('kpi-dup-summary').textContent = `Chặn lặp: ${data.summary?.duplicate_skipped_count ?? 0} · Crash: ${data.summary?.crash_before_ack_count ?? 0}`;

    const syncStats = data.summary?.sync || {};
    const asyncStats = data.summary?.async_mode || {};
    $('kpi-sync-api').textContent = syncStats.avg_api_response_ms != null ? `${fmtMs(syncStats.avg_api_response_ms)}ms` : '—';
    $('kpi-async-api').textContent = asyncStats.avg_api_response_ms != null ? `${fmtMs(asyncStats.avg_api_response_ms)}ms` : '—';
    $('kpi-success-rate').textContent = `Sync: ${syncStats.succeeded ?? 0}/${syncStats.total ?? 0} · Async: ${asyncStats.succeeded ?? 0}/${asyncStats.total ?? 0}`;

    // 4. Sync runtime switches without fighting active user edits
    if (!configPatchInFlight) {
      if (data.academic_config) {
        $('sw-sync-retry').checked = Boolean(data.academic_config.sync_retry_enabled);
      }
      const finDisabled = !data.finance_online || !data.finance_config;
      $('inp-delay').disabled = finDisabled;
      $('sw-idempotency').disabled = finDisabled;
      $('sw-crash').disabled = finDisabled;
      $('sw-transient').disabled = finDisabled;
      if (data.finance_config) {
        $('inp-delay').value = String(data.finance_config.artificial_delay_ms);
        $('lbl-delay').textContent = `${data.finance_config.artificial_delay_ms} ms`;
        $('sw-idempotency').checked = Boolean(data.finance_config.idempotency_enabled);
        $('sw-crash').checked = Boolean(data.finance_config.simulate_crash_before_ack);
        $('sw-transient').checked = Boolean(data.finance_config.simulate_transient_db_error);
        $('cfg-sync-badge').textContent = 'Synced DB';
      } else {
        $('cfg-sync-badge').textContent = 'Finance Offline';
      }
    }

    // 5. Render transaction table
    renderTransactions(data.transactions || []);

    $('footer-stats').textContent = `Tổng: ${data.summary?.total_requests ?? 0} giao dịch · Cập nhật UTC ${fmtShortTime(data.timestamp)}`;
    $('footer-p95').textContent = `P95 — Sync E2E: ${fmtMs(syncStats.p95_e2e_ms)} ms | Async API Resp: ${fmtMs(asyncStats.p95_api_response_ms)} ms | Async E2E: ${fmtMs(asyncStats.p95_e2e_ms)} ms`;
  }

  function renderTransactions(rows) {
    const tbody = $('tx-tbody');
    const query = ($('inp-search').value || '').trim().toLowerCase();

    const filtered = rows.filter((r) => {
      if (currentFilter === 'SYNC' && r.mode !== 'SYNC') return false;
      if (currentFilter === 'ASYNC' && r.mode !== 'ASYNC') return false;
      if (currentFilter === 'ISSUES') {
        const isIssue =
          r.redelivered ||
          r.retry_count > 0 ||
          ['TIMEOUT', 'CONNECTION_REFUSED', 'HTTP_4XX', 'HTTP_5XX', 'PUBLISH_FAILED'].includes(r.academic_status) ||
          ['VALIDATION_REJECTED', 'TRANSIENT_RETRY', 'CRASH_BEFORE_ACK', 'DUPLICATE_SKIPPED'].includes(r.finance_action);
        if (!isIssue) return false;
      }
      if (query) {
        const hay = `${r.request_id} ${r.student_id} ${r.student_name} ${r.effective_status}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="9" class="px-4 py-8 text-center text-slate-400">Không có giao dịch khớp bộ lọc hiện tại.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map((r) => {
      const shortId = String(r.request_id).slice(0, 8);
      const modePill = r.mode === 'SYNC'
        ? '<span class="px-2 py-0.5 rounded-md text-[11px] font-bold bg-blue-50 text-blue-700 border border-blue-200 mono">SYNC</span>'
        : '<span class="px-2 py-0.5 rounded-md text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-200 mono">ASYNC</span>';

      const statusParts = [statusBadge(r.academic_status)];
      if (r.finance_action && r.finance_action !== r.academic_status) {
        statusParts.push('<span class="text-slate-400">→</span>', statusBadge(r.finance_action));
      }
      if (r.redelivered) {
        statusParts.push('<span class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-orange-100 text-orange-800 border border-orange-300 mono">REDELIVERED</span>');
      }
      if (r.retry_count > 0) {
        statusParts.push(`<span class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-violet-100 text-violet-800 border border-violet-300 mono">retry×${r.retry_count}</span>`);
      }
      const errNote = r.error_message
        ? `<div class="text-[11px] text-rose-600 mt-0.5 truncate max-w-xs" title="${esc(r.error_message)}">${esc(r.error_message)}</div>`
        : '';

      const qWaitClass = r.queue_wait_time_ms != null && r.queue_wait_time_ms > 1000 ? 'text-amber-700 font-semibold' : 'text-slate-700';

      return `
        <tr class="hover:bg-slate-50/90 transition-colors">
          <td class="px-3 py-2 mono">
            <button type="button" data-copy="${esc(r.request_id)}" class="copy-id text-slate-700 hover:text-blue-600 font-medium" title="Nhấp để copy ${esc(r.request_id)}">
              ${esc(shortId)}…
            </button>
          </td>
          <td class="px-3 py-2">
            <div class="font-semibold text-slate-800 mono">${esc(r.student_id || '(rỗng)')} <span class="font-normal text-slate-500 font-sans">· ${esc(r.semester)}</span></div>
            <div class="text-[11px] text-slate-500 mono">${fmtVnd(r.amount)}</div>
          </td>
          <td class="px-3 py-2">${modePill}</td>
          <td class="px-3 py-2">
            <div class="flex flex-wrap items-center gap-1">${statusParts.join('')}</div>
            ${errNote}
          </td>
          <td class="px-3 py-2 mono text-slate-600 whitespace-nowrap">${esc(fmtShortTime(r.sent_at))}</td>
          <td class="px-3 py-2 mono text-right font-semibold ${r.mode === 'ASYNC' ? 'text-amber-700' : 'text-blue-700'}">${fmtMs(r.api_response_time_ms)}</td>
          <td class="px-3 py-2 mono text-right ${qWaitClass}">${fmtMs(r.queue_wait_time_ms)}</td>
          <td class="px-3 py-2 mono text-right text-slate-700">${fmtMs(r.processing_time_ms)}</td>
          <td class="px-3 py-2 mono text-right font-bold text-slate-900">${fmtMs(r.e2e_latency_ms)}</td>
        </tr>
      `;
    }).join('');
  }

  async function probeAcademicAlive() {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 450);
    try {
      const resp = await fetch('/health', { cache: 'no-store', signal: ctrl.signal });
      return resp.ok;
    } catch (_) {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }

  function showMonitorUnavailableState(reason) {
    setLed($('led-academic'), 'Monitor: LỖI PHẢN HỒI', 'warn');
    $('warning-text').textContent = `Monitor API (/monitor/overview) tạm thời gián đoạn (${reason}) — Academic HTTP server vẫn phản hồi.`;
    $('last-sync-ts').textContent = 'Monitor unavailable';
    $('warning-banner').classList.remove('hidden');
  }

  function showAcademicOfflineState() {
    setLed($('led-academic'), 'Academic: MẤT KẾT NỐI', 'offline');
    setLed($('led-finance'), 'Finance: Không rõ (Academic tắt)', 'warn');
    setLed($('led-rabbitmq'), 'RabbitMQ: Không rõ (Academic tắt)', 'warn');
    $('warning-text').textContent = 'Mất kết nối hoàn toàn tới academic-service (:8001) — không thể thu thập trạng thái Finance và RabbitMQ.';
    $('last-sync-ts').textContent = 'Academic offline';
    $('warning-banner').classList.remove('hidden');
  }

  async function pollOnce() {
    if (isPolling) return;
    isPolling = true;
    let overviewOk = false;
    try {
      let resp;
      try {
        resp = await fetch('/monitor/overview?limit=150', { cache: 'no-store' });
      } catch (_) {
        const academicAlive = await probeAcademicAlive();
        if (academicAlive) {
          showMonitorUnavailableState('timeout / network');
        } else {
          showAcademicOfflineState();
        }
        return;
      }

      if (!resp.ok) {
        showMonitorUnavailableState(`HTTP ${resp.status}`);
        return;
      }

      let data;
      try {
        data = await resp.json();
      } catch (_) {
        showMonitorUnavailableState('invalid JSON');
        return;
      }

      renderOverview(data);
      overviewOk = true;
    } finally {
      isPolling = false;
    }

    if (overviewOk && invoicesOpen) {
      await refreshInvoices();
    }
  }

  function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollOnce();
    pollTimer = setInterval(() => {
      if (pollEnabled) pollOnce();
    }, POLL_INTERVAL_MS);
  }

  function buildPayload(overrides = {}) {
    const parsedCredits = parseInt($('inp-credits').value, 10);
    const payload = {
      student_id: $('inp-student-id').value.trim(),
      student_name: $('inp-student-name').value.trim() || 'Nguyen Van An',
      semester: $('inp-semester').value.trim() || '2026-1',
      credits: Number.isNaN(parsedCredits) ? 18 : parsedCredits,
      amount: Number($('inp-amount').value),
      ...overrides,
    };
    if ($('chk-auto-seq').checked && overrides.student_id === undefined) {
      studentCounter += 1;
      $('inp-student-id').value = `B22DCCN${String(studentCounter).padStart(3, '0')}`;
    }
    return payload;
  }

  async function sendOne(mode, payload) {
    const endpoint = mode === 'SYNC' ? '/academic/tuition/sync' : '/academic/tuition/async';
    const resp = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const body = await resp.json().catch(() => ({}));
    return { ok: resp.ok, httpStatus: resp.status, body };
  }

  async function handleSingleSend(mode) {
    const payload = buildPayload();
    try {
      const res = await sendOne(mode, payload);
      const rid = (res.body.request_id || '').slice(0, 8);
      const ms = fmtMs(res.body.api_response_time_ms);
      if (res.ok) {
        showToast(`[${mode}] HTTP ${res.httpStatus} · ${res.body.status} · ID ${rid}… · API Response: ${ms} ms`, 'success');
      } else {
        showToast(`[${mode}] HTTP ${res.httpStatus} · ${res.body.status || 'ERROR'} (${res.body.error_code || ''}): ${res.body.error_message || 'Thất bại'}`, 'error');
      }
      await pollOnce();
    } catch (err) {
      showToast(`Không thể gọi ${mode}: ${err.message}`, 'error');
    }
  }

  async function handleBatchSend(mode, count = 20) {
    const progress = $('batch-progress');
    let ok = 0;
    let fail = 0;
    progress.textContent = `Đang gửi Batch ${count} ${mode}...`;
    const tasks = Array.from({ length: count }, (_, idx) => {
      const sid = `B22BATCH${String(idx + 1).padStart(3, '0')}`;
      return sendOne(mode, buildPayload({ student_id: sid }))
        .then((res) => { if (res.ok) ok += 1; else fail += 1; })
        .catch(() => { fail += 1; });
    });
    await Promise.all(tasks);
    progress.textContent = `Xong Batch ${count} ${mode}: ${ok} OK / ${fail} lỗi`;
    showToast(`Hoàn tất Batch ${count} ${mode}: ${ok} thành công, ${fail} lỗi.`, fail === 0 ? 'success' : 'warn');
    await pollOnce();
  }

  async function handlePoisonTest() {
    showToast('Đang gửi 2 Poison Message (amount = -500000 & student_id = "") qua ASYNC...', 'warn');
    const r1 = await sendOne('ASYNC', buildPayload({ student_id: 'B22POISON1', amount: -500000 }));
    const r2 = await sendOne('ASYNC', buildPayload({ student_id: '', amount: 9900000 }));
    showToast(`Đã đẩy 2 Poison Message (HTTP ${r1.httpStatus}, ${r2.httpStatus}) — theo dõi bộ đếm tuition.dlq tăng Ready!`, 'warn');
    setTimeout(pollOnce, 400);
  }

  async function patchFinanceConfig(patch) {
    configPatchInFlight = true;
    try {
      const resp = await fetch('/monitor/finance-config', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showToast(data.detail || `Cập nhật Finance config thất bại (HTTP ${resp.status})`, 'error');
      } else {
        showToast(`Đã lưu cấu hình Finance vào DB (delay=${data.artificial_delay_ms}ms, idempotency=${data.idempotency_enabled}, crash=${data.simulate_crash_before_ack})`, 'info');
      }
    } catch (err) {
      showToast(`Lỗi kết nối khi cập nhật Finance config: ${err.message}`, 'error');
    } finally {
      configPatchInFlight = false;
      await pollOnce();
    }
  }

  async function patchAcademicConfig(patch) {
    configPatchInFlight = true;
    try {
      const resp = await fetch('/academic/config', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showToast(`Cập nhật Academic config thất bại (HTTP ${resp.status})`, 'error');
      } else {
        showToast(`Đã cập nhật Academic Sync Retry: ${data.sync_retry_enabled ? 'BẬT (tối đa ' + data.sync_max_retries + ' lần)' : 'TẮT'}`, 'info');
      }
    } finally {
      configPatchInFlight = false;
      await pollOnce();
    }
  }

  async function handleReset() {
    if (!window.confirm('Xóa sạch dữ liệu 2 DB (academic_db, finance_db), khôi phục cấu hình mặc định và purge 3 queue RabbitMQ?')) {
      return;
    }
    try {
      const buildHeaders = (tok) => (tok ? { 'X-Monitor-Token': tok } : {});
      let token = sessionStorage.getItem('monitor_reset_token') || '';
      let resp = await fetch('/monitor/reset', { method: 'POST', headers: buildHeaders(token) });
      if (resp.status === 401) {
        const entered = window.prompt('Máy chủ bật khóa bảo vệ MONITOR_RESET_TOKEN. Nhập X-Monitor-Token để xác nhận Reset:');
        if (!entered) {
          showToast('Đã hủy Reset (chưa nhập X-Monitor-Token).', 'warn');
          return;
        }
        token = entered.trim();
        sessionStorage.setItem('monitor_reset_token', token);
        resp = await fetch('/monitor/reset', { method: 'POST', headers: buildHeaders(token) });
      }
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        if (resp.status === 401) sessionStorage.removeItem('monitor_reset_token');
        showToast(`Reset bị từ chối (HTTP ${resp.status}): ${data.detail || 'Không đủ quyền truy cập'}`, 'error');
        return;
      }
      studentCounter = 1;
      $('inp-student-id').value = 'B22DCCN001';
      const warnMsg = data.warnings && data.warnings.length > 0 ? ` · Cảnh báo: ${data.warnings.join('; ')}` : '';
      showToast(
        `Reset xong! Academic xóa ${data.academic_cleared_rows} dòng · Finance xóa ${data.finance_cleared_rows} dòng${warnMsg}`,
        data.warnings && data.warnings.length > 0 ? 'warn' : 'success'
      );
      await pollOnce();
    } catch (err) {
      showToast(`Reset thất bại: ${err.message}`, 'error');
    }
  }

  async function refreshInvoices() {
    const tbody = $('invoices-tbody');
    try {
      const resp = await fetch('/monitor/invoices?limit=100', { cache: 'no-store' });
      const data = await resp.json();
      if (!data.finance_online) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-3 py-4 text-center text-rose-600">Finance API đang OFFLINE — không thể đọc bảng tuition_invoices.</td></tr>`;
        return;
      }
      const rows = data.invoices || [];
      if (rows.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-3 py-4 text-center text-slate-400">Bảng tuition_invoices đang trống.</td></tr>`;
        return;
      }
      // Highlight duplicate request_ids visually for Scenario 5!
      const counts = {};
      rows.forEach((r) => { counts[r.request_id] = (counts[r.request_id] || 0) + 1; });
      tbody.innerHTML = rows.map((inv) => {
        const isDup = counts[inv.request_id] > 1;
        return `
          <tr class="${isDup ? 'bg-rose-50/90 text-rose-900 font-semibold' : 'hover:bg-slate-50'}">
            <td class="px-3 py-1.5">#${esc(inv.invoice_id)}</td>
            <td class="px-3 py-1.5">${esc(inv.request_id)}${isDup ? ' <span class="px-1.5 py-0.5 rounded bg-rose-200 text-rose-900 text-[10px]">TRÙNG!</span>' : ''}</td>
            <td class="px-3 py-1.5">${esc(inv.student_id)}</td>
            <td class="px-3 py-1.5">${esc(inv.source_mode)}</td>
            <td class="px-3 py-1.5 text-right">${fmtVnd(inv.amount)}</td>
            <td class="px-3 py-1.5">${esc(fmtShortTime(inv.received_at))}</td>
            <td class="px-3 py-1.5">${esc(fmtShortTime(inv.processed_at))}</td>
          </tr>
        `;
      }).join('');
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" class="px-3 py-4 text-center text-rose-600">Lỗi tải hóa đơn: ${esc(err.message)}</td></tr>`;
    }
  }

  // Event bindings
  $('btn-send-sync').addEventListener('click', () => handleSingleSend('SYNC'));
  $('btn-send-async').addEventListener('click', () => handleSingleSend('ASYNC'));
  $('btn-batch-sync').addEventListener('click', () => handleBatchSend('SYNC', 20));
  $('btn-batch-async').addEventListener('click', () => handleBatchSend('ASYNC', 20));
  $('btn-send-poison').addEventListener('click', handlePoisonTest);
  $('btn-reset').addEventListener('click', handleReset);
  const exportLink = document.querySelector('a[href="/monitor/export.csv"]');
  if (exportLink) {
    exportLink.addEventListener('click', () => {
      if (latestOverview && !latestOverview.finance_online) {
        showToast('Cảnh báo: Finance API đang OFFLINE — CSV tải về chỉ chứa số liệu phía Academic (kèm header X-Monitor-Warnings).', 'warn');
      }
    });
  }
  $('toast-close').addEventListener('click', () => $('toast-box').classList.add('hidden'));

  $('btn-poll-toggle').addEventListener('click', () => {
    pollEnabled = !pollEnabled;
    $('poll-label').textContent = pollEnabled ? 'Auto-poll 1s: BẬT' : 'Auto-poll 1s: TẠM DỪNG';
    $('poll-dot').className = pollEnabled ? 'w-2 h-2 rounded-full bg-emerald-500 pulse-dot' : 'w-2 h-2 rounded-full bg-slate-400';
    $('btn-poll-toggle').className = pollEnabled
      ? 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 transition'
      : 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-300 bg-slate-100 text-slate-600 hover:bg-slate-200 transition';
    if (pollEnabled) pollOnce();
  });

  $('inp-delay').addEventListener('input', (e) => {
    $('lbl-delay').textContent = `${e.target.value} ms`;
    clearTimeout(delayDebounce);
    delayDebounce = setTimeout(() => {
      patchFinanceConfig({ artificial_delay_ms: parseInt(e.target.value, 10) });
    }, 250);
  });

  document.querySelectorAll('.delay-preset').forEach((btn) => {
    btn.addEventListener('click', () => {
      const val = parseInt(btn.dataset.delay, 10);
      $('inp-delay').value = String(val);
      $('lbl-delay').textContent = `${val} ms`;
      patchFinanceConfig({ artificial_delay_ms: val });
    });
  });

  $('sw-idempotency').addEventListener('change', (e) => patchFinanceConfig({ idempotency_enabled: e.target.checked }));
  $('sw-crash').addEventListener('change', (e) => patchFinanceConfig({ simulate_crash_before_ack: e.target.checked }));
  $('sw-transient').addEventListener('change', (e) => patchFinanceConfig({ simulate_transient_db_error: e.target.checked }));
  $('sw-sync-retry').addEventListener('change', (e) => patchAcademicConfig({ sync_retry_enabled: e.target.checked }));

  $('btn-toggle-invoices').addEventListener('click', async () => {
    invoicesOpen = !invoicesOpen;
    $('invoices-panel').classList.toggle('hidden', !invoicesOpen);
    $('btn-toggle-invoices').textContent = invoicesOpen ? 'Ẩn bảng' : 'Soi bảng';
    if (invoicesOpen) await refreshInvoices();
  });
  $('btn-refresh-invoices').addEventListener('click', refreshInvoices);

  document.querySelectorAll('.filter-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      currentFilter = btn.dataset.filter;
      document.querySelectorAll('.filter-btn').forEach((b) => {
        b.className = b === btn
          ? 'filter-btn px-2.5 py-1 rounded-md bg-white text-slate-900 shadow-sm'
          : 'filter-btn px-2.5 py-1 rounded-md text-slate-600 hover:text-slate-900';
      });
      if (latestOverview) renderTransactions(latestOverview.transactions || []);
    });
  });

  $('inp-search').addEventListener('input', () => {
    if (latestOverview) renderTransactions(latestOverview.transactions || []);
  });

  $('tx-tbody').addEventListener('click', (e) => {
    const btn = e.target.closest('.copy-id');
    if (!btn) return;
    const id = btn.dataset.copy;
    navigator.clipboard?.writeText(id).then(() => showToast(`Đã copy request_id: ${id}`, 'info'));
  });

  startPolling();
})();
