const state = {
  currentView: "dashboard",
  stats: null,
  categories: [],
  jobs: [],
  recentConsultations: [],
  consultations: [],
  documents: [],
  messages: [],
  activeConsultation: null,
  consultationId: null,
  latestQueryResult: null,
};

const warningLabels = {
  definitive_answer_withheld: "تم حجب النتيجة النهائية لعدم كفاية السند",
  retrieval_weak: "الاسترجاع الحالي ضعيف أو محدود",
  official_source_unavailable: "لا يوجد مصدر رسمي مباشر ضمن المواد المفهرسة",
  procedural_corpus_may_be_incomplete: "التغطية الإجرائية الحالية قد لا تكون مكتملة",
  fact_sensitivity_high: "الجواب حساس لتفاصيل الوقائع",
  manual_legal_review_recommended: "يوصى بمراجعة قانونية بشرية عند الاعتماد العملي",
};

const categoryLabels = {
  constitution: "دستور",
  statute: "قانون",
  regulation: "تعليمات أو نظام",
  judgment: "قرار قضائي",
  commentary: "شرح قانوني",
  other: "أخرى",
};

const consultationStatusLabels = {
  active: "نشطة",
  open: "مفتوحة",
  draft: "مسودة",
  pending: "قيد المراجعة",
  resolved: "مكتملة",
  completed: "مكتملة",
  closed: "مغلقة",
  archived: "مؤرشفة",
  ready: "جاهزة",
};

const elements = {
  banner: document.getElementById("status-banner"),
  views: {
    dashboard: document.getElementById("view-dashboard"),
    consultations: document.getElementById("view-consultations"),
    documents: document.getElementById("view-documents"),
  },
  stats: {
    documents: document.getElementById("stat-documents"),
    consultations: document.getElementById("stat-consultations"),
    messages: document.getElementById("stat-messages"),
    chunks: document.getElementById("stat-chunks"),
    categories: document.getElementById("stat-categories"),
    jobs: document.getElementById("stat-jobs"),
  },
  dashboardConsultations: document.getElementById("dashboard-consultations"),
  dashboardCategories: document.getElementById("dashboard-categories"),
  dashboardJobs: document.getElementById("dashboard-jobs"),
  consultationList: document.getElementById("consultation-list"),
  consultationFilterInput: document.getElementById("consultation-filter-input"),
  consultationListCount: document.getElementById("consultation-list-count"),
  consultationTitle: document.getElementById("consultation-title"),
  consultationMeta: document.getElementById("consultation-meta"),
  consultationStatusBadge: document.getElementById("consultation-status-badge"),
  consultationTotalSessions: document.getElementById("consultation-total-sessions"),
  consultationCurrentMessages: document.getElementById("consultation-current-messages"),
  consultationCurrentStatus: document.getElementById("consultation-current-status"),
  consultationLastUpdate: document.getElementById("consultation-last-update"),
  conversation: document.getElementById("conversation"),
  answerSummary: document.getElementById("answer-summary"),
  evidenceList: document.getElementById("evidence-list"),
  retrievedChunks: document.getElementById("retrieved-chunks"),
  questionInput: document.getElementById("question-input"),
  chatForm: document.getElementById("chat-form"),
  sendQuestionButton: document.getElementById("send-question-button"),
  newConsultationButton: document.getElementById("new-consultation-button"),
  refreshDashboardButton: document.getElementById("refresh-dashboard"),
  refreshConsultationsButton: document.getElementById("refresh-consultations"),
  heroStartChat: document.getElementById("hero-start-chat"),
  heroOpenDocs: document.getElementById("hero-open-docs"),
  heroOpenConsultations: document.getElementById("hero-open-consultations"),
  documentForm: document.getElementById("document-form"),
  documentsList: document.getElementById("documents-list"),
  documentFilterInput: document.getElementById("document-filter-input"),
  documentCategoryFilter: document.getElementById("document-category-filter"),
  refreshDocumentsButton: document.getElementById("refresh-documents"),
};

let statusTimeout = null;

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatMultiline(value) {
  return escapeHtml(value).replaceAll("\n", "<br />");
}

