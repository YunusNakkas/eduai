    const API_BASE =
        window.location.protocol === "file:" || (window.location.hostname === "127.0.0.1" && window.location.port !== "8000")
            ? "http://127.0.0.1:8000"
            : "";

    // XSS koruması: LLM yanıtı ve kullanıcı metinleri innerHTML'e basılmadan kaçışlanır
    function esc(v) {
        return String(v == null ? "" : v)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    // ── AUTH ──────────────────────────────────────────────
    // Token sadece bellekte tutulur — sayfa yenilenince sıfırlanır, login'e yönlendirir
    localStorage.removeItem("eduai_token"); // eski oturumdan kalma temizle
    let _memToken = sessionStorage.getItem("_eduai_t") || null;
    if (_memToken) sessionStorage.removeItem("_eduai_t"); // bir kez okunur, hemen silinir

    function getToken() { return _memToken; }
    function clearToken() { _memToken = null; }

    function authHeaders() {
        return _memToken ? { "Authorization": `Bearer ${_memToken}` } : {};
    }

    function updateSidebarUser(data) {
        const fullName = [data.ad, data.soyad].filter(Boolean).join(" ");
        const display = fullName || data.email || "--";
        const initials = fullName
            ? (data.ad[0] + (data.soyad ? data.soyad[0] : "")).toUpperCase()
            : (data.email || "?").slice(0, 2).toUpperCase();
        document.getElementById("userAvatar").innerText = initials;
        document.getElementById("userDisplayName").innerText = display;
    }

    function hideSplash() {
        const s = document.getElementById("loadingScreen");
        if (s) s.style.display = "none";
    }

    async function checkAuth() {
        const token = getToken();
        if (!token) { window.location.replace("/login"); return; }
        try {
            const controller = new AbortController();
            const tid = setTimeout(() => controller.abort(), 5000);
            const res = await fetch(`${API_BASE}/auth/me`, {
                headers: { "Authorization": `Bearer ${token}` },
                signal: controller.signal
            });
            clearTimeout(tid);
            if (!res.ok) { clearToken(); window.location.replace("/login"); return; }
            const data = await res.json();
            updateSidebarUser(data);
            document.getElementById("appShell").style.display = "flex";
            hideSplash();
        } catch (err) {
            console.error("Auth hatası:", err);
            clearToken();
            window.location.replace("/login");
        }
    }

    document.getElementById("logoutBtn").addEventListener("click", () => {
        clearToken();
        window.location.replace("/login");
    });

    checkAuth();
    // ── AUTH SON ──────────────────────────────────────────

    // Modalı kapatma işlemleri
    const modal = document.getElementById('aiModal');
    const modalClose = document.getElementById('modal-close');
    const modalTitle = document.getElementById('modal-title');
    const modalBody = document.getElementById('modal-body');
    const modalDot = document.getElementById('modal-dot');

    modalClose.addEventListener('click', () => modal.classList.remove('show'));
    modal.addEventListener('click', (e) => { if(e.target === modal) modal.classList.remove('show'); });

    // Sol menüde derse tıklanınca Popup açılsın ve ilgili kart görünür alana kaysın
    const navToDataMap = {
        'nav-matematik': { base: 'mat', color: '#0F6E56', dotColor: '#1D9E75', lessonId: 'ders-matematik' },
        'nav-fizik': { base: 'fiz', color: '#A32D2D', dotColor: '#E24B4A', lessonId: 'ders-fizik' },
        'nav-kimya': { base: 'kim', color: '#854F0B', dotColor: '#BA7517', lessonId: 'ders-kimya' },
        'nav-uyku': { base: 'uyku', color: '#6D28D9', dotColor: '#8B5CF6', lessonId: 'ders-uyku' },
        'nav-calisma': { base: 'calisma', color: '#B45309', dotColor: '#F59E0B', lessonId: 'ders-calisma' }
    };

    Object.keys(navToDataMap).forEach(navId => {
        const navItem = document.getElementById(navId);
        if(!navItem) return;
        
        navItem.style.cursor = 'pointer';
        navItem.addEventListener('click', () => {
            const data = navToDataMap[navId];
            
            // Arkadaki kartı hala hizala ki deneyim bozulmasın
            const lessonCard = document.getElementById(data.lessonId);
            if(lessonCard) lessonCard.scrollIntoView({ behavior: 'smooth', block: 'start' });

            // Popup için verileri çekip göster
            const baslikElement = document.getElementById(`ui-${data.base}-baslik`);
            const bodyElement = document.getElementById(`ui-${data.base}-tavsiyeler`);
            
            if(baslikElement && bodyElement) {
                 modalTitle.innerText = baslikElement.innerText || baslikElement.textContent;
                 modalTitle.style.color = data.color;
                 modalDot.style.backgroundColor = data.dotColor;
                 modalBody.innerHTML = bodyElement.innerHTML;
                 
                 modal.classList.add('show');
            }
        });
    });

    // Önceki analiz değerlerini saklamak ve fark hesaplamak için basit depolama
    const trendStorageKey = 'eduai_prev_ders_performans';

    function getPreviousPerformance() {
        try {
            const raw = localStorage.getItem(trendStorageKey);
            return raw ? JSON.parse(raw) : null;
        } catch (e) {
            console.warn('Önceki performans okunamadı:', e);
            return null;
        }
    }

    function setPreviousPerformance(obj) {
        try {
            localStorage.setItem(trendStorageKey, JSON.stringify(obj));
        } catch (e) {
            console.warn('Önceki performans kaydedilemedi:', e);
        }
    }

    function formatTrend(current, previous) {
        if (previous === null || previous === undefined) {
            return '—';
        }
        const diff = current - previous;
        if (diff > 0) {
            return `+${diff} ↑`;
        } else if (diff < 0) {
            return `${diff} ↓`;
        }
        return '0 →';
    }

    // Fark analizi kartı: notlardan gelen seviye ile alışkanlıktan tahmin edilen seviyeyi kıyaslar.
    function renderGapCard(gap) {
        const el = document.getElementById('ui-gap-card');
        if (!el) return;
        if (!gap) { el.style.display = 'none'; return; }
        // Duruma göre renk (risk: turuncu, potansiyel: mavi, düşük: kırmızı, tutarlı: yeşil)
        const palette = {
            '⚠️': { bg: 'var(--acc-gold-bg)',   border: 'var(--acc-gold-bd)',   text: 'var(--acc-gold-fg)',   fill: '#E8923C' },
            '💡': { bg: 'var(--acc-blue-bg)',   border: 'var(--acc-blue-bd)',   text: 'var(--acc-blue-fg)',   fill: '#378ADD' },
            '🔴': { bg: 'var(--acc-red-bg)',    border: 'var(--acc-red-bd)',    text: 'var(--acc-red-fg)',    fill: '#D94F4F' },
            '✅': { bg: 'var(--acc-green-bg)',  border: 'var(--acc-green-bd)',  text: 'var(--acc-green-fg)',  fill: '#1D9E75' },
        };
        const c = palette[gap.icon] || palette['✅'];
        const pill = (label, val) =>
            `<span style="font-size:11px;color:var(--color-text-tertiary);">${label}</span> ` +
            `<span style="font-size:12px;font-weight:700;color:${c.text};background:var(--color-background-primary);border:1px solid ${c.border};border-radius:6px;padding:2px 8px;">${val}</span>`;

        el.style.display = 'block';
        el.innerHTML = `
            <div style="background:${c.bg};border:1px solid ${c.border};border-radius:12px;padding:16px;margin-bottom:16px;">
              <div style="display:flex;align-items:center;gap:9px;margin-bottom:10px;">
                <span style="font-size:20px;">${gap.icon}</span>
                <span style="font-size:14.5px;font-weight:700;color:${c.text};">${gap.headline}</span>
              </div>
              <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:11px;">
                ${pill('Notların', `${gap.average_score} · ${gap.grade_tier_name}`)}
                <span style="color:${c.text};font-weight:700;">vs</span>
                ${pill('Alışkanlığına göre beklenen', gap.expected_range
                    ? `~${gap.expected_score} (${gap.expected_range[0]}–${gap.expected_range[1]})`
                    : gap.habit_tier_name)}
              </div>
              <div style="font-size:12.5px;line-height:1.65;color:var(--color-text-primary);margin-bottom:10px;">${gap.message}</div>
              ${gap.sleep_note ? `<div style="font-size:12px;line-height:1.55;color:var(--color-text-secondary);margin-bottom:10px;">😴 ${gap.sleep_note}</div>` : ''}
              <div style="display:flex;align-items:flex-start;gap:7px;background:var(--color-background-primary);border:1px dashed ${c.border};border-radius:8px;padding:9px 11px;font-size:12px;line-height:1.55;color:var(--color-text-primary);">
                <span style="flex-shrink:0;">🎯</span>
                <span><b>Sonraki adım:</b> ${gap.next_step}</span>
              </div>
            </div>`;
    }

    // Çapraz ders teşhisi + sınav içi gidişat/sözlü farkı + kişisel geçmiş trendi kartları
    function renderInsightsCard(cross, trend, exam) {
        const el = document.getElementById('ui-insights-card');
        if (!el) return;
        const blocks = [];

        if (cross && cross.subjects) {
            const isGap = cross.verdict === 'ders_ozel_eksik';
            const isStrong = cross.verdict === 'one_cikan_ders';
            const accent = isGap
                ? { bg: 'var(--acc-red-bg)', bd: 'var(--acc-red-bd)', fg: 'var(--acc-red-fg)', icon: '🎯' }
                : (isStrong
                    ? { bg: 'var(--acc-blue-bg)', bd: 'var(--acc-blue-bd)', fg: 'var(--acc-blue-fg)', icon: '⭐' }
                    : { bg: 'var(--color-background-primary)', bd: 'var(--color-border-tertiary)', fg: 'var(--color-text-primary)', icon: '⚖️' });

            const chips = ['mat', 'fiz', 'kim'].map(k => {
                const s = cross.subjects[k];
                if (!s) return '';
                const sign = s.residual >= 0 ? '+' : '';
                const chipColor = s.status === 'kritik_eksik'
                    ? 'var(--acc-red-fg)'
                    : (s.status === 'cok_guclu' ? 'var(--acc-green-fg)' : 'var(--color-text-secondary)');
                const chipBg = s.status === 'kritik_eksik'
                    ? 'var(--acc-red-bg)'
                    : (s.status === 'cok_guclu' ? 'var(--acc-green-bg)' : 'var(--color-background-secondary)');
                return `<span style="font-size:11px;padding:3px 8px;border-radius:6px;background:${chipBg};color:${chipColor};border:1px solid var(--color-border-tertiary);">
                    <b>${s.label}:</b> ${s.actual} <span style="opacity:.8;">(bekl. ~${s.expected}, ${sign}${s.residual})</span>
                </span>`;
            }).join('');

            blocks.push(`
                <div style="background:${accent.bg};border:1px solid ${accent.bd};border-radius:12px;padding:13px 15px;">
                  <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="font-size:16px;">${accent.icon}</span>
                    <span style="font-size:13px;font-weight:700;color:${accent.fg};">Çapraz Ders Teşhisi — ${cross.headline}</span>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">${chips}</div>
                  <div style="font-size:12px;line-height:1.55;color:var(--color-text-primary);">${cross.message}</div>
                </div>`);
        }

        if (exam && exam.subjects) {
            const eAccent = exam.verdict === 'sinav_dususu_var'
                ? { bg: 'var(--acc-red-bg)', bd: 'var(--acc-red-bd)', fg: 'var(--acc-red-fg)', icon: '📉' }
                : (exam.verdict === 'sozlu_sinav_farki'
                    ? { bg: 'var(--acc-gold-bg)', bd: 'var(--acc-gold-bd)', fg: 'var(--acc-gold-fg)', icon: '📝' }
                    : (exam.verdict === 'genel_yukselis'
                        ? { bg: 'var(--acc-green-bg)', bd: 'var(--acc-green-bd)', fg: 'var(--acc-green-fg)', icon: '📈' }
                        : { bg: 'var(--color-background-primary)', bd: 'var(--color-border-tertiary)', fg: 'var(--color-text-primary)', icon: '📋' }));

            const examChips = ['mat', 'fiz', 'kim'].map(k => {
                const s = exam.subjects[k];
                if (!s) return '';
                const dSign = s.exam_delta >= 0 ? '+' : '';
                const oSign = s.oral_gap >= 0 ? '+' : '';
                const dCol = s.exam_trend === 'yukselis' ? 'var(--acc-green-fg)' : (s.exam_trend === 'dusus' ? 'var(--acc-red-fg)' : 'var(--color-text-secondary)');
                const oralTag = s.oral_status !== 'uyumlu' ? ` · Sözlü ${oSign}${Math.round(s.oral_gap)}` : '';
                return `<span style="font-size:11px;padding:3px 8px;border-radius:6px;background:var(--color-background-secondary);color:${dCol};border:1px solid var(--color-border-tertiary);">
                    <b>${s.label}:</b> ${s.exam1}→${s.exam2} (${dSign}${Math.round(s.exam_delta)})${oralTag}
                </span>`;
            }).join('');

            const sigRows = (exam.signals && exam.signals.length)
                ? exam.signals.slice(0, 3).map(sig => `<div style="font-size:12px;line-height:1.5;color:var(--color-text-primary);margin-top:4px;">${sig.icon} ${sig.text}</div>`).join('')
                : `<div style="font-size:12px;line-height:1.5;color:var(--color-text-primary);">${exam.summary}</div>`;

            blocks.push(`
                <div style="background:${eAccent.bg};border:1px solid ${eAccent.bd};border-radius:12px;padding:13px 15px;">
                  <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="font-size:16px;">${eAccent.icon}</span>
                    <span style="font-size:13px;font-weight:700;color:${eAccent.fg};">Sınav İçi Gidişat & Sözlü — ${exam.headline}</span>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px;">${examChips}</div>
                  ${sigRows}
                </div>`);
        }

        if (trend && trend.enough_data && trend.series && trend.series.genel) {
            const g = trend.series.genel;
            const tAccent = g.direction === 'dusus'
                ? { bg: 'var(--acc-red-bg)', bd: 'var(--acc-red-bd)', fg: 'var(--acc-red-fg)', icon: '📉' }
                : (g.direction === 'yukselis'
                    ? { bg: 'var(--acc-green-bg)', bd: 'var(--acc-green-bd)', fg: 'var(--acc-green-fg)', icon: '📈' }
                    : { bg: 'var(--acc-gold-bg)', bd: 'var(--acc-gold-bd)', fg: 'var(--acc-gold-fg)', icon: '⏸️' });

            const alertsHtml = (trend.alerts || []).slice(0, 2).map(a =>
                `<div style="font-size:11.5px;color:var(--color-text-primary);margin-top:4px;">${a.icon} ${a.text}</div>`
            ).join('');

            blocks.push(`
                <div style="background:${tAccent.bg};border:1px solid ${tAccent.bd};border-radius:12px;padding:13px 15px;">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                    <span style="font-size:13px;font-weight:700;color:${tAccent.fg};">${tAccent.icon} Kişisel Gidişat (${trend.count} analiz) — ${trend.headline}</span>
                    <span style="font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:var(--color-background-primary);color:${tAccent.fg};border:1px solid ${tAccent.bd};">Sonraki tahmin: ~${g.forecast_next}</span>
                  </div>
                  <div style="font-size:12px;line-height:1.55;color:var(--color-text-primary);">${trend.summary}</div>
                  ${trend.milestone ? `<div style="font-size:11.5px;color:${tAccent.fg};font-weight:600;margin-top:5px;">🏁 ${trend.milestone.text}</div>` : ''}
                  ${trend.habit_insight ? `<div style="font-size:11.5px;color:var(--color-text-secondary);margin-top:4px;">🔎 ${trend.habit_insight}</div>` : ''}
                  ${alertsHtml}
                </div>`);
        }

        if (!blocks.length) { el.style.display = 'none'; return; }
        el.style.display = 'flex';
        el.style.flexDirection = 'column';
        el.style.gap = '12px';
        el.style.marginBottom = '16px';
        el.innerHTML = blocks.join('');
    }

    // ── What-if simülatörü (modal — Öğrenme Yolum butonunun yanındaki butondan açılır) ──
    // Model lineer olduğu için backend katsayıları gönderir; hesap tarayıcıda anında yapılır.
    // Formül backend/habit_model.py expected_score() ve expected_range() ile aynıdır.
    function openWhatIfModal(gap) {
        const p = gap && gap.simulator;
        if (!p) {
            alert("Simülatör verisi için önce analiz yapmalısınız.");
            return;
        }

        const STUDY_MAX_UI = 10;
        const SLEEP_MAX_UI = 12;
        const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
        const fmt = (v) => String(Math.round(v * 10) / 10);
        const expected = (study, sleep) => clamp(
            p.intercept + p.study_effect * Math.min(study, p.study_max) + p.sleep_effect * sleep, 0, 100);
        const band = (study, sleep) => {
            const e = expected(study, sleep);
            if (p.q25_intercept !== undefined && p.q75_intercept !== undefined) {
                const s = Math.min(Math.max(study, 0), p.study_max);
                const lo = Math.min(clamp(p.q25_intercept + p.q25_slope * s, 0, 100), e);
                const hi = Math.max(clamp(p.q75_intercept + p.q75_slope * s, 0, 100), e);
                return [lo, hi];
            }
            return [clamp(e + p.resid_lo, 0, 100), clamp(e + p.resid_hi, 0, 100)];
        };
        const tier = (avg) => avg <= p.grade_bins[1] ? 0 : (avg <= p.grade_bins[2] ? 1 : 2);

        const baseStudy = clamp(+gap.study_hours, 0, STUDY_MAX_UI);
        const baseSleep = clamp(+gap.sleep_hours, 0, SLEEP_MAX_UI);
        const baseExp = expected(baseStudy, baseSleep);
        const [baseLo, baseHi] = band(baseStudy, baseSleep);

        modalTitle.innerText = "🔮 Ya Şöyle Yaparsan?";
        modalTitle.style.color = "#7C3AED";
        modalDot.style.backgroundColor = "#7C3AED";
        modalBody.innerHTML = `
            <div>
              <div style="font-size:12px;color:var(--color-text-secondary);margin-bottom:12px;line-height:1.5;">
                Günlük çalışma ve uyku düzenini değiştirerek beklenen not aralığını ve günlük dengeyi canlı gör.
              </div>

              <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:14px;">
                <div>
                  <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;margin-bottom:4px;">
                    <span style="color:var(--color-text-secondary);font-weight:500;">📖 Günlük çalışma</span>
                    <span>
                      <span style="color:var(--color-text-tertiary);">${fmt(baseStudy)} sa →</span>
                      <b id="wi-study-val" style="color:var(--acc-purple-fg);"></b>
                    </span>
                  </div>
                  <input id="wi-study" type="range" min="0" max="${STUDY_MAX_UI}" step="0.5" value="${Math.round(baseStudy * 2) / 2}"
                         style="width:100%;accent-color:#7C3AED;cursor:pointer;" aria-label="Günlük çalışma saati">
                </div>

                <div>
                  <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;margin-bottom:4px;">
                    <span style="color:var(--color-text-secondary);font-weight:500;">😴 Günlük uyku <span style="font-size:10.5px;color:var(--color-text-tertiary);font-weight:400;">(ideal ${p.sleep_min}–${p.sleep_max} sa)</span></span>
                    <span style="display:flex;align-items:center;gap:6px;">
                      <span style="color:var(--color-text-tertiary);">${fmt(baseSleep)} sa →</span>
                      <b id="wi-sleep-val" style="color:var(--color-text-primary);"></b>
                      <span id="wi-sleep-badge" style="font-size:10px;font-weight:600;padding:1px 6px;border-radius:999px;"></span>
                    </span>
                  </div>
                  <input id="wi-sleep" type="range" min="0" max="${SLEEP_MAX_UI}" step="0.5" value="${Math.round(baseSleep * 2) / 2}"
                         style="width:100%;accent-color:#1D9E75;cursor:pointer;" aria-label="Günlük uyku saati">
                </div>
              </div>

              <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px;">
                <div style="background:var(--color-background-secondary);border-radius:8px;padding:10px 12px;">
                  <div style="font-size:10.5px;color:var(--color-text-tertiary);">Şu anki beklenen</div>
                  <div style="font-size:18px;font-weight:700;color:var(--color-text-secondary);line-height:1.3;">~${fmt(baseExp)}</div>
                  <div style="font-size:10.5px;color:var(--color-text-tertiary);">${fmt(baseLo)}–${fmt(baseHi)} · ${p.level_names[tier(baseExp)]}</div>
                </div>
                <div style="background:var(--acc-purple-bg);border:1px solid var(--acc-purple-bd);border-radius:8px;padding:10px 12px;">
                  <div style="font-size:10.5px;color:var(--acc-purple-fg);">Yeni senaryoda beklenen</div>
                  <div style="font-size:18px;font-weight:700;color:var(--acc-purple-fg);line-height:1.3;"><span id="wi-exp"></span> <span id="wi-delta" style="font-size:12px;"></span></div>
                  <div id="wi-range" style="font-size:10.5px;color:var(--acc-purple-fg);"></div>
                </div>
              </div>

              <div style="border:1px solid var(--color-border-tertiary);border-radius:10px;padding:8px 10px 4px;background:var(--color-background-secondary);margin-bottom:10px;">
                <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;font-size:10px;color:var(--color-text-tertiary);margin-bottom:4px;">
                  <span style="font-weight:600;color:var(--color-text-secondary);">Çalışma Saatine Göre Beklenen Not</span>
                  <span style="display:flex;align-items:center;gap:10px;">
                    <span style="display:inline-flex;align-items:center;gap:3px;"><span style="width:10px;height:2px;background:#7C3AED;display:inline-block;"></span>Beklenen</span>
                    <span style="display:inline-flex;align-items:center;gap:3px;"><span style="width:8px;height:8px;background:rgba(124,58,237,0.18);border-radius:2px;display:inline-block;"></span>%25–%75</span>
                    <span style="display:inline-flex;align-items:center;gap:3px;"><span style="width:6px;height:6px;background:var(--color-text-tertiary);border-radius:50%;display:inline-block;"></span>Mevcut</span>
                    <span style="display:inline-flex;align-items:center;gap:3px;"><span style="width:6px;height:6px;background:#7C3AED;border-radius:50%;display:inline-block;"></span>Yeni</span>
                  </span>
                </div>
                <svg id="wi-chart" viewBox="0 0 460 170" style="width:100%;max-width:460px;height:auto;display:block;margin:0 auto;" role="img"
                     aria-label="Çalışma saatine göre beklenen not grafiği"></svg>
              </div>

              <div style="border:1px solid var(--color-border-tertiary);border-radius:10px;padding:9px 11px;background:var(--color-background-secondary);margin-bottom:10px;">
                <div style="display:flex;align-items:center;justify-content:space-between;font-size:10.5px;margin-bottom:6px;">
                  <span style="font-weight:600;color:var(--color-text-secondary);">🕒 24 Saatlik Günlük Denge</span>
                  <span id="wi-balance-summary" style="font-weight:600;color:var(--color-text-tertiary);"></span>
                </div>
                <div style="position:relative;height:14px;border-radius:7px;overflow:hidden;display:flex;background:rgba(148,163,184,0.22);">
                  <div id="wi-bar-sleep" style="height:100%;transition:width .12s ease,background-color .15s ease;"></div>
                  <div id="wi-bar-study" style="height:100%;background:#7C3AED;transition:width .12s ease;"></div>
                  <div id="wi-bar-free" style="height:100%;flex:1;background:transparent;"></div>
                </div>
                <div style="position:relative;height:14px;margin-top:3px;font-size:9px;color:var(--color-text-tertiary);">
                  <span style="position:absolute;left:0;">0s</span>
                  <span style="position:absolute;left:${((p.sleep_min / 24) * 100).toFixed(1)}%;width:${(((p.sleep_max - p.sleep_min) / 24) * 100).toFixed(1)}%;height:3px;top:0;background:#1D9E75;border-radius:2px;opacity:0.7;" title="İdeal uyku bölgesi (${p.sleep_min}-${p.sleep_max} saat)"></span>
                  <span style="position:absolute;left:${(((p.sleep_min + p.sleep_max) / 2 / 24) * 100).toFixed(1)}%;transform:translateX(-50%);top:3px;color:#1D9E75;font-weight:600;white-space:nowrap;">${p.sleep_min}–${p.sleep_max}s ideal</span>
                  <span style="position:absolute;right:0;">24s</span>
                </div>
                <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;font-size:10.5px;color:var(--color-text-secondary);margin-top:6px;">
                  <span style="display:inline-flex;align-items:center;gap:4px;"><span id="wi-dot-sleep" style="width:8px;height:8px;border-radius:2px;display:inline-block;"></span>Uyku: <b id="wi-lbl-sleep"></b></span>
                  <span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:8px;height:8px;border-radius:2px;background:#7C3AED;display:inline-block;"></span>Çalışma: <b id="wi-lbl-study"></b></span>
                  <span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:8px;height:8px;border-radius:2px;background:rgba(148,163,184,0.45);display:inline-block;"></span>Diğer: <b id="wi-lbl-free"></b></span>
                </div>
              </div>

              <div id="wi-sleep-note" style="font-size:11.5px;line-height:1.55;padding:8px 10px;border-radius:8px;margin-bottom:6px;"></div>
              <div id="wi-notes" style="font-size:11.5px;line-height:1.55;color:var(--color-text-secondary);"></div>
              <div style="font-size:10.5px;line-height:1.5;color:var(--color-text-tertiary);margin-top:8px;border-top:1px dashed var(--color-border-tertiary);padding-top:8px;">
                ℹ️ Grafik korelasyon tahminidir: benzer çalışma süresindeki öğrencilerin ortadaki yarısını (%25–%75) gösterir.
                Veride uykunun nota etkisi istatistiksel olarak ayrıştırılamadığı için uyku puan eğrisini kaydırmaz;
                sağlık kılavuzu (${p.sleep_min}–${p.sleep_max} saat) ve günlük denge üzerinden değerlendirilir.
              </div>
            </div>`;
        modal.classList.add('show');

        const studyEl = document.getElementById('wi-study');
        const sleepEl = document.getElementById('wi-sleep');

        // Grafik: 460x170 (modal genişliğiyle 1:1 ölçekli — yazılar ve eksenler net ve küçük kalır)
        const W = 460, H = 170, L = 34, R = 14, T = 12, B = 24;
        const sx = (h) => L + (h / STUDY_MAX_UI) * (W - L - R);
        const sy = (v) => T + (1 - v / 100) * (H - T - B);
        function drawChart(study, sleep) {
            const pts = [];
            for (let h = 0; h <= STUDY_MAX_UI + 1e-9; h += 0.25) pts.push([h, expected(h, sleep)]);
            const line = pts.map(([h, v], i) => `${i ? 'L' : 'M'}${sx(h).toFixed(1)},${sy(v).toFixed(1)}`).join('');
            const top = pts.map(([h]) => `${sx(h).toFixed(1)},${sy(band(h, sleep)[1]).toFixed(1)}`);
            const bot = pts.slice().reverse().map(([h]) => `${sx(h).toFixed(1)},${sy(band(h, sleep)[0]).toFixed(1)}`);
            const grid = [0, 25, 50, 75, 100].map(v =>
                `<line x1="${L}" x2="${W - R}" y1="${sy(v).toFixed(1)}" y2="${sy(v).toFixed(1)}" stroke="var(--color-border-tertiary)" stroke-width="1" ${v === 0 || v === 100 ? '' : 'stroke-dasharray="3,3"'}/>
                 <text x="${L - 6}" y="${(sy(v) + 3).toFixed(1)}" font-size="9.5" font-family="system-ui,-apple-system,sans-serif" text-anchor="end" fill="var(--color-text-tertiary)">${v}</text>`).join('');
            const xt = [0, 2, 4, 6, 8, 10].map(h =>
                `<text x="${sx(h).toFixed(1)}" y="${H - 7}" font-size="9.5" font-family="system-ui,-apple-system,sans-serif" text-anchor="middle" fill="var(--color-text-tertiary)">${h}s</text>`).join('');
            const outX = sx(p.study_max);
            const curE = expected(study, sleep);
            const dot = (h, v, fill, r) => `<circle cx="${sx(h).toFixed(1)}" cy="${sy(v).toFixed(1)}" r="${r}" fill="${fill}" stroke="var(--color-background-primary)" stroke-width="1.8"/>`;
            document.getElementById('wi-chart').innerHTML = `
                ${grid}${xt}
                <rect x="${outX.toFixed(1)}" y="${T}" width="${(W - R - outX).toFixed(1)}" height="${H - T - B}" fill="var(--color-border-tertiary)" opacity="0.35"/>
                <text x="${((outX + W - R) / 2).toFixed(1)}" y="${T + 13}" font-size="9" font-family="system-ui,-apple-system,sans-serif" text-anchor="middle" fill="var(--color-text-tertiary)">veri dışı</text>
                <polygon points="${top.concat(bot).join(' ')}" fill="#7C3AED" opacity="0.14"/>
                <path d="${line}" fill="none" stroke="#7C3AED" stroke-width="2"/>
                <line x1="${sx(study).toFixed(1)}" x2="${sx(study).toFixed(1)}" y1="${sy(curE).toFixed(1)}" y2="${sy(0).toFixed(1)}" stroke="#7C3AED" stroke-width="1" stroke-dasharray="2,2" opacity="0.45"/>
                ${dot(baseStudy, baseExp, 'var(--color-text-tertiary)', 4)}
                ${dot(study, curE, '#7C3AED', 5)}`;
        }

        function update() {
            const study = +studyEl.value;
            const sleep = +sleepEl.value;
            const e = expected(study, sleep), d = e - baseExp;

            document.getElementById('wi-study-val').textContent = `${fmt(study)} saat`;
            document.getElementById('wi-sleep-val').textContent = `${fmt(sleep)} saat`;

            // Uyku durumu rozeti ve canlı sağlık değerlendirmesi
            const badge = document.getElementById('wi-sleep-badge');
            const sleepBox = document.getElementById('wi-sleep-note');
            let sleepColor = '#1D9E75';
            if (sleep < p.sleep_min) {
                sleepColor = '#E8923C';
                sleepEl.style.accentColor = sleepColor;
                badge.textContent = 'Yetersiz';
                badge.style.background = 'var(--acc-gold-bg)';
                badge.style.color = 'var(--acc-gold-fg)';
                sleepBox.style.background = 'var(--acc-gold-bg)';
                sleepBox.style.color = 'var(--acc-gold-fg)';
                sleepBox.style.border = '1px solid var(--acc-gold-bd)';
                sleepBox.textContent = `⚠️ ${fmt(sleep)} saat uyku önerilen ${p.sleep_min}–${p.sleep_max} saatin altında. Yetersiz uyku dikkat, hafıza ve sınav performansını düşürür; en az ${p.sleep_min} saati hedefle.`;
            } else if (sleep <= p.sleep_max) {
                sleepColor = '#1D9E75';
                sleepEl.style.accentColor = sleepColor;
                badge.textContent = 'İdeal ✓';
                badge.style.background = 'var(--acc-green-bg)';
                badge.style.color = 'var(--acc-green-fg)';
                sleepBox.style.background = 'var(--acc-green-bg)';
                sleepBox.style.color = 'var(--acc-green-fg)';
                sleepBox.style.border = '1px solid var(--acc-green-bd)';
                sleepBox.textContent = `✅ ${fmt(sleep)} saat uyku önerilen ${p.sleep_min}–${p.sleep_max} saat aralığında — sürdürülebilir ve sağlıklı bir dinlenme düzeni.`;
            } else {
                sleepColor = '#378ADD';
                sleepEl.style.accentColor = sleepColor;
                badge.textContent = 'Üstünde';
                badge.style.background = 'var(--acc-blue-bg)';
                badge.style.color = 'var(--acc-blue-fg)';
                sleepBox.style.background = 'var(--acc-blue-bg)';
                sleepBox.style.color = 'var(--acc-blue-fg)';
                sleepBox.style.border = '1px solid var(--acc-blue-bd)';
                sleepBox.textContent = `ℹ️ ${fmt(sleep)} saat uyku önerilen ${p.sleep_min}–${p.sleep_max} saatin üstünde. Gün içinde hâlâ yorgun hissediyorsan uyku saatlerini düzenlemeyi düşünebilirsin.`;
            }

            // 24 saatlik günlük denge çubuğu
            const free = Math.max(0, 24 - sleep - study);
            const sleepPct = (Math.min(sleep, 24) / 24) * 100;
            const studyPct = (Math.min(study, Math.max(0, 24 - sleep)) / 24) * 100;
            const barSleep = document.getElementById('wi-bar-sleep');
            barSleep.style.width = `${sleepPct.toFixed(1)}%`;
            barSleep.style.backgroundColor = sleepColor;
            document.getElementById('wi-bar-study').style.width = `${studyPct.toFixed(1)}%`;
            document.getElementById('wi-dot-sleep').style.backgroundColor = sleepColor;
            document.getElementById('wi-lbl-sleep').textContent = `${fmt(sleep)} sa`;
            document.getElementById('wi-lbl-study').textContent = `${fmt(study)} sa`;
            document.getElementById('wi-lbl-free').textContent = `${fmt(free)} sa`;
            const balSummary = document.getElementById('wi-balance-summary');
            balSummary.textContent = free < 6 ? `⚠️ Kalan: ${fmt(free)} sa` : `Kalan zaman: ${fmt(free)} sa`;
            balSummary.style.color = free < 6 ? 'var(--acc-gold-fg)' : 'var(--color-text-tertiary)';

            document.getElementById('wi-exp').textContent = `~${fmt(e)}`;
            const deltaEl = document.getElementById('wi-delta');
            deltaEl.textContent = Math.abs(d) < 0.05 ? '' : `${d > 0 ? '▲ +' : '▼ '}${fmt(d)}`;
            deltaEl.style.color = d >= 0 ? 'var(--acc-green-fg)' : 'var(--acc-red-fg)';
            const [lo, hi] = band(study, sleep);
            document.getElementById('wi-range').textContent =
                `${fmt(lo)}–${fmt(hi)} · ${p.level_names[tier(e)]}`;

            const notes = [];
            if (study > p.study_max) {
                notes.push(`⚠️ Veride günde ${fmt(p.study_max)} saatten fazla çalışan öğrenci yok; bu noktadan sonra tahmin artmaz ve güvenilmez.`);
            }
            if (sleep < p.sleep_min && sleep < baseSleep && study > baseStudy) {
                notes.push(`⚠️ Çalışma süresini uykudan kısarak artırmak uzun vadede verimi düşürür.`);
            }
            if (study + sleep > 18) {
                notes.push(`⏳ Çalışma + uyku toplamı ${fmt(study + sleep)} saat — okul, yemek ve dinlenme için günün sadece ${fmt(24 - study - sleep)} saati kalıyor.`);
            }
            document.getElementById('wi-notes').innerHTML = notes.map(n => `<div style="margin-top:4px;">${n}</div>`).join('');
            drawChart(study, sleep);
        }
        studyEl.addEventListener('input', update);
        sleepEl.addEventListener('input', update);
        update();
    }

    const navIlerleme = document.getElementById('nav-ilerleme');
    if (navIlerleme) {
        navIlerleme.addEventListener('click', async () => {
            modalTitle.innerText = "İlerleme Raporu";
            modalTitle.style.color = '#185FA5';
            modalDot.style.backgroundColor = '#378ADD';
            modalBody.innerHTML = `<div style="text-align:center;padding:30px;color:var(--color-text-tertiary);">Yükleniyor...</div>`;
            modal.classList.add('show');

            try {
                const res = await fetch(`${API_BASE}/api/analytics`, { headers: authHeaders() });
                if (!res.ok) throw new Error();
                const data = await res.json();
                const analyses = data.analyses || [];

                if (!analyses.length) {
                    modalBody.innerHTML = `
                        <div style="text-align:center;padding:40px 20px;color:var(--color-text-tertiary);">
                            <div style="font-size:32px;margin-bottom:12px;">📊</div>
                            <div style="font-size:14px;">Henüz analiz yapılmamış.<br>İlk analizini yaptıktan sonra burada görünecek.</div>
                        </div>`;
                    return;
                }

                const last  = analyses[analyses.length - 1];
                const first = analyses[0];
                const trend = analyses.length > 1 ? last.genel - first.genel : null;
                const trendColor = trend >= 0 ? '#1D9E75' : '#d94f4f';

                const dersler = [
                    { isim: 'Matematik', deger: last.mat, renk: '#1D9E75' },
                    { isim: 'Fizik',     deger: last.fiz, renk: '#378ADD' },
                    { isim: 'Kimya',     deger: last.kim, renk: '#D85A30' },
                ];
                const guclu = [...dersler].sort((a,b) => b.deger - a.deger)[0];
                const zayif = [...dersler].sort((a,b) => a.deger - b.deger)[0];

                modalBody.innerHTML = `
                    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:16px;">
                        <div style="background:var(--color-background-secondary);border-radius:10px;padding:12px;text-align:center;">
                            <div style="font-size:11px;color:var(--color-text-tertiary);margin-bottom:4px;">Genel Ortalama</div>
                            <div style="font-size:24px;font-weight:700;color:#1D9E75;">${last.genel}</div>
                            <div style="font-size:10px;color:var(--color-text-tertiary);">Son analiz</div>
                        </div>
                        <div style="background:var(--color-background-secondary);border-radius:10px;padding:12px;text-align:center;">
                            <div style="font-size:11px;color:var(--color-text-tertiary);margin-bottom:4px;">En Güçlü</div>
                            <div style="font-size:18px;font-weight:700;color:#0F6E56;">${guclu.isim}</div>
                            <div style="font-size:10px;color:var(--color-text-tertiary);">Ort. ${guclu.deger}/100</div>
                        </div>
                        <div style="background:var(--color-background-secondary);border-radius:10px;padding:12px;text-align:center;">
                            <div style="font-size:11px;color:var(--color-text-tertiary);margin-bottom:4px;">Gelişmeli</div>
                            <div style="font-size:18px;font-weight:700;color:#185FA5;">${zayif.isim}</div>
                            <div style="font-size:10px;color:var(--color-text-tertiary);">Ort. ${zayif.deger}/100</div>
                        </div>
                    </div>

                    <div style="background:var(--color-background-primary);border:1px solid rgba(0,0,0,0.08);border-radius:12px;padding:16px;margin-bottom:12px;">
                        <div style="font-size:13px;font-weight:600;color:var(--color-text-primary);margin-bottom:14px;">Son Analiz Performansı
                            <span style="font-size:11px;font-weight:400;color:var(--color-text-tertiary);margin-left:6px;">${last.tarih}</span>
                        </div>
                        ${dersler.map(d => `
                        <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
                            <div style="font-size:12px;color:var(--color-text-secondary);min-width:68px;">${d.isim}</div>
                            <div style="flex:1;background:#f0f0ee;border-radius:20px;height:7px;">
                                <div style="width:${d.deger}%;background:${d.renk};height:7px;border-radius:20px;transition:width 0.5s;"></div>
                            </div>
                            <div style="font-size:12px;font-weight:600;color:${d.renk};min-width:28px;text-align:right;">${d.deger}</div>
                        </div>`).join('')}
                        ${trend !== null ? `
                        <div style="margin-top:12px;padding-top:12px;border-top:1px solid rgba(0,0,0,0.06);font-size:12px;color:var(--color-text-secondary);">
                            İlk analizden bu yana: <span style="color:${trendColor};font-weight:700;">${trend >= 0 ? '+' : ''}${trend} puan</span>
                            <span style="color:var(--color-text-tertiary);"> (${analyses.length} analiz)</span>
                        </div>` : ''}
                    </div>
                `;
            } catch {
                modalBody.innerHTML = `<div style="color:#d94f4f;padding:20px;text-align:center;">Veriler yüklenemedi.</div>`;
            }
        });
    }

    // Kutucuklardaki sayılar değiştikçe renkleri güncelleyen fonksiyon
    document.querySelectorAll('.grow').forEach(row => {
        const input = row.querySelector('.ginput');
        const scoreBox = row.querySelector('.gscore');
        
        input.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') e.preventDefault();
        });
        input.addEventListener('input', (e) => {
            let val = parseInt(e.target.value) || 0;
            if (input.id === 'uyku-saati' || input.id === 'calisma-saati') {
                 if (val > 24) val = 24; if(val < 0) val = 0;
                 scoreBox.innerText = val;
                 if (input.id === 'uyku-saati') {
                     scoreBox.className = 'gscore ' + (val < 6 ? 'sl' : (val <= 8 ? 'sh' : 'sm'));
                 } else {
                     scoreBox.className = 'gscore ' + (val < 2 ? 'sl' : (val < 4 ? 'sm' : 'sh'));
                 }
            } else {
                if(val > 100) val = 100; if(val < 0) val = 0;
                scoreBox.innerText = val;
                scoreBox.className = 'gscore ' + (val < 60 ? 'sl' : (val < 80 ? 'sm' : 'sh'));
            }
        });
    });

    document.getElementById('analizBtn').addEventListener('click', async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const btn = document.getElementById('analizBtn');
        const alan = document.getElementById('ai-sonuc-alani');
        
        try {
            const notlar = {
                mat: [Number(document.getElementById('mat1').value), Number(document.getElementById('mat2').value), Number(document.getElementById('mat3').value)],
                fiz: [Number(document.getElementById('fiz1').value), Number(document.getElementById('fiz2').value), Number(document.getElementById('fiz3').value)],
                kim: [Number(document.getElementById('kim1').value), Number(document.getElementById('kim2').value), Number(document.getElementById('kim3').value)]
            };

            const allGrades = [...notlar.mat, ...notlar.fiz, ...notlar.kim];
            const areAllSame = allGrades.every(val => val === allGrades[0]);
            const hasZero = allGrades.includes(0);

            if (areAllSame || hasZero) {
                alert("Tüm notlar aynı olamaz veya '0' not girilemez. Lütfen bir kez daha girin.");
                return;
            }

            const rutinler = {
                uyku: Number(document.getElementById('uyku-saati').value),
                calisma: Number(document.getElementById('calisma-saati').value)
            };

            const ortalamalar = {
                mat: Math.round((notlar.mat[0] + notlar.mat[1] + notlar.mat[2]) / 3),
                fiz: Math.round((notlar.fiz[0] + notlar.fiz[1] + notlar.fiz[2]) / 3),
                kim: Math.round((notlar.kim[0] + notlar.kim[1] + notlar.kim[2]) / 3)
            };

            btn.disabled = true;
            btn.innerText = "Sunucuya bağlanılıyor...";
            alan.style.opacity = "0.4";

            btn.innerText = "Analiz Ediliyor...";

            const _ctrl = new AbortController();
            const _tid = setTimeout(() => _ctrl.abort(), 90000);
            let response;
            try {
                response = await fetch(`${API_BASE}/api/analyze`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json", ...authHeaders() },
                    body: JSON.stringify({ notlar, rutinler }),
                    signal: _ctrl.signal
                });
            } finally {
                clearTimeout(_tid);
            }

            if (!response.ok) {
                let msg = `Sunucu hatası (${response.status})`;
                try {
                    const errData = await response.json();
                    if (typeof errData.detail === "string") {
                        msg = errData.detail;
                    } else if (Array.isArray(errData.detail)) {
                        msg = errData.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
                    }
                } catch (_) { /* ignore */ }
                throw new Error(msg);
            }

            const payload = await response.json();
            const aiSonuc = payload.ai;
            if (!aiSonuc || typeof aiSonuc !== "object") {
                throw new Error("Sunucudan geçersiz yanıt alındı.");
            }

            const genelOrt = Math.round((ortalamalar.mat + ortalamalar.fiz + ortalamalar.kim) / 3);

            renderGapCard(payload.gap);
            renderInsightsCard(payload.cross_subject, payload.history_trend, payload.exam_analysis);
            window._lastGap = payload.gap || null;

            const derslerArr = [
                {isim: 'Matematik', ort: ortalamalar.mat, id: 'mat', color: '#1D9E75'},
                {isim: 'Fizik', ort: ortalamalar.fiz, id: 'fiz', color: '#378ADD'},
                {isim: 'Kimya', ort: ortalamalar.kim, id: 'kim', color: '#D85A30'}
            ];

            const onceki = getPreviousPerformance() || { mat: null, fiz: null, kim: null, uyku: null, calisma: null };
            const trMat = formatTrend(ortalamalar.mat, onceki.mat);
            const trFiz = formatTrend(ortalamalar.fiz, onceki.fiz);
            const trKim = formatTrend(ortalamalar.kim, onceki.kim);
            const trUyku = formatTrend(rutinler.uyku, onceki.uyku);
            const trCalisma = formatTrend(rutinler.calisma, onceki.calisma);
            derslerArr.sort((a, b) => b.ort - a.ort);
            
            // En güçlü / gelişmeli derse en yüksek ve en düşük ortalamalı dersler
            // (kutular kaldırıldı; değişkenler aşağıda kaydetme/özet için hâlâ kullanılıyor)
            const guclu = derslerArr[0];
            const zayif = derslerArr[2];

            ['mat', 'fiz', 'kim'].forEach(ders => {
                document.getElementById(`ui-${ders}-score`).innerText = ortalamalar[ders];
                document.getElementById(`ui-${ders}-bar`).style.width = ortalamalar[ders] + '%';
            });
            const uykuPercent = Math.max(0, Math.min(100, Math.round((rutinler.uyku / 24) * 100)));
            const calismaPercent = Math.max(0, Math.min(100, Math.round((rutinler.calisma / 24) * 100)));

            document.getElementById('ui-uyku-score').innerText = rutinler.uyku;
            document.getElementById('ui-uyku-bar').style.width = uykuPercent + '%';
            document.getElementById('ui-uyku-trend').innerText = trUyku;

            document.getElementById('ui-calisma-score').innerText = rutinler.calisma;
            document.getElementById('ui-calisma-bar').style.width = calismaPercent + '%';
            document.getElementById('ui-calisma-trend').innerText = trCalisma;

            // Önceki analiz değerlerine göre trendleri güncelle
            document.getElementById('ui-mat-trend').innerText = trMat;
            document.getElementById('ui-fiz-trend').innerText = trFiz;
            document.getElementById('ui-kim-trend').innerText = trKim;

            // React island'a (Akademik Özet) veriyi gönder
            window.dispatchEvent(new CustomEvent('eduai:analiz', { detail: {
                genelOrt,
                guclu: { isim: guclu.isim, ort: guclu.ort, color: guclu.color },
                zayif: { isim: zayif.isim, ort: zayif.ort, color: zayif.color },
                ortalamalar,
                rutinler
            }}));

            // GÜNCELLENEN KISIM: Ders isimleri sabit, AI yanıtı temizlenerek ekleniyor.
            // AI bazen "Matematik - Güçlü" diyebilir, replace ile baştaki tekrarı engelliyoruz.
            let matOzet = (aiSonuc.matematikDurum || aiSonuc.matematikBaslik || "").replace(/Matematik\s*[-—:]\s*/i, '');
            document.getElementById('ui-mat-baslik').innerText = `Matematik — ${matOzet}`;
            document.getElementById('ui-mat-tavsiyeler').innerHTML = aiSonuc.matematikTavsiyeler.map(t => 
                `<div class="aitem"><div class="adot" style="background:#1D9E75;"></div><div class="atext">${esc(t)}</div></div>`
            ).join('');

            let fizOzet = (aiSonuc.fizikDurum || aiSonuc.fizikBaslik || "").replace(/Fizik\s*[-—:]\s*/i, '');
            document.getElementById('ui-fiz-baslik').innerText = `Fizik — ${fizOzet}`;
            document.getElementById('ui-fiz-tavsiyeler').innerHTML = aiSonuc.fizikTavsiyeler.map(t => 
                `<div class="aitem"><div class="adot" style="background:#E24B4A;"></div><div class="atext">${esc(t)}</div></div>`
            ).join('');

            let kimOzet = (aiSonuc.kimyaDurum || aiSonuc.kimyaBaslik || "").replace(/Kimya\s*[-—:]\s*/i, '');
            document.getElementById('ui-kim-baslik').innerText = `Kimya — ${kimOzet}`;
            document.getElementById('ui-kim-tavsiyeler').innerHTML = aiSonuc.kimyaTavsiyeler.map(t => 
                `<div class="aitem"><div class="adot" style="background:#BA7517;"></div><div class="atext">${esc(t)}</div></div>`
            ).join('');

            let uykuOzet = (aiSonuc.uykuDurum || aiSonuc.uykuBaslik || "");
            document.getElementById('ui-uyku-baslik').innerText = `Uyku Düzeni — ${uykuOzet}`;
            document.getElementById('ui-uyku-tavsiyeler').innerHTML = (aiSonuc.uykuTavsiyeler || []).map(t => 
                `<div class="aitem"><div class="adot" style="background:#8B5CF6;"></div><div class="atext">${esc(t)}</div></div>`
            ).join('');

            let calismaOzet = (aiSonuc.calismaDurum || aiSonuc.calismaBaslik || "");
            document.getElementById('ui-calisma-baslik').innerText = `Ders Çalışma Saati — ${calismaOzet}`;
            document.getElementById('ui-calisma-tavsiyeler').innerHTML = (aiSonuc.calismaTavsiyeler || []).map(t => 
                `<div class="aitem"><div class="adot" style="background:#F59E0B;"></div><div class="atext">${esc(t)}</div></div>`
            ).join('');

            setPreviousPerformance({
                mat: ortalamalar.mat,
                fiz: ortalamalar.fiz,
                kim: ortalamalar.kim,
                uyku: rutinler.uyku,
                calisma: rutinler.calisma
            });

            alan.style.opacity = "1";
            alan.style.pointerEvents = "auto";
            window._coachHistory = [];
            document.getElementById('whatIfBtn').style.display = (payload.gap && payload.gap.simulator) ? "block" : "none";
            document.getElementById('pdfBtn').style.display = "block";
            document.getElementById('pathBtn').style.display = "block";
            document.getElementById('mailBtn').style.display = "block";
            window._lastInput = { notlar, rutinler };
            // Mail butonu için son rapor verisini sakla
            window._lastReport = {
                genel_ort: genelOrt,
                guclu: guclu.isim,
                zayif: zayif.isim,
                ai: aiSonuc
            };

        } catch (error) {
            const msg = error.name === "AbortError"
                ? "Sunucu 90 saniyede yanıt vermedi. Lütfen tekrar deneyin."
                : "İşlem sırasında bir hata oluştu:\n" + error.message;
            alert(msg);
        } finally {
            btn.disabled = false;
            btn.innerText = "Tekrar Analiz Et";
        }
    });

    document.getElementById('mailBtn').addEventListener('click', async () => {
        const btn = document.getElementById('mailBtn');
        if (!window._lastReport) { alert("Önce analiz yapın."); return; }
        const original = btn.innerText;
        btn.disabled = true;
        btn.innerText = "Gönderiliyor...";
        try {
            const res = await fetch(`${API_BASE}/api/send-report`, {
                method: "POST",
                headers: { "Content-Type": "application/json", ...authHeaders() },
                body: JSON.stringify(window._lastReport)
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data.detail || "Mail gönderilemedi.");
            btn.innerText = "✓ Gönderildi";
            alert(`Rapor mailin ${data.to} adresine gönderildi.`);
        } catch (err) {
            btn.innerText = original;
            alert("Mail gönderilemedi:\n" + err.message);
        } finally {
            btn.disabled = false;
            setTimeout(() => { btn.innerText = original; }, 3000);
        }
    });

    document.getElementById('whatIfBtn').addEventListener('click', () => {
        openWhatIfModal(window._lastGap);
    });

    // ── KOÇA SOR (Bağlamlı Takip Sohbeti) ─────────────────────────────────
    window._coachHistory = [];
    const COACH_QUICK_QUESTIONS = [
        "En zayıf dersim için bu hafta tam olarak ne çalışayım?",
        "Hafta içi 2 saat, hafta sonu 5 saat çalışsam nasıl böleyim?",
        "Yazılı–sözlü farkımı ve sınav kaygımı nasıl kapatırım?",
    ];

    function openCoachModal() {
        modalTitle.innerText = "💬 Koça Sor";
        modalTitle.style.color = "#047857";
        modalDot.style.backgroundColor = "#10B981";
        modalBody.innerHTML = `
            <div style="display:flex;flex-direction:column;gap:10px;">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;background:var(--acc-green-bg);border:1px solid var(--acc-green-bd);border-radius:8px;padding:8px 10px;font-size:11.5px;color:var(--acc-green-fg);">
                <span>🧠 Koç notlarını, fark analizini, çapraz ders teşhisini ve sınav gidişatını biliyor.</span>
                <button id="coachClearBtn" type="button" style="display:none;background:none;border:none;color:var(--acc-green-fg);font-size:11px;font-weight:600;cursor:pointer;white-space:nowrap;">🗑️ Temizle</button>
              </div>
              <div id="coach-messages" style="display:flex;flex-direction:column;gap:8px;min-height:180px;max-height:320px;overflow-y:auto;padding:4px 2px;"></div>
              <div style="display:flex;gap:8px;align-items:center;border-top:1px solid var(--color-border-tertiary);padding-top:10px;">
                <input id="coach-input" type="text" maxlength="600" placeholder="Koçuna bir soru sor..."
                       style="flex:1;border:1px solid var(--color-border-secondary);border-radius:8px;padding:9px 11px;font-size:12.5px;outline:none;background:var(--color-background-primary);color:var(--color-text-primary);"/>
                <button id="coach-send" type="button"
                        style="background:#047857;color:#fff;border:none;border-radius:8px;padding:9px 14px;font-size:12.5px;font-weight:600;cursor:pointer;white-space:nowrap;">Gönder</button>
              </div>
            </div>`;
        modal.classList.add('show');

        const msgBox = document.getElementById('coach-messages');
        const inputEl = document.getElementById('coach-input');
        const sendBtn = document.getElementById('coach-send');
        const clearBtn = document.getElementById('coachClearBtn');
        let sending = false;

        function renderMessages(showTyping = false) {
            clearBtn.style.display = window._coachHistory.length ? 'inline-block' : 'none';
            if (!window._coachHistory.length && !showTyping) {
                msgBox.innerHTML = `
                    <div style="font-size:11.5px;color:var(--color-text-tertiary);margin-bottom:4px;">Hızlı başlangıç soruları:</div>
                    <div style="display:flex;flex-direction:column;gap:6px;">
                      ${COACH_QUICK_QUESTIONS.map(q => `
                        <button type="button" class="coach-quick" data-q="${esc(q)}"
                                style="text-align:left;padding:8px 11px;border-radius:8px;border:1px solid var(--color-border-tertiary);background:var(--color-background-secondary);color:var(--color-text-primary);font-size:12px;cursor:pointer;line-height:1.4;">
                          💬 ${esc(q)}
                        </button>`).join('')}
                    </div>`;
                msgBox.querySelectorAll('.coach-quick').forEach(b => {
                    b.addEventListener('click', () => sendQuestion(b.getAttribute('data-q')));
                });
                return;
            }

            const bubbles = window._coachHistory.map(m => {
                const isUser = m.role === 'user';
                const formatted = esc(m.content).replace(/\n/g, '<br>');
                return `
                    <div style="display:flex;justify-content:${isUser ? 'flex-end' : 'flex-start'};">
                      <div style="max-width:85%;padding:9px 12px;border-radius:10px;font-size:12.5px;line-height:1.55;
                                  ${isUser
                                    ? 'background:#047857;color:#fff;border-bottom-right-radius:3px;'
                                    : 'background:var(--color-background-secondary);color:var(--color-text-primary);border:1px solid var(--color-border-tertiary);border-bottom-left-radius:3px;'}">
                        ${formatted}
                      </div>
                    </div>`;
            });
            if (showTyping) {
                bubbles.push(`
                    <div style="display:flex;justify-content:flex-start;">
                      <div style="padding:8px 12px;border-radius:10px;font-size:12px;color:var(--color-text-tertiary);background:var(--color-background-secondary);border:1px solid var(--color-border-tertiary);">
                        Koç düşünüyor...
                      </div>
                    </div>`);
            }
            msgBox.innerHTML = bubbles.join('');
            msgBox.scrollTop = msgBox.scrollHeight;
        }

        async function sendQuestion(rawText) {
            const text = (rawText || '').trim();
            if (!text || sending) return;
            if (window._coachHistory.length >= 16) {
                alert("Bu oturumda 8 soru sınırına ulaştın. Devam etmek için sohbeti temizleyebilirsin.");
                return;
            }
            sending = true;
            sendBtn.disabled = true;
            inputEl.disabled = true;
            inputEl.value = '';
            window._coachHistory.push({ role: 'user', content: text });
            renderMessages(true);

            try {
                const form = _currentFormInput();
                const res = await fetch(`${API_BASE}/api/coach-chat`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json", ...authHeaders() },
                    body: JSON.stringify({
                        notlar: form.notlar,
                        rutinler: form.rutinler,
                        messages: window._coachHistory,
                    }),
                });
                const data = await res.json().catch(() => ({}));
                if (!res.ok) throw new Error(data.detail || `Sunucu hatası (${res.status})`);
                window._coachHistory.push({ role: 'assistant', content: data.reply || '' });
            } catch (err) {
                window._coachHistory.push({ role: 'assistant', content: `⚠️ Yanıt alınamadı: ${err.message}` });
            } finally {
                sending = false;
                sendBtn.disabled = false;
                inputEl.disabled = false;
                renderMessages(false);
                inputEl.focus();
            }
        }

        sendBtn.addEventListener('click', () => sendQuestion(inputEl.value));
        inputEl.addEventListener('keydown', e => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendQuestion(inputEl.value);
            }
        });
        clearBtn.addEventListener('click', () => {
            window._coachHistory = [];
            renderMessages(false);
            inputEl.focus();
        });

        renderMessages(false);
        inputEl.focus();
    }

    const coachFabEl = document.getElementById('coachFab');
    if (coachFabEl) coachFabEl.addEventListener('click', openCoachModal);

    function _currentFormInput() {
        if (window._lastInput) return window._lastInput;
        const val = (id, def) => {
            const el = document.getElementById(id);
            const n = el ? parseFloat(el.value) : NaN;
            return Number.isFinite(n) ? n : def;
        };
        return {
            notlar: {
                mat: [val('mat1', 72), val('mat2', 85), val('mat3', 90)],
                fiz: [val('fiz1', 55), val('fiz2', 61), val('fiz3', 70)],
                kim: [val('kim1', 78), val('kim2', 82), val('kim3', 75)],
            },
            rutinler: {
                uyku: val('uyku-saati', 7),
                calisma: val('calisma-saati', 3),
            },
        };
    }

    async function generateNewLearningPath() {
        modalTitle.innerText = "📚 Kişisel Öğrenme Yolun";
        modalTitle.style.color = "#6d28d9";
        modalDot.style.backgroundColor = "#8b5cf6";
        modalBody.innerHTML = `<div style="text-align:center;padding:30px;color:var(--color-text-tertiary);">4 haftalık öğrenme yolun hazırlanıyor...</div>`;
        modal.classList.add('show');
        try {
            const res = await fetch(`${API_BASE}/api/learning-path`, {
                method: "POST",
                headers: { "Content-Type": "application/json", ...authHeaders() },
                body: JSON.stringify(_currentFormInput())
            });
            if (!res.ok) {
                let msg = `Sunucu hatası (${res.status})`;
                try { const e = await res.json(); if (typeof e.detail === "string") msg = e.detail; } catch {}
                throw new Error(msg);
            }
            const data = await res.json();
            renderLearningPath(data);
        } catch (err) {
            modalBody.innerHTML = `<div style="color:#d94f4f;padding:16px;">Öğrenme yolu oluşturulamadı:<br>${esc(err.message)}</div>`;
        }
    }

    async function openLearningPath() {
        modalTitle.innerText = "📚 Kişisel Öğrenme Yolun";
        modalTitle.style.color = "#6d28d9";
        modalDot.style.backgroundColor = "#8b5cf6";
        modalBody.innerHTML = `<div style="text-align:center;padding:30px;color:var(--color-text-tertiary);">Yükleniyor...</div>`;
        modal.classList.add('show');
        try {
            const res = await fetch(`${API_BASE}/api/learning-path/latest`, { headers: authHeaders() });
            if (res.ok) {
                const saved = await res.json();
                if (saved && saved.exists && saved.plan) {
                    renderLearningPath(saved);
                    return;
                }
            }
        } catch (_) { /* giriş yoksa veya ağ hatasıysa yeni üret */ }
        await generateNewLearningPath();
    }

    document.getElementById('pathBtn').addEventListener('click', openLearningPath);
    const navLp = document.getElementById('nav-ogrenme-yolu');
    if (navLp) navLp.addEventListener('click', openLearningPath);

    function renderLearningPath(data) {
        const plan = data && data.plan ? data.plan : data;
        if (!plan || !Array.isArray(plan.haftalar)) {
            alert("Geçersiz öğrenme yolu yanıtı.");
            return;
        }
        const pathId = data && data.id ? data.id : null;
        const completedSet = new Set(Array.isArray(data && data.completed) ? data.completed : []);
        const createdAt = (data && data.created_at) || "";
        const colors = { matematik: "#1D9E75", fizik: "#378ADD", kimya: "#D85A30" };

        let totalTasks = 0;
        const haftalarHtml = plan.haftalar.map(h => {
            const gorevlerHtml = ["matematik", "fizik", "kimya"].map(ders => {
                const items = (h.gorevler && h.gorevler[ders]) || [];
                if (!items.length) return "";
                const rows = items.map((t, idx) => {
                    totalTasks += 1;
                    const key = `${h.hafta}:${ders}:${idx}`;
                    const done = completedSet.has(key);
                    return `
                        <label style="display:flex;align-items:flex-start;gap:8px;margin-bottom:6px;cursor:pointer;font-size:12.5px;line-height:1.5;color:var(--color-text-primary);">
                            <input type="checkbox" class="lp-task-cb" data-key="${esc(key)}" ${done ? "checked" : ""}
                                   style="margin-top:3px;accent-color:${colors[ders]};cursor:pointer;flex-shrink:0;">
                            <span class="lp-task-txt" style="${done ? 'text-decoration:line-through;opacity:0.55;' : ''}">${esc(t)}</span>
                        </label>`;
                }).join("");
                return `
                    <div style="margin-top:10px;">
                        <div style="font-size:12px;font-weight:600;color:${colors[ders]};text-transform:capitalize;margin-bottom:6px;">${ders}</div>
                        ${rows}
                    </div>`;
            }).join("");
            return `
                <div style="border:1px solid var(--color-border-tertiary);border-radius:10px;padding:14px;margin-bottom:14px;background:var(--color-background-primary);">
                    <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">
                        <div style="width:28px;height:28px;border-radius:8px;background:var(--acc-purple-bg);color:var(--acc-purple-fg);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;">${h.hafta}</div>
                        <div style="flex:1;">
                            <div style="font-size:14px;font-weight:600;color:var(--color-text-primary);">Hafta ${esc(h.hafta)}</div>
                            <div style="font-size:12px;color:var(--color-text-secondary);">${esc(h.odak || "")}</div>
                        </div>
                    </div>
                    ${gorevlerHtml}
                    ${h.motivasyon ? `<div style="margin-top:12px;padding:10px;background:var(--color-background-secondary);border-radius:8px;font-size:12px;color:var(--color-text-secondary);font-style:italic;">💡 ${esc(h.motivasyon)}</div>` : ""}
                </div>`;
        }).join("");

        const pct = totalTasks ? Math.round((completedSet.size / totalTasks) * 100) : 0;

        modalTitle.innerText = "📚 Kişisel Öğrenme Yolun";
        modalTitle.style.color = "#6d28d9";
        modalDot.style.backgroundColor = "#8b5cf6";
        modalBody.innerHTML = `
            <div style="background:var(--color-background-secondary);border:1px solid var(--color-border-tertiary);border-radius:10px;padding:10px 12px;margin-bottom:12px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                    <span id="lp-progress-lbl" style="font-size:12px;font-weight:700;color:var(--acc-purple-fg);">İlerleme: %${pct} (${completedSet.size}/${totalTasks} görev)</span>
                    <div style="display:flex;align-items:center;gap:8px;">
                        ${createdAt ? `<span style="font-size:10.5px;color:var(--color-text-tertiary);">${createdAt}</span>` : ""}
                        <button id="lpRegenBtn" type="button" style="padding:4px 10px;border-radius:6px;border:1px solid var(--acc-purple-bd);background:var(--acc-purple-bg);color:var(--acc-purple-fg);font-size:11px;font-weight:600;cursor:pointer;">🔄 Yeni Plan Oluştur</button>
                    </div>
                </div>
                <div style="height:8px;border-radius:999px;background:var(--color-border-tertiary);overflow:hidden;">
                    <div id="lp-progress-bar" style="height:100%;width:${pct}%;background:#7C3AED;transition:width .2s ease;"></div>
                </div>
            </div>
            <div id="learningPathContent">
                ${plan.ozet ? `<div style="padding:12px;background:var(--acc-purple-bg);border:1px solid var(--acc-purple-bd);border-radius:10px;margin-bottom:12px;font-size:12.5px;color:var(--acc-purple-fg);line-height:1.5;">${esc(plan.ozet)}</div>` : ""}
                ${plan.haftalikToplamSaat ? `<div style="font-size:12px;color:var(--color-text-secondary);margin-bottom:12px;">Haftalık toplam çalışma: <b>${esc(plan.haftalikToplamSaat)} saat</b></div>` : ""}
                ${haftalarHtml}
            </div>
            <button id="learningPathPdfBtn" style="margin-top:8px;width:100%;background:#6d28d9;color:#fff;border:none;border-radius:8px;padding:10px 16px;font-size:13px;font-weight:600;cursor:pointer;">📄 PDF İndir</button>
        `;
        modal.classList.add('show');

        const syncProgress = async () => {
            const doneCount = completedSet.size;
            const pNow = totalTasks ? Math.round((doneCount / totalTasks) * 100) : 0;
            const lbl = document.getElementById('lp-progress-lbl');
            const bar = document.getElementById('lp-progress-bar');
            if (lbl) lbl.textContent = `İlerleme: %${pNow} (${doneCount}/${totalTasks} görev)`;
            if (bar) bar.style.width = `${pNow}%`;
            if (!pathId) return;
            try {
                await fetch(`${API_BASE}/api/learning-path/${pathId}/progress`, {
                    method: "PATCH",
                    headers: { "Content-Type": "application/json", ...authHeaders() },
                    body: JSON.stringify({ completed: Array.from(completedSet) }),
                });
            } catch (_) { /* sessiz geç */ }
        };

        modalBody.querySelectorAll('.lp-task-cb').forEach(cb => {
            cb.addEventListener('change', () => {
                const key = cb.getAttribute('data-key');
                const txt = cb.parentElement.querySelector('.lp-task-txt');
                if (cb.checked) {
                    completedSet.add(key);
                    if (txt) { txt.style.textDecoration = 'line-through'; txt.style.opacity = '0.55'; }
                } else {
                    completedSet.delete(key);
                    if (txt) { txt.style.textDecoration = 'none'; txt.style.opacity = '1'; }
                }
                syncProgress();
            });
        });

        const regenBtn = document.getElementById('lpRegenBtn');
        if (regenBtn) regenBtn.addEventListener('click', generateNewLearningPath);

        const lpPdfBtn = document.getElementById('learningPathPdfBtn');
        lpPdfBtn.addEventListener('click', () => {
            const target = document.getElementById('learningPathContent');
            const opt = {
                margin:      0.4,
                filename:    'EduAI_Ogrenme_Yolum.pdf',
                image:       { type: 'jpeg', quality: 0.98 },
                html2canvas: { scale: 2 },
                jsPDF:       { unit: 'in', format: 'a4', orientation: 'portrait' }
            };
            const original = lpPdfBtn.innerText;
            lpPdfBtn.disabled = true;
            lpPdfBtn.innerText = "İndiriliyor...";
            html2pdf().set(opt).from(target).save().then(() => {
                lpPdfBtn.disabled = false;
                lpPdfBtn.innerText = original;
            });
        });
    }

    // ── MODEL KARTI (Şeffaflık Penceresi) ─────────────────────────────────
    async function openModelCardModal() {
        modalTitle.innerText = "🧠 Modeller Nasıl Çalışıyor?";
        modalTitle.style.color = "#0284c7";
        modalDot.style.backgroundColor = "#0EA5E9";
        modalBody.innerHTML = `<div style="text-align:center;padding:30px;color:var(--color-text-tertiary);">Model metrikleri yükleniyor...</div>`;
        modal.classList.add('show');

        try {
            const res = await fetch(`${API_BASE}/api/model-card`);
            if (!res.ok) throw new Error("Model kartı alınamadı.");
            const data = await res.json();

            const ds = data.dataset || {};
            const modelCards = (data.models || []).map(m => {
                const metricPills = Object.entries(m.metrics || {}).map(([k, v]) => `
                    <div style="background:var(--color-background-secondary);border:1px solid var(--color-border-tertiary);border-radius:7px;padding:6px 8px;">
                        <div style="font-size:10px;color:var(--color-text-tertiary);">${k}</div>
                        <div style="font-size:12px;font-weight:700;color:var(--color-text-primary);">${v}</div>
                    </div>`).join("");

                const profilesHtml = Array.isArray(m.profiles) && m.profiles.length ? `
                    <div style="margin-top:8px;display:flex;flex-direction:column;gap:4px;">
                        ${m.profiles.map(p => `
                            <div style="font-size:11px;padding:5px 8px;border-radius:6px;background:var(--color-background-secondary);color:var(--color-text-secondary);display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                                <b>${p.name} (%${Math.round(p.share * 100)})</b>
                                <span>Ort ${p.center.avg_score} · Std ${p.center.score_std} · ${p.center.study_hours}s çalış · ${p.center.sleep_hours}s uyku</span>
                            </div>`).join("")}
                    </div>` : "";

                return `
                    <div style="border:1px solid var(--color-border-tertiary);border-radius:10px;padding:12px 14px;margin-bottom:10px;background:var(--color-background-primary);">
                        <div style="font-size:13px;font-weight:700;color:var(--color-text-primary);margin-bottom:2px;">${m.title}</div>
                        <div style="font-size:11px;color:#0284c7;font-weight:600;margin-bottom:6px;">${m.algorithm}</div>
                        <div style="font-size:12px;line-height:1.5;color:var(--color-text-secondary);margin-bottom:8px;">${m.purpose}</div>
                        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px;">${metricPills}</div>
                        ${profilesHtml}
                        ${m.guardrail ? `<div style="margin-top:8px;font-size:11px;line-height:1.5;color:var(--color-text-tertiary);border-top:1px dashed var(--color-border-tertiary);padding-top:6px;">🛡️ ${m.guardrail}</div>` : ""}
                    </div>`;
            }).join("");

            modalBody.innerHTML = `
                <div style="background:var(--acc-blue-bg);border:1px solid var(--acc-blue-bd);border-radius:10px;padding:10px 12px;margin-bottom:12px;font-size:11.5px;line-height:1.55;color:var(--acc-blue-fg);">
                    <div style="font-weight:700;margin-bottom:3px;">📂 Eğitim Verisi: ${ds.name || ''} (${ds.rows || 0} kayıt · Salt okunur ✓)</div>
                    <div>${ds.privacy_note || ''}</div>
                </div>
                ${modelCards}`;
        } catch (err) {
            modalBody.innerHTML = `<div style="color:#d94f4f;padding:16px;">${err.message}</div>`;
        }
    }

    const navModelCard = document.getElementById('nav-model-karti');
    if (navModelCard) navModelCard.addEventListener('click', openModelCardModal);
    const btnModelCard = document.getElementById('modelCardBtn');
    if (btnModelCard) btnModelCard.addEventListener('click', openModelCardModal);

    document.getElementById('pdfBtn').addEventListener('click', () => {
        const btn = document.getElementById('pdfBtn');
        const alan = document.getElementById('ai-sonuc-alani');
        const opt = {
            margin:       0.4,
            filename:     'EduAI_Tavsiye_Raporum.pdf',
            image:        { type: 'jpeg', quality: 0.98 },
            html2canvas:  { scale: 2 },
            jsPDF:        { unit: 'in', format: 'a4', orientation: 'portrait' }
        };
        btn.innerText = "İndiriliyor...";
        html2pdf().set(opt).from(alan).save().then(() => {
            btn.innerText = "📄 PDF İndir";
        });
    });

    // ── RAPORLAR ──────────────────────────────────────────
    let _analyticsChart = null;

    document.getElementById('nav-raporlar').addEventListener('click', async () => {
        modalTitle.innerText = "📊 Öğrenme Analitiği";
        modalTitle.style.color = "#E74C3C";
        modalDot.style.backgroundColor = "#E74C3C";
        modalBody.innerHTML = `<div style="text-align:center;padding:20px;color:var(--color-text-tertiary);">Yükleniyor...</div>`;
        modal.classList.add('show');

        try {
            const res = await fetch(`${API_BASE}/api/analytics`, { headers: authHeaders() });
            if (!res.ok) throw new Error("Veri alınamadı");
            const data = await res.json();
            renderAnalytics(data.analyses, data.trend);
        } catch (err) {
            modalBody.innerHTML = `<div style="color:#d94f4f;padding:20px;">${err.message}</div>`;
        }
    });

    window._lastAnalyses = [];
    window._lastTrend = null;

    function renderAnalytics(analyses, trend = window._lastTrend) {
        window._lastAnalyses = analyses;
        window._lastTrend = trend || null;
        if (!analyses || analyses.length === 0) {
            modalBody.innerHTML = `
                <div style="text-align:center;padding:40px 20px;color:var(--color-text-tertiary);">
                    <div style="font-size:32px;margin-bottom:12px;">📭</div>
                    <div style="font-size:14px;">Henüz analiz yapılmamış.<br>İlk analizini yaptıktan sonra burada görünecek.</div>
                </div>`;
            return;
        }

        const labels = analyses.map((a, i) => a.tarih || `Analiz ${i+1}`);
        const matData = analyses.map(a => a.mat);
        const fizData = analyses.map(a => a.fiz);
        const kimData = analyses.map(a => a.kim);
        const genelData = analyses.map(a => a.genel);

        const last = analyses[analyses.length - 1];
        const first = analyses[0];
        const trendDiff = analyses.length > 1 ? last.genel - first.genel : null;
        const trendHtml = trendDiff !== null
            ? `<span style="color:${trendDiff >= 0 ? '#1D9E75' : '#d94f4f'};font-weight:600;">${trendDiff >= 0 ? '+' : ''}${trendDiff} puan</span>`
            : '';

        let trendCardHtml = '';
        if (trend && trend.enough_data && trend.series && trend.series.genel) {
            const g = trend.series.genel;
            const subjPills = ['mat', 'fiz', 'kim'].map(k => {
                const s = trend.series[k];
                const col = s.slope >= 1.2 ? '#1D9E75' : (s.slope <= -1.2 ? '#d94f4f' : 'var(--color-text-secondary)');
                const arrow = s.slope >= 1.2 ? '↑' : (s.slope <= -1.2 ? '↓' : '→');
                return `<span style="font-size:11px;padding:3px 8px;border-radius:6px;background:var(--color-background-primary);border:1px solid var(--color-border-tertiary);color:${col};font-weight:600;">
                    ${s.label}: ${s.slope >= 0 ? '+' : ''}${s.slope}/analiz ${arrow}
                </span>`;
            }).join('');
            const alertRows = (trend.alerts || []).map(a =>
                `<div style="font-size:11.5px;margin-top:5px;color:var(--color-text-primary);">${a.icon} ${a.text}</div>`
            ).join('');
            trendCardHtml = `
                <div style="background:var(--color-background-secondary);border:1px solid var(--color-border-tertiary);border-radius:12px;padding:12px 14px;margin-bottom:14px;">
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                        <span style="font-size:12.5px;font-weight:700;color:var(--color-text-primary);">📈 Kişisel Trend Modeli — ${trend.headline}</span>
                        <span style="font-size:11px;font-weight:600;color:#7C3AED;background:var(--acc-purple-bg);padding:2px 8px;border-radius:999px;">Sonraki tahmin: ~${g.forecast_next}</span>
                    </div>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px;">${subjPills}</div>
                    ${trend.milestone ? `<div style="font-size:11.5px;font-weight:600;color:#1D9E75;margin-top:4px;">🏁 ${trend.milestone.text}</div>` : ''}
                    ${trend.habit_insight ? `<div style="font-size:11.5px;color:var(--color-text-secondary);margin-top:4px;">🔎 ${trend.habit_insight}</div>` : ''}
                    ${alertRows}
                </div>`;
        } else if (trend && !trend.enough_data) {
            trendCardHtml = `
                <div style="background:var(--color-background-secondary);border:1px dashed var(--color-border-tertiary);border-radius:10px;padding:10px 12px;margin-bottom:14px;font-size:11.5px;color:var(--color-text-secondary);">
                    📈 ${trend.summary}
                </div>`;
        }

        modalBody.innerHTML = `
            <div style="display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap;">
                <div style="flex:1;min-width:100px;background:var(--color-background-secondary);border-radius:10px;padding:12px;text-align:center;">
                    <div style="font-size:11px;color:var(--color-text-tertiary);margin-bottom:4px;">Toplam Analiz</div>
                    <div style="font-size:22px;font-weight:700;color:var(--color-text-primary);">${analyses.length}</div>
                </div>
                <div style="flex:1;min-width:100px;background:var(--color-background-secondary);border-radius:10px;padding:12px;text-align:center;">
                    <div style="font-size:11px;color:var(--color-text-tertiary);margin-bottom:4px;">Son Genel Ort.</div>
                    <div style="font-size:22px;font-weight:700;color:#1D9E75;">${last.genel}</div>
                </div>
                ${trendDiff !== null ? `
                <div style="flex:1;min-width:100px;background:var(--color-background-secondary);border-radius:10px;padding:12px;text-align:center;">
                    <div style="font-size:11px;color:var(--color-text-tertiary);margin-bottom:4px;">İlerleme</div>
                    <div style="font-size:22px;font-weight:700;">${trendHtml}</div>
                </div>` : ''}
            </div>
            ${trendCardHtml}
            <div style="background:var(--color-background-primary);border:1px solid rgba(0,0,0,0.08);border-radius:12px;padding:16px;margin-bottom:14px;">
                <div style="font-size:13px;font-weight:600;color:var(--color-text-primary);margin-bottom:12px;">Ders Ortalamaları Trendi</div>
                <canvas id="analyticsChart" height="200"></canvas>
            </div>
            <div style="background:var(--color-background-primary);border:1px solid rgba(0,0,0,0.08);border-radius:12px;padding:16px;">
                <div style="font-size:13px;font-weight:600;color:var(--color-text-primary);margin-bottom:10px;">Geçmiş Analizler</div>
                ${analyses.slice().reverse().map(a => `
                    <div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid rgba(0,0,0,0.06);font-size:12px;">
                        <div style="color:var(--color-text-tertiary);min-width:110px;">${a.tarih}</div>
                        <div style="color:#1D9E75;min-width:40px;">Mat: ${a.mat}</div>
                        <div style="color:#378ADD;min-width:40px;">Fiz: ${a.fiz}</div>
                        <div style="color:#D85A30;min-width:40px;">Kim: ${a.kim}</div>
                        <div style="color:var(--color-text-primary);font-weight:600;">Ort: ${a.genel}</div>
                        <button onclick="showPastAdvice(${a.id})" style="margin-left:auto;background:${a.ai ? '#e1f5ee' : '#f5f5f3'};color:${a.ai ? '#0f6e56' : '#aaa'};border:1px solid ${a.ai ? '#9fe1cb' : '#e0e0e0'};border-radius:6px;padding:3px 10px;font-size:11px;font-weight:600;cursor:${a.ai ? 'pointer' : 'default'};">${a.ai ? 'Tavsiyeleri Gör' : 'Tavsiye yok'}</button>
                    </div>`).join('')}
            </div>
        `;

        if (_analyticsChart) { _analyticsChart.destroy(); _analyticsChart = null; }
        const ctx = document.getElementById('analyticsChart');
        if (ctx) {
            // Chart.js canvas'a çizdiği için CSS değişkenlerini okuyamaz; temayı JS ile algıla.
            const _dark = document.documentElement.classList.contains('dark');
            const _txt  = _dark ? '#b3b2ad' : '#5f5e5a';
            const _grid = _dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.08)';
            const _genel = _dark ? '#e7e7e4' : '#1a1a18';
            _analyticsChart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels,
                    datasets: [
                        { label: 'Genel', data: genelData, borderColor: _genel, backgroundColor: _dark ? 'rgba(231,231,228,0.06)' : 'rgba(26,26,24,0.05)', tension: 0.3, pointRadius: 4 },
                        { label: 'Matematik', data: matData, borderColor: '#1D9E75', backgroundColor: 'transparent', tension: 0.3, pointRadius: 3 },
                        { label: 'Fizik', data: fizData, borderColor: '#378ADD', backgroundColor: 'transparent', tension: 0.3, pointRadius: 3 },
                        { label: 'Kimya', data: kimData, borderColor: '#D85A30', backgroundColor: 'transparent', tension: 0.3, pointRadius: 3 },
                    ]
                },
                options: {
                    responsive: true,
                    plugins: { legend: { position: 'bottom', labels: { font: { size: 11 }, color: _txt } } },
                    scales: {
                        y: { min: 0, max: 100, ticks: { font: { size: 11 }, color: _txt }, grid: { color: _grid } },
                        x: { ticks: { font: { size: 10 }, maxRotation: 30, color: _txt }, grid: { color: _grid } }
                    }
                }
            });
        }
    }
    window.showPastAdvice = (analysisId) => {
        const a = _lastAnalyses.find(x => x.id === analysisId);
        if (!a || !a.ai) return;
        const ai = a.ai;

        const dersKonfig = [
            { key: 'matematik', baslik: ai.matematikDurum, trend: ai.matematikTrend, tavsiyeler: ai.matematikTavsiyeler, renk: 'var(--acc-green-fg)', bg: 'var(--acc-green-bg)', border: 'var(--acc-green-bd)' },
            { key: 'fizik',     baslik: ai.fizikDurum,     trend: ai.fizikTrend,     tavsiyeler: ai.fizikTavsiyeler,     renk: 'var(--acc-red-fg)',   bg: 'var(--acc-red-bg)',   border: 'var(--acc-red-bd)' },
            { key: 'kimya',     baslik: ai.kimyaDurum,     trend: ai.kimyaTrend,     tavsiyeler: ai.kimyaTavsiyeler,     renk: 'var(--acc-amber-fg)', bg: 'var(--acc-amber-bg)', border: 'var(--acc-amber-bd)' },
        ];

        modalTitle.innerText = `Tavsiyeler — ${a.tarih}`;
        modalTitle.style.color = 'var(--color-text-primary)';
        modalDot.style.backgroundColor = '#1D9E75';

        modalBody.innerHTML = `
            <button onclick="renderAnalytics(window._lastAnalyses)" style="background:none;border:none;color:#1D9E75;font-size:12px;font-weight:600;cursor:pointer;padding:0 0 12px;display:flex;align-items:center;gap:4px;">← Analizlere Dön</button>
            <div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap;">
                <div style="background:var(--color-background-secondary);border-radius:8px;padding:10px 14px;font-size:12px;"><span style="color:var(--color-text-tertiary);">Mat:</span> <b style="color:#1D9E75;">${a.mat}</b></div>
                <div style="background:var(--color-background-secondary);border-radius:8px;padding:10px 14px;font-size:12px;"><span style="color:var(--color-text-tertiary);">Fiz:</span> <b style="color:#378ADD;">${a.fiz}</b></div>
                <div style="background:var(--color-background-secondary);border-radius:8px;padding:10px 14px;font-size:12px;"><span style="color:var(--color-text-tertiary);">Kim:</span> <b style="color:#D85A30;">${a.kim}</b></div>
                <div style="background:var(--color-background-secondary);border-radius:8px;padding:10px 14px;font-size:12px;"><span style="color:var(--color-text-tertiary);">Genel:</span> <b>${a.genel}</b></div>
            </div>
            ${dersKonfig.map(d => `
            <div style="border:1px solid ${d.border};border-radius:10px;margin-bottom:12px;overflow:hidden;">
                <div style="background:${d.bg};padding:10px 14px;font-size:13px;font-weight:600;color:${d.renk};display:flex;justify-content:space-between;">
                    <span>${esc(d.baslik || '')}</span>
                    <span style="font-weight:400;font-size:12px;">${esc(d.trend || '')}</span>
                </div>
                <div style="padding:10px 14px;">
                    ${(d.tavsiyeler || []).map(t => `
                    <div style="display:flex;gap:8px;margin-bottom:8px;font-size:12px;line-height:1.5;color:var(--color-text-primary);">
                        <div style="width:6px;height:6px;border-radius:50%;background:${d.renk};flex-shrink:0;margin-top:5px;"></div>
                        <div>${esc(t)}</div>
                    </div>`).join('')}
                </div>
            </div>`).join('')}
        `;
    };
    // ── RAPORLAR SON ──────────────────────────────────────

    // ── PROFİL PANELİ ─────────────────────────────────────
    const profilePanel = document.getElementById('profilePanel');
    const profileBackdrop = document.getElementById('profileBackdrop');

    async function openProfile() {
        profileBackdrop.style.display = 'block';
        profilePanel.style.right = '0';
        try {
            const res = await fetch(`${API_BASE}/auth/me`, { headers: authHeaders() });
            const data = await res.json();
            const fullName = [data.ad, data.soyad].filter(Boolean).join(" ");
            const initials = fullName
                ? (data.ad[0] + (data.soyad ? data.soyad[0] : "")).toUpperCase()
                : (data.email || "?").slice(0, 2).toUpperCase();
            document.getElementById('profilePanelAvatar').innerText = initials;
            document.getElementById('profilePanelEmail').innerText = data.email || "";
            document.getElementById('profileAd').value = data.ad || "";
            document.getElementById('profileSoyad').value = data.soyad || "";
        } catch {}
        loadGoals();
    }

    function closeProfile() {
        profilePanel.style.right = '-420px';
        profileBackdrop.style.display = 'none';
    }

    document.getElementById('profileTrigger').addEventListener('click', e => {
        if (e.target.id === 'logoutBtn') return;
        openProfile();
    });
    document.getElementById('profileClose').addEventListener('click', closeProfile);
    document.getElementById('profileBackdrop').addEventListener('click', closeProfile);

    // ── TEMA (Karanlık Mod) ───────────────────────────────
    // <html>.dark sınıfı tüm temayı sürer; tercih localStorage'da saklanır.
    const THEME_KEY = 'eduai_theme';
    const themeIsDark = () => localStorage.getItem(THEME_KEY) === 'dark';
    function applyTheme(dark) { document.documentElement.classList.toggle('dark', dark); }
    function updateThemeUI() {
        const dark = themeIsDark();
        const lbl = document.getElementById('themeToggleLabel');
        const st  = document.getElementById('themeToggleState');
        if (lbl) lbl.innerText = dark ? '☀️ Aydınlık Mod' : '🌙 Karanlık Mod';
        if (st)  st.innerText  = dark ? 'Açık' : 'Kapalı';
    }
    document.getElementById('themeToggleBtn')?.addEventListener('click', () => {
        const next = !themeIsDark();
        localStorage.setItem(THEME_KEY, next ? 'dark' : 'light');
        applyTheme(next);
        updateThemeUI();
        // Not: Raporlar grafiği bir sonraki açılışında temaya göre yeniden çizilir.
    });
    applyTheme(themeIsDark());
    updateThemeUI();

    document.getElementById('logoutBtnPanel').addEventListener('click', () => {
        clearToken();
        window.location.replace('/login');
    });

    document.getElementById('deleteAccountBtn').addEventListener('click', async () => {
        if (!confirm('Hesabın ve tüm verilerin (hedefler, analizler) kalıcı olarak silinecek. Emin misin?')) return;
        const btn = document.getElementById('deleteAccountBtn');
        btn.disabled = true; btn.innerText = 'Siliniyor...';
        try {
            const res = await fetch(`${API_BASE}/auth/account`, {
                method: 'DELETE',
                headers: authHeaders()
            });
            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                alert(data.detail || 'Hesap silinemedi.');
                btn.disabled = false; btn.innerText = 'Hesabımı Sil';
                return;
            }
            clearToken();
            alert('Hesabın silindi.');
            window.location.replace('/login');
        } catch {
            alert('Sunucuya bağlanılamadı.');
            btn.disabled = false; btn.innerText = 'Hesabımı Sil';
        }
    });

    // Ad soyad kaydet
    document.getElementById('profileSaveBtn').addEventListener('click', async () => {
        const ad = document.getElementById('profileAd').value.trim();
        const soyad = document.getElementById('profileSoyad').value.trim();
        const msgEl = document.getElementById('profileSaveMsg');
        const btn = document.getElementById('profileSaveBtn');
        btn.disabled = true; btn.innerText = 'Kaydediliyor...';
        try {
            const res = await fetch(`${API_BASE}/auth/profile`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json', ...authHeaders() },
                body: JSON.stringify({ ad, soyad })
            });
            const data = await res.json();
            if (!res.ok) { msgEl.style.color = '#d94f4f'; msgEl.innerText = data.detail || 'Hata.'; return; }
            msgEl.style.color = '#1D9E75';
            msgEl.innerText = 'Kaydedildi!';
            updateSidebarUser({ ad, soyad, email: document.getElementById('profilePanelEmail').innerText });
            document.getElementById('profilePanelAvatar').innerText = ad && soyad
                ? (ad[0] + soyad[0]).toUpperCase()
                : (ad || soyad || '?')[0].toUpperCase();
            setTimeout(() => { msgEl.innerText = ''; }, 3000);
        } catch { msgEl.style.color = '#d94f4f'; msgEl.innerText = 'Bağlanılamadı.'; }
        finally { btn.disabled = false; btn.innerText = 'Kaydet'; }
    });

    // Şifre değiştir
    document.getElementById('pwdSendCodeBtn').addEventListener('click', async () => {
        const current = document.getElementById('pwdCurrent').value;
        const next = document.getElementById('pwdNew').value;
        const errEl = document.getElementById('pwdError');
        errEl.style.color = '#d94f4f';
        errEl.innerText = '';
        if (!current || !next) { errEl.innerText = 'Önce mevcut ve yeni şifreyi doldurun.'; return; }
        const btn = document.getElementById('pwdSendCodeBtn');
        btn.disabled = true; btn.innerText = 'Gönderiliyor...';
        try {
            const res = await fetch(`${API_BASE}/auth/request-password-code`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...authHeaders() }
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) { errEl.innerText = data.detail || 'Kod gönderilemedi.'; return; }
            errEl.style.color = '#1D9E75';
            errEl.innerText = 'Kod e-postana gönderildi (5 dk geçerli).';
            document.getElementById('pwdCode').focus();
        } catch { errEl.innerText = 'Sunucuya bağlanılamadı.'; }
        finally { btn.disabled = false; btn.innerText = '📧 E-postama doğrulama kodu gönder'; }
    });

    document.getElementById('pwdSaveBtn').addEventListener('click', async () => {
        const current = document.getElementById('pwdCurrent').value;
        const next = document.getElementById('pwdNew').value;
        const code = document.getElementById('pwdCode').value.trim();
        const errEl = document.getElementById('pwdError');
        errEl.style.color = '#d94f4f';
        errEl.innerText = '';
        if (!current || !next) { errEl.innerText = 'Her iki alan zorunlu.'; return; }
        if (!code) { errEl.innerText = 'Önce e-postana gelen kodu girin.'; return; }
        const btn = document.getElementById('pwdSaveBtn');
        btn.disabled = true; btn.innerText = 'Kaydediliyor...';
        try {
            const res = await fetch(`${API_BASE}/auth/change-password`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...authHeaders() },
                body: JSON.stringify({ current_password: current, new_password: next, code })
            });
            const data = await res.json();
            if (!res.ok) { errEl.innerText = data.detail || 'Hata oluştu.'; return; }
            document.getElementById('pwdCurrent').value = '';
            document.getElementById('pwdNew').value = '';
            document.getElementById('pwdCode').value = '';
            errEl.style.color = '#1D9E75';
            errEl.innerText = 'Şifre güncellendi!';
            setTimeout(() => { errEl.innerText = ''; errEl.style.color = '#d94f4f'; }, 3000);
        } catch { errEl.innerText = 'Sunucuya bağlanılamadı.'; }
        finally { btn.disabled = false; btn.innerText = 'Şifreyi Güncelle'; }
    });
    // ── PROFİL PANELİ SON ─────────────────────────────────

    // ── HEDEFLERİM ────────────────────────────────────────

    async function loadGoals() {
        try {
            const res = await fetch(`${API_BASE}/api/goals`, { headers: authHeaders() });
            if (!res.ok) throw new Error("Hedefler alınamadı");
            const data = await res.json();
            renderGoals(data.goals);
        } catch (err) {
            modalBody.innerHTML = `<div style="color:#d94f4f;padding:20px;">${err.message}</div>`;
        }
    }

    function renderGoals(goals) {
        const tamamlanan = goals.filter(g => g.tamamlandi).length;
        modalBody.innerHTML = `
            <div style="display:flex;gap:8px;margin-bottom:16px;">
                <input id="goalBaslik" type="text" placeholder="Hedef başlığı..." style="flex:1;border:1px solid rgba(0,0,0,0.18);border-radius:8px;padding:9px 12px;font-size:13px;outline:none;"/>
                <button id="goalEkleBtn" style="background:#F59E0B;color:#fff;border:none;border-radius:8px;padding:9px 16px;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap;">+ Ekle</button>
            </div>
            <input id="goalAciklama" type="text" placeholder="Açıklama (isteğe bağlı)..." style="width:100%;border:1px solid rgba(0,0,0,0.18);border-radius:8px;padding:8px 12px;font-size:12px;outline:none;margin-bottom:16px;"/>
            ${goals.length > 0 ? `<div style="font-size:12px;color:var(--color-text-tertiary);margin-bottom:10px;">${tamamlanan}/${goals.length} tamamlandı</div>` : ''}
            <div id="goalsList">
                ${goals.length === 0 ? `
                    <div style="text-align:center;padding:30px;color:var(--color-text-tertiary);">
                        <div style="font-size:28px;margin-bottom:8px;">🎯</div>
                        <div>Henüz hedef eklenmedi.</div>
                    </div>` :
                goals.map(g => `
                    <div style="display:flex;align-items:flex-start;gap:10px;padding:10px 0;border-bottom:1px solid rgba(0,0,0,0.07);">
                        <input type="checkbox" ${g.tamamlandi ? 'checked' : ''} data-id="${g.id}"
                            style="margin-top:3px;width:16px;height:16px;cursor:pointer;accent-color:#F59E0B;"
                            onchange="toggleGoal(${g.id}, this.checked)"/>
                        <div style="flex:1;">
                            <div style="font-size:13px;font-weight:500;color:var(--color-text-primary);${g.tamamlandi ? 'text-decoration:line-through;color:var(--color-text-tertiary);' : ''}">${esc(g.baslik)}</div>
                            ${g.aciklama ? `<div style="font-size:12px;color:var(--color-text-tertiary);margin-top:2px;">${esc(g.aciklama)}</div>` : ''}
                            <div style="font-size:11px;color:#bbb;margin-top:2px;">${esc(g.tarih)}</div>
                        </div>
                        <button onclick="deleteGoal(${g.id})" style="background:none;border:none;color:#ccc;cursor:pointer;font-size:16px;padding:0 4px;" title="Sil">🗑</button>
                    </div>`).join('')}
            </div>
        `;

        document.getElementById('goalEkleBtn').addEventListener('click', addGoal);
        document.getElementById('goalBaslik').addEventListener('keydown', e => { if (e.key === 'Enter') addGoal(); });
    }

    async function addGoal() {
        const baslik = document.getElementById('goalBaslik').value.trim();
        const aciklama = document.getElementById('goalAciklama').value.trim();
        if (!baslik) { document.getElementById('goalBaslik').focus(); return; }
        try {
            const res = await fetch(`${API_BASE}/api/goals`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...authHeaders() },
                body: JSON.stringify({ baslik, aciklama })
            });
            if (!res.ok) throw new Error();
            document.getElementById('goalBaslik').value = '';
            document.getElementById('goalAciklama').value = '';
            await loadGoals();
        } catch { alert('Hedef eklenemedi.'); }
    }

    window.toggleGoal = async (id, checked) => {
        await fetch(`${API_BASE}/api/goals/${id}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json', ...authHeaders() },
            body: JSON.stringify({ tamamlandi: checked ? 1 : 0 })
        });
        await loadGoals();
    };

    window.deleteGoal = async (id) => {
        if (!confirm('Bu hedefi silmek istediğine emin misin?')) return;
        await fetch(`${API_BASE}/api/goals/${id}`, { method: 'DELETE', headers: authHeaders() });
        await loadGoals();
    };
    // ── HEDEFLERİM SON ────────────────────────────────────