function safeUrl(url) {
  const value = String(url || "").trim();
  if (/^https?:\/\//i.test(value)) {
    return value;
  }
  if (/^\/(?!\/)/.test(value)) {
    return value;
  }
  return "";
}

function formatDate(value) {
  if (!value) {
    return "غير محدد";
  }

  try {
    return new Intl.DateTimeFormat("ar-IQ", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(value));
  } catch (_error) {
    return value;
  }
}

function categoryLabel(category) {
  return categoryLabels[category] || category || "غير مصنف";
}

function consultationStatusLabel(status) {
  const value = String(status || "").trim().toLowerCase();
  return consultationStatusLabels[value] || status || "جاهزة";
}

function consultationStatusTone(status) {
  const value = String(status || "").trim().toLowerCase();
  if (["resolved", "completed"].includes(value)) {
    return "success";
  }
  if (["draft", "pending"].includes(value)) {
    return "running";
  }
  if (["archived", "closed"].includes(value)) {
    return "failed";
  }
  return "neutral";
}

function confidenceTone(label) {
  const value = String(label || "").trim();
  if (value === "مرتفع" || value.toLowerCase() === "high") {
    return "high";
  }
  if (value === "متوسط" || value.toLowerCase() === "medium") {
    return "medium";
  }
  if (value === "منخفض" || value.toLowerCase() === "low") {
    return "low";
  }
  return "insufficient";
}

function focusElement(element) {
  if (!element) {
    return;
  }

  window.requestAnimationFrame(() => {
    element.focus();
  });
}

function scrollConversationToLatest() {
  if (!elements.conversation || elements.conversation.classList.contains("empty-state")) {
    return;
  }

  window.requestAnimationFrame(() => {
    elements.conversation.scrollTop = elements.conversation.scrollHeight;
  });
}

function showStatus(message, type = "success") {
  if (statusTimeout) {
    window.clearTimeout(statusTimeout);
  }

  elements.banner.textContent = message;
  elements.banner.className = `status-banner ${type}`;
  statusTimeout = window.setTimeout(() => {
    elements.banner.className = "status-banner hidden";
    elements.banner.textContent = "";
  }, 4200);
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response
    .json()
    .catch(() => ({ detail: "تعذر قراءة الاستجابة من الخادم." }));

  if (!response.ok) {
    const detail = payload.detail || payload.message || payload.error || "حدث خطأ غير متوقع.";
    throw new Error(detail);
  }

  return payload;
}

function setView(view) {
  state.currentView = view;

  Object.entries(elements.views).forEach(([name, element]) => {
    element.classList.toggle("is-active", name === view);
  });

  document.querySelectorAll(".nav-pill").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.view === view);
  });

  if (window.location.hash !== `#${view}`) {
    window.history.replaceState(null, "", `#${view}`);
  }
}

function jumpToView(view) {
  setView(view);

  if (view === "consultations") {
    focusElement(elements.questionInput);
  }

  if (view === "documents") {
    focusElement(elements.documentFilterInput);
  }
}

function initialViewFromLocation() {
  const candidate = window.location.hash.replace("#", "").trim();
  return elements.views[candidate] ? candidate : "dashboard";
}

function renderOverview() {
  const stats = state.stats || {
    total_documents: 0,
    total_consultations: 0,
    total_messages: 0,
    indexed_chunks: 0,
    categories_count: 0,
    total_ingestion_jobs: 0,
  };

  elements.stats.documents.textContent = stats.total_documents ?? 0;
  elements.stats.consultations.textContent = stats.total_consultations ?? 0;
  elements.stats.messages.textContent = stats.total_messages ?? 0;
  elements.stats.chunks.textContent = stats.indexed_chunks ?? 0;
  elements.stats.categories.textContent = stats.categories_count ?? 0;
  elements.stats.jobs.textContent = stats.total_ingestion_jobs ?? 0;
}

function renderDashboardConsultations() {
  const source = state.recentConsultations.length
    ? state.recentConsultations
    : state.consultations.slice(0, 5);

  if (!source.length) {
    elements.dashboardConsultations.className = "stack-list empty-state";
    elements.dashboardConsultations.textContent = "لا توجد جلسات حديثة بعد.";
    return;
  }

  elements.dashboardConsultations.className = "stack-list";
  elements.dashboardConsultations.innerHTML = source
    .map(
      (consultation) => `
        <button type="button" class="list-item" data-open-consultation="${escapeHtml(consultation.consultation_id)}">
          <div>
            <strong>${escapeHtml(consultation.title)}</strong>
            <div class="meta-row">
              <span>${formatDate(consultation.updated_at)}</span>
              <span>${consultation.message_count} رسالة</span>
            </div>
          </div>
          <span class="meta-badge">${escapeHtml(consultationStatusLabel(consultation.status))}</span>
        </button>
      `,
    )
    .join("");
}

function renderCategoryBars() {
  if (!state.categories.length) {
    elements.dashboardCategories.className = "category-bars empty-state";
    elements.dashboardCategories.textContent = "لا توجد تصنيفات متاحة بعد.";
    return;
  }

  const maxCount = Math.max(...state.categories.map((item) => item.count), 1);
  elements.dashboardCategories.className = "category-bars";
  elements.dashboardCategories.innerHTML = state.categories
    .map(
      (item) => `
        <div class="category-row">
          <strong>${escapeHtml(categoryLabel(item.category))}</strong>
          <div class="category-bar"><span style="width:${(item.count / maxCount) * 100}%"></span></div>
          <span class="meta-badge">${item.count}</span>
        </div>
      `,
    )
    .join("");
}

function renderJobs() {
  if (!state.jobs.length) {
    elements.dashboardJobs.className = "job-list empty-state";
    elements.dashboardJobs.textContent = "لم يتم تنفيذ أي عملية إدخال بعد.";
    return;
  }

  elements.dashboardJobs.className = "job-list";
  elements.dashboardJobs.innerHTML = state.jobs
    .map(
      (job) => `
        <article class="job-item">
          <div>
            <strong>عملية ${escapeHtml(job.job_id.slice(0, 8))}</strong>
            <div class="job-meta">
              <span>المدخلات: ${job.submitted_documents}</span>
              <span>المعالجة: ${job.processed_documents}</span>
              <span>المقاطع: ${job.created_chunks}</span>
              <span>التكرارات: ${job.skipped_duplicates}</span>
            </div>
            <div class="job-meta">
              <span>${formatDate(job.created_at)}</span>
              <span>${job.completed_at ? `اكتملت: ${formatDate(job.completed_at)}` : "ما زالت قيد التنفيذ"}</span>
            </div>
          </div>
          <span class="status-pill ${escapeHtml(job.status)}">${escapeHtml(job.status)}</span>
        </article>
      `,
    )
    .join("");
}

function renderConsultationWorkspaceSummary() {
  const active = state.activeConsultation;

  elements.consultationTotalSessions.textContent = state.consultations.length;

  if (!active) {
    elements.consultationCurrentMessages.textContent = 0;
    elements.consultationCurrentStatus.textContent = "بانتظار الاختيار";
    elements.consultationLastUpdate.textContent = "غير محدد";
    elements.consultationStatusBadge.textContent = "بانتظار التحديد";
    elements.consultationStatusBadge.className = "status-pill neutral";
    return;
  }

  elements.consultationCurrentMessages.textContent = active.message_count ?? state.messages.length ?? 0;
  elements.consultationCurrentStatus.textContent = consultationStatusLabel(active.status);
  elements.consultationLastUpdate.textContent = formatDate(active.updated_at);
  elements.consultationStatusBadge.textContent = consultationStatusLabel(active.status);
  elements.consultationStatusBadge.className = `status-pill ${consultationStatusTone(active.status)}`;
}

function renderConsultationList() {
  const query = elements.consultationFilterInput.value.trim().toLowerCase();
  const filtered = state.consultations.filter((consultation) => {
    if (!query) {
      return true;
    }

    const haystack =
      `${consultation.title} ${consultation.status || ""} ${consultationStatusLabel(consultation.status)}`.toLowerCase();
    return haystack.includes(query);
  });

  if (!state.consultations.length) {
    elements.consultationListCount.textContent = "0 جلسة";
    elements.consultationList.className = "consultation-list empty-state";
    elements.consultationList.textContent = "لا توجد جلسات محفوظة. أنشئ جلسة جديدة للبدء.";
    return;
  }

  elements.consultationListCount.textContent = query
    ? `${filtered.length} من ${state.consultations.length}`
    : `${state.consultations.length} جلسة`;

  if (!filtered.length) {
    elements.consultationList.className = "consultation-list empty-state";
    elements.consultationList.textContent = "لا توجد جلسات مطابقة لعبارة البحث الحالية.";
    return;
  }

  elements.consultationList.className = "consultation-list";
  elements.consultationList.innerHTML = filtered
    .map(
      (consultation) => `
        <button
          type="button"
          class="consultation-item ${consultation.consultation_id === state.consultationId ? "is-active" : ""}"
          data-consultation-id="${escapeHtml(consultation.consultation_id)}"
        >
          <div>
            <strong>${escapeHtml(consultation.title)}</strong>
            <div class="meta-row">
              <span>${consultation.message_count} رسالة</span>
              <span>${formatDate(consultation.updated_at)}</span>
            </div>
          </div>
          <span class="meta-badge">${escapeHtml(consultationStatusLabel(consultation.status))}</span>
        </button>
      `,
    )
    .join("");
}

function renderConversation() {
  if (!state.messages.length) {
    elements.conversation.className = "conversation empty-state";
    elements.conversation.textContent = "لا توجد رسائل في هذه الجلسة بعد. ابدأ بطرح سؤال قانوني.";
    return;
  }

  elements.conversation.className = "conversation";
  elements.conversation.innerHTML = state.messages
    .map(
      (message) => {
        return `
        <article class="message ${escapeHtml(message.role)}">
          <strong>${message.role === "user" ? "سؤال المستخدم" : "رد المنصة"}</strong>
          <div class="message-body">${formatMultiline(message.content)}</div>
          <div class="message-meta" style="margin-top:12px;">
            <span>${formatDate(message.created_at)}</span>
            ${
              message.confidence_label
                ? `<span class="confidence-pill ${confidenceTone(message.confidence_label)}">${escapeHtml(message.confidence_label)}</span>`
                : ""
            }
            ${
              message.citations && message.citations.length
                ? `<span class="meta-badge">${message.citations.length} مصدر</span>`
                : ""
            }
          </div>
        </article>
      `;
      },
    )
    .join("");

  scrollConversationToLatest();
}

function renderSummaryCard(html, tone = "") {
  elements.answerSummary.className = `summary-card ${tone}`.trim();
  elements.answerSummary.innerHTML = html;
}

function renderQueryResult(result) {
  const answer = result.answer;
  const warnings = (answer.warnings || [])
    .map((warning) => `<span class="warning-pill">${escapeHtml(warningLabels[warning] || warning)}</span>`)
    .join("");

  renderSummaryCard(
    `
      <h4>الخلاصة المباشرة</h4>
      <p>${formatMultiline(answer.direct_answer || answer.answer_text)}</p>
      <div class="meta-row" style="margin-top:12px;">
        <span class="confidence-pill ${confidenceTone(answer.confidence_label)}">${escapeHtml(answer.confidence_label)} (${escapeHtml(answer.confidence_score)})</span>
        <span class="meta-badge">${escapeHtml(answer.authority_level || "غير محدد")}</span>
      </div>
      ${warnings ? `<div class="warning-group">${warnings}</div>` : ""}
      <div class="meta-row" style="margin-top:12px;">
        <span>${escapeHtml(answer.answer_mode)}</span>
      </div>
      <p style="margin-top:14px;">${formatMultiline(answer.assistant_explanation)}</p>
      <p style="margin-top:14px;"><strong>إخلاء مسؤولية:</strong> ${escapeHtml(answer.disclaimer)}</p>
    `,
    answer.insufficient_evidence ? "warning" : "success",
  );

  if (result.evidences && result.evidences.length) {
    elements.evidenceList.className = "evidence-list";
    elements.evidenceList.innerHTML = result.evidences
      .map(
        (evidence) => `
          <article class="evidence-card">
            <strong>${escapeHtml(evidence.citation_label)}</strong>
            <p>${formatMultiline(evidence.quote)}</p>
            <div class="meta-row" style="margin-top:12px;">
              <span class="score-badge">درجة الملاءمة: ${escapeHtml(evidence.score)}</span>
              ${
                safeUrl(evidence.source_url)
                  ? `<a class="source-link" href="${escapeHtml(evidence.source_url)}" target="_blank" rel="noreferrer">عرض المصدر</a>`
                  : ""
              }
            </div>
          </article>
        `,
      )
      .join("");
  } else {
    elements.evidenceList.className = "evidence-list empty-state";
    elements.evidenceList.textContent = "لم يتم العثور على أدلة كافية لهذه الإجابة.";
  }

  if (result.retrieved_chunks && result.retrieved_chunks.length) {
    elements.retrievedChunks.className = "chunk-list";
    elements.retrievedChunks.innerHTML = result.retrieved_chunks
      .map(
        (chunk) => `
          <article class="chunk-card">
            <strong>${escapeHtml(chunk.citation_label)}</strong>
            <p>${formatMultiline(chunk.text)}</p>
            <div class="meta-row" style="margin-top:12px;">
              <span class="meta-badge">${escapeHtml(chunk.strategy)}</span>
              <span class="score-badge">${escapeHtml(chunk.score)}</span>
            </div>
          </article>
        `,
      )
      .join("");
  } else {
    elements.retrievedChunks.className = "chunk-list empty-state";
    elements.retrievedChunks.textContent = "لا توجد مقاطع مسترجعة معروضة لهذه الإجابة.";
  }
}

function renderStoredEvidenceFromMessages() {
  const lastAssistant = [...state.messages].reverse().find((message) => message.role === "assistant");

  if (!lastAssistant) {
    renderSummaryCard("لم يتم تنفيذ استعلام قانوني في هذه الجلسة بعد.");
    elements.evidenceList.className = "evidence-list empty-state";
    elements.evidenceList.textContent = "ستظهر الاقتباسات هنا.";
    elements.retrievedChunks.className = "chunk-list empty-state";
    elements.retrievedChunks.textContent = "ستظهر المقاطع القانونية هنا.";
    return;
  }

  renderSummaryCard(
    `
      <h4>آخر إجابة محفوظة</h4>
      <p>${formatMultiline(lastAssistant.content)}</p>
      ${
        lastAssistant.confidence_label
          ? `<div class="meta-row" style="margin-top:12px;"><span class="confidence-pill ${confidenceTone(lastAssistant.confidence_label)}">${escapeHtml(lastAssistant.confidence_label)}</span></div>`
          : ""
      }
    `,
    lastAssistant.confidence_label ? "success" : "",
  );

  if (lastAssistant.citations && lastAssistant.citations.length) {
    elements.evidenceList.className = "evidence-list";
    elements.evidenceList.innerHTML = lastAssistant.citations
      .map(
        (citation) => `
          <article class="evidence-card">
            <strong>${escapeHtml(citation.citation_label || citation.lawName || "مرجع قانوني")}</strong>
            <p>${formatMultiline(citation.quote || citation.excerpt || "")}</p>
            <div class="meta-row" style="margin-top:12px;">
              ${
                citation.score
                  ? `<span class="score-badge">درجة الملاءمة: ${escapeHtml(citation.score)}</span>`
                  : ""
              }
            </div>
          </article>
        `,
      )
      .join("");
  } else {
    elements.evidenceList.className = "evidence-list empty-state";
    elements.evidenceList.textContent = "آخر إجابة محفوظة لا تحتوي اقتباسات مفصلة.";
  }

  elements.retrievedChunks.className = "chunk-list empty-state";
  elements.retrievedChunks.textContent = "المقاطع المسترجعة التفصيلية تظهر عند تنفيذ استعلام جديد من هذه الواجهة.";
}

function renderDocuments() {
  const textFilter = elements.documentFilterInput.value.trim().toLowerCase();
  const categoryFilter = elements.documentCategoryFilter.value;

  const filtered = state.documents.filter((document) => {
    const matchesText =
      !textFilter || `${document.title} ${document.summary || ""}`.toLowerCase().includes(textFilter);
    const matchesCategory = !categoryFilter || document.category === categoryFilter;
    return matchesText && matchesCategory;
  });

  if (!filtered.length) {
    elements.documentsList.className = "documents-grid empty-state";
    elements.documentsList.textContent = "لا توجد وثائق تطابق عوامل التصفية الحالية.";
    return;
  }

  elements.documentsList.className = "documents-grid";
  elements.documentsList.innerHTML = filtered
    .map((document) => {
      const assetUrl = safeUrl(document.asset_url);
      const sourceUrl = safeUrl(document.source_url);
      return `
        <article class="document-card">
          <span class="meta-badge">${escapeHtml(categoryLabel(document.category))}</span>
          <h4>${escapeHtml(document.title)}</h4>
          <p>${formatMultiline(document.summary || "لا يوجد ملخص.")}</p>
          <div class="document-meta" style="margin-top:12px;">
            <span>${escapeHtml(document.issuing_authority || "غير محدد")}</span>
            <span>${document.article_count || 0} مادة أو مقطع</span>
            <span>${formatDate(document.updated_at)}</span>
          </div>
          <div class="document-actions">
            ${
              assetUrl
                ? `<a class="ghost-button source-link" href="${escapeHtml(assetUrl)}" target="_blank" rel="noreferrer">فتح القانون</a>`
                : ""
            }
            ${
              sourceUrl && sourceUrl !== assetUrl
                ? `<a class="ghost-button source-link" href="${escapeHtml(sourceUrl)}" target="_blank" rel="noreferrer">المصدر النصي</a>`
                : ""
            }
            <button type="button" class="danger-button" data-delete-document="${escapeHtml(document.document_id)}">حذف</button>
          </div>
        </article>
      `;
    })
    .join("");
}

function syncCategoryFilters() {
  const categories = [...new Set(state.documents.map((document) => document.category).filter(Boolean))];
  const selectConfigs = [{ element: elements.documentCategoryFilter, includeAll: true }];

  selectConfigs.forEach(({ element, includeAll }) => {
    const currentValue = element.value;
    const options = [
      includeAll ? `<option value="">كل التصنيفات</option>` : "",
      ...categories.map(
        (category) =>
          `<option value="${escapeHtml(category)}">${escapeHtml(categoryLabel(category))}</option>`,
      ),
    ].join("");

    element.innerHTML = options;
    if (categories.includes(currentValue) || currentValue === "") {
      element.value = currentValue;
    }
  });
}

function resetConsultationWorkspace() {
  state.activeConsultation = null;
  state.latestQueryResult = null;
  state.messages = [];
  elements.consultationTitle.textContent = "اختر جلسة أو أنشئ جلسة جديدة";
  elements.consultationMeta.textContent = "ستظهر هنا الرسائل القانونية وسجل الإجابات المدعومة بالأدلة القانونية.";
  renderConsultationWorkspaceSummary();
  renderConversation();
  renderStoredEvidenceFromMessages();
}

async function refreshDashboard() {
  const [overview, categoriesPayload, recentConsultations, jobsPayload] = await Promise.all([
    fetchJson("/api/v1/dashboard/overview"),
    fetchJson("/api/v1/dashboard/categories"),
    fetchJson("/api/v1/dashboard/recent-consultations"),
    fetchJson("/api/v1/ingestion/jobs?limit=6"),
  ]);

  state.stats = overview;
  state.categories = categoriesPayload.categories || [];
  state.jobs = jobsPayload.jobs || [];
  state.recentConsultations = recentConsultations.consultations || [];

  renderOverview();
  renderDashboardConsultations();
  renderCategoryBars();
  renderJobs();
}

async function loadConsultations(keepSelection = true) {
  const payload = await fetchJson("/api/v1/consultations?limit=50");
  state.consultations = payload.consultations || [];
  renderConsultationList();
  renderDashboardConsultations();

  if (!state.consultations.length) {
    state.consultationId = null;
    resetConsultationWorkspace();
    return;
  }

  const currentExists = state.consultations.some(
    (consultation) => consultation.consultation_id === state.consultationId,
  );

  if (!keepSelection || !currentExists) {
    state.consultationId = state.consultations[0].consultation_id;
  }

  renderConsultationWorkspaceSummary();
}

async function loadMessages(consultationId, renderStoredEvidence = true) {
  const payload = await fetchJson(`/api/v1/consultations/${encodeURIComponent(consultationId)}/messages`);
  state.activeConsultation = payload.consultation;
  state.consultationId = consultationId;
  state.messages = payload.messages || [];
  state.latestQueryResult = null;

  elements.consultationTitle.textContent = payload.consultation.title;
  elements.consultationMeta.textContent = `آخر تحديث: ${formatDate(payload.consultation.updated_at)} | ${payload.consultation.message_count} رسالة`;

  renderConsultationList();
  renderConsultationWorkspaceSummary();
  renderConversation();

  if (renderStoredEvidence) {
    renderStoredEvidenceFromMessages();
  }
}

async function createConsultationRecord(title) {
  return fetchJson("/api/v1/consultations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
}

async function createConsultation(title = "استشارة قانونية جديدة", options = {}) {
  const {
    view = "consultations",
    focusTarget = elements.questionInput,
    toastMessage = "تم إنشاء جلسة استشارة جديدة.",
    showToast = true,
  } = options;
  const payload = await createConsultationRecord(title);

  state.consultationId = payload.consultation_id;
  await loadConsultations(false);
  await loadMessages(payload.consultation_id);
  setView(view);
  focusElement(focusTarget);
  if (showToast) {
    showStatus(toastMessage);
  }
  return payload.consultation_id;
}

async function sendQuestion(question) {
  if (!question.trim()) {
    return;
  }

  if (!state.consultationId) {
    await createConsultation();
  }

  elements.sendQuestionButton.disabled = true;
  renderSummaryCard("جارٍ تحليل السؤال واسترجاع السند القانوني المناسب...");
  elements.evidenceList.className = "evidence-list empty-state";
  elements.evidenceList.textContent = "جارٍ تجهيز الأدلة.";
  elements.retrievedChunks.className = "chunk-list empty-state";
  elements.retrievedChunks.textContent = "جارٍ تجهيز المقاطع المسترجعة.";

  try {
    const result = await fetchJson(
      `/api/v1/consultations/${encodeURIComponent(state.consultationId)}/messages`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      },
    );

    state.latestQueryResult = result;
    await loadConsultations(true);
    await loadMessages(result.consultation_id, false);
    renderQueryResult(result);
    elements.questionInput.value = "";
    focusElement(elements.questionInput);
    showStatus("تمت الإجابة على السؤال مع تحديث الجلسة والأدلة.");
  } finally {
    elements.sendQuestionButton.disabled = false;
  }
}

async function loadDocuments() {
  const payload = await fetchJson("/api/v1/documents?limit=200");
  state.documents = payload.documents || [];
  syncCategoryFilters();
  renderDocuments();
}

async function createDocument() {
  const payload = {
    source_id: document.getElementById("doc-source-id").value.trim(),
    title: document.getElementById("doc-title").value.trim(),
    category: document.getElementById("doc-category").value,
    issuing_authority: document.getElementById("doc-authority").value.trim() || "غير محدد",
    publication_date: document.getElementById("doc-publication-date").value || null,
    source_url: document.getElementById("doc-source-url").value.trim() || null,
    summary: document.getElementById("doc-summary").value.trim() || null,
    text: document.getElementById("doc-text").value.trim(),
  };

  await fetchJson("/api/v1/documents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  elements.documentForm.reset();
  await Promise.all([loadDocuments(), refreshDashboard()]);
  showStatus("تمت إضافة الوثيقة القانونية إلى المكتبة بنجاح.");
}

async function deleteDocument(documentId) {
  const confirmed = window.confirm("هل تريد حذف هذه الوثيقة وإزالتها من الفهرس؟");
  if (!confirmed) {
    return;
  }

  await fetchJson(`/api/v1/documents/${encodeURIComponent(documentId)}`, { method: "DELETE" });
  await Promise.all([loadDocuments(), refreshDashboard()]);
  showStatus("تم حذف الوثيقة وتحديث المكتبة.");
}

function jumpToDocument(documentId) {
  setView("documents");
  const targetDocument = state.documents.find((document) => document.document_id === documentId);
  if (targetDocument) {
    elements.documentFilterInput.value = targetDocument.title;
    renderDocuments();
  }
}

function bindEvents() {
  document.querySelectorAll(".nav-pill").forEach((button) => {
    button.addEventListener("click", () => {
      jumpToView(button.dataset.view);
    });
  });

  elements.newConsultationButton.addEventListener("click", () => {
    createConsultation().catch((error) => showStatus(error.message, "error"));
  });

  elements.refreshDashboardButton.addEventListener("click", () => {
    refreshDashboard().catch((error) => showStatus(error.message, "error"));
  });

  elements.refreshConsultationsButton.addEventListener("click", () => {
    loadConsultations(true)
      .then(() => {
        if (state.consultationId) {
          return loadMessages(state.consultationId);
        }
        return null;
      })
      .catch((error) => showStatus(error.message, "error"));
  });

  elements.refreshDocumentsButton.addEventListener("click", () => {
    loadDocuments().catch((error) => showStatus(error.message, "error"));
  });

  elements.heroStartChat.addEventListener("click", async () => {
    setView("consultations");
    if (!state.consultationId) {
      await createConsultation();
      return;
    }
    focusElement(elements.questionInput);
  });

  elements.heroOpenDocs.addEventListener("click", () => {
    jumpToView("documents");
  });

  elements.heroOpenConsultations.addEventListener("click", () => {
    jumpToView("consultations");
  });

  document.querySelectorAll("[data-quick-question]").forEach((button) => {
    button.addEventListener("click", async () => {
      setView("consultations");
      await sendQuestion(button.dataset.quickQuestion || "");
    });
  });

  document.querySelectorAll("[data-jump-view]").forEach((button) => {
    button.addEventListener("click", () => {
      jumpToView(button.dataset.jumpView);
    });
  });

  elements.chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = elements.questionInput.value.trim();
    try {
      await sendQuestion(question);
    } catch (error) {
      showStatus(error.message, "error");
    }
  });

  elements.documentForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await createDocument();
    } catch (error) {
      showStatus(error.message, "error");
    }
  });

  elements.consultationFilterInput.addEventListener("input", renderConsultationList);
  elements.documentFilterInput.addEventListener("input", renderDocuments);
  elements.documentCategoryFilter.addEventListener("change", renderDocuments);

  document.addEventListener("click", async (event) => {
    const consultationButton = event.target.closest("[data-consultation-id]");
    if (consultationButton) {
      try {
        await loadMessages(consultationButton.dataset.consultationId);
        setView("consultations");
      } catch (error) {
        showStatus(error.message, "error");
      }
      return;
    }

    const dashboardConsultation = event.target.closest("[data-open-consultation]");
    if (dashboardConsultation) {
      try {
        await loadMessages(dashboardConsultation.dataset.openConsultation);
        setView("consultations");
      } catch (error) {
        showStatus(error.message, "error");
      }
      return;
    }

    const deleteButton = event.target.closest("[data-delete-document]");
    if (deleteButton) {
      try {
        await deleteDocument(deleteButton.dataset.deleteDocument);
      } catch (error) {
        showStatus(error.message, "error");
      }
      return;
    }

    const jumpButton = event.target.closest("[data-jump-document]");
    if (jumpButton) {
      jumpToDocument(jumpButton.dataset.jumpDocument);
    }
  });
}

async function initialize() {
  bindEvents();
  setView(initialViewFromLocation());
  renderConsultationWorkspaceSummary();

  try {
    await Promise.all([loadDocuments(), loadConsultations(false), refreshDashboard()]);
    if (state.consultationId) {
      await loadMessages(state.consultationId);
    } else {
      resetConsultationWorkspace();
    }
  } catch (error) {
    showStatus(error.message, "error");
  }
}

window.addEventListener("DOMContentLoaded", initialize);
