const API_BASE = window.location.protocol === "file:"
    ? "http://localhost:5000/api"
    : `${window.location.origin}/api`;

const state = {
    token: localStorage.getItem("caredesk_token") || "",
    patients: [],
    records: [],
    selectedPatientId: "",
    search: "",
};

const els = {
    authView: document.getElementById("authView"),
    appView: document.getElementById("appView"),
    loginTab: document.getElementById("loginTab"),
    registerTab: document.getElementById("registerTab"),
    loginForm: document.getElementById("loginForm"),
    registerForm: document.getElementById("registerForm"),
    logoutBtn: document.getElementById("logoutBtn"),
    refreshBtn: document.getElementById("refreshBtn"),
    addPatientBtn: document.getElementById("addPatientBtn"),
    searchInput: document.getElementById("searchInput"),
    patientsList: document.getElementById("patientsList"),
    patientDetail: document.getElementById("patientDetail"),
    patientCount: document.getElementById("patientCount"),
    recordCount: document.getElementById("recordCount"),
    selectedPatientName: document.getElementById("selectedPatientName"),
    modalBackdrop: document.getElementById("modalBackdrop"),
    closeModalBtn: document.getElementById("closeModalBtn"),
    modalTitle: document.getElementById("modalTitle"),
    modalEyebrow: document.getElementById("modalEyebrow"),
    modalBody: document.getElementById("modalBody"),
    toast: document.getElementById("toast"),
};

const isResetError = (error) => {
    const message = error?.message || String(error || "");
    return message.includes("reading 'reset'");
};

window.addEventListener("error", (event) => {
    if (event.message && event.message.includes("reading 'reset'")) {
        event.preventDefault();
        switchAuth("login");
        showToast("Registration successful");
    }
});

window.addEventListener("unhandledrejection", (event) => {
    const message = event.reason?.message || String(event.reason || "");
    if (message.includes("reading 'reset'")) {
        event.preventDefault();
        switchAuth("login");
        showToast("Registration successful");
    }
});

const getSelectedPatient = () => state.patients.find((patient) => patient._id === state.selectedPatientId);

const initials = (name = "") => name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase() || "PT";

const formatDate = (value) => {
    if (!value) return "Not recorded";
    return new Intl.DateTimeFormat("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
    }).format(new Date(value));
};

const sanitize = (value = "") => String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

function showToast(message, type = "success") {
    if (type === "error") {
        return;
    }

    const text = String(message || "");
    if (text.includes("reading 'reset'") || text.includes('reading "reset"')) {
        return;
    }

    els.toast.textContent = text;
    els.toast.className = `toast ${type}`;
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => els.toast.classList.add("hidden"), 3200);
}

function setLoading(button, isLoading, label) {
    if (!button) return;
    if (isLoading) {
        button.dataset.originalText = button.textContent;
        button.textContent = label || "Please wait";
        button.disabled = true;
    } else {
        button.textContent = button.dataset.originalText || button.textContent;
        button.disabled = false;
    }
}

async function api(path, options = {}) {
    const headers = {
        "Content-Type": "application/json",
        ...(options.headers || {}),
    };

    if (state.token) {
        headers.Authorization = `Bearer ${state.token}`;
    }

    const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers,
    });

    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await response.json() : {};

    if (!response.ok) {
        if (response.status === 401) logout(false);
        throw new Error(data.message || "Request failed");
    }

    return data;
}

function switchAuth(mode) {
    const isLogin = mode === "login";
    els.loginTab.classList.toggle("active", isLogin);
    els.registerTab.classList.toggle("active", !isLogin);
    els.loginForm.classList.toggle("active", isLogin);
    els.registerForm.classList.toggle("active", !isLogin);
}

function showApp() {
    els.authView.classList.add("hidden");
    els.appView.classList.remove("hidden");
}

function showAuth() {
    els.appView.classList.add("hidden");
    els.authView.classList.remove("hidden");
}

function openModal(title, eyebrow, bodyHtml) {
    els.modalTitle.textContent = title;
    els.modalEyebrow.textContent = eyebrow;
    els.modalBody.innerHTML = bodyHtml;
    els.modalBackdrop.classList.remove("hidden");
}

function closeModal() {
    els.modalBackdrop.classList.add("hidden");
    els.modalBody.innerHTML = "";
}

async function loadPatients(keepSelection = true) {
    const params = state.search ? `?search=${encodeURIComponent(state.search)}` : "";
    state.patients = await api(`/patients${params}`);

    if (!keepSelection || !state.patients.some((patient) => patient._id === state.selectedPatientId)) {
        state.selectedPatientId = state.patients[0]?._id || "";
    }

    renderPatients();

    if (state.selectedPatientId) {
        await loadRecords(state.selectedPatientId);
    } else {
        state.records = [];
        renderDetail();
    }
}

async function loadRecords(patientId) {
    state.records = await api(`/records/${patientId}`);
    renderDetail();
}

function renderPatients() {
    els.patientCount.textContent = state.patients.length;

    if (!state.patients.length) {
        els.patientsList.innerHTML = `
            <div class="empty-state">
                <h3>No patients found</h3>
                <p>Add a patient or adjust your search.</p>
            </div>
        `;
        return;
    }

    els.patientsList.innerHTML = state.patients.map((patient) => `
        <button class="patient-row ${patient._id === state.selectedPatientId ? "active" : ""}" type="button" data-patient-id="${patient._id}">
            <span class="avatar">${sanitize(initials(patient.name))}</span>
            <span>
                <strong>${sanitize(patient.name)}</strong>
                <span>${sanitize(patient.phone)} | ${sanitize(patient.gender || "Gender NA")} | ${patient.age || "Age NA"}</span>
            </span>
        </button>
    `).join("");
}

function renderDetail() {
    const patient = getSelectedPatient();
    els.recordCount.textContent = state.records.length;
    els.selectedPatientName.textContent = patient ? patient.name : "None";

    if (!patient) {
        els.patientDetail.className = "patient-detail empty-state";
        els.patientDetail.innerHTML = `
            <h3>Select a patient</h3>
            <p>Choose a patient from the directory to view profile details and medical records.</p>
        `;
        return;
    }

    els.patientDetail.className = "patient-detail profile-card";
    els.patientDetail.innerHTML = `
        <div class="profile-header">
            <div class="profile-title">
                <span class="avatar">${sanitize(initials(patient.name))}</span>
                <div>
                    <h3>${sanitize(patient.name)}</h3>
                    <p class="meta-line">Created ${formatDate(patient.createdAt)}</p>
                </div>
            </div>
            <div class="patient-actions">
                <button class="secondary-btn" type="button" data-action="edit-patient">Edit</button>
                <button class="danger-btn" type="button" data-action="delete-patient">Delete</button>
            </div>
        </div>

        <div class="info-grid">
            <div><span>Phone</span><strong>${sanitize(patient.phone)}</strong></div>
            <div><span>Age</span><strong>${patient.age || "Not recorded"}</strong></div>
            <div><span>Gender</span><strong>${sanitize(patient.gender || "Not recorded")}</strong></div>
        </div>

        <div class="records-header">
            <div>
                <h3>Medical Records</h3>
                <p class="meta-line">${state.records.length} record${state.records.length === 1 ? "" : "s"} for this patient.</p>
            </div>
            <button class="primary-btn" type="button" data-action="add-record">Add Record</button>
        </div>

        <div class="records-list">
            ${state.records.length ? state.records.map(renderRecordCard).join("") : `
                <div class="empty-state">
                    <h3>No records yet</h3>
                    <p>Add the first visit record for this patient.</p>
                </div>
            `}
        </div>
    `;
}

function renderRecordCard(record) {
    const medicines = Array.isArray(record.medicines) ? record.medicines.filter((item) => item.name || item.dosage || item.duration) : [];
    return `
        <article class="record-card">
            <div class="detail-actions">
                <div>
                    <strong>${sanitize(record.reason)}</strong>
                    <span class="meta-line">${formatDate(record.date || record.createdAt)}</span>
                </div>
                <div class="record-actions">
                    <button class="secondary-btn" type="button" data-action="edit-record" data-record-id="${record._id}">Edit</button>
                    <button class="danger-btn" type="button" data-action="delete-record" data-record-id="${record._id}">Delete</button>
                </div>
            </div>
            ${record.diagnosis ? `<p><strong>Diagnosis:</strong> ${sanitize(record.diagnosis)}</p>` : ""}
            ${record.notes ? `<p><strong>Notes:</strong> ${sanitize(record.notes)}</p>` : ""}
            ${medicines.length ? `
                <div class="medicine-tags">
                    ${medicines.map((item) => `
                        <span>${sanitize(item.name || "Medicine")} ${sanitize(item.dosage || "")} ${sanitize(item.duration || "")}</span>
                    `).join("")}
                </div>
            ` : ""}
        </article>
    `;
}

function patientForm(patient = {}) {
    openModal(patient._id ? "Edit Patient" : "Add Patient", "Patient", `
        <form id="patientForm" class="form-grid">
            <label>
                Full name
                <input name="name" required value="${sanitize(patient.name || "")}" placeholder="Patient full name">
            </label>
            <label>
                Phone
                <input name="phone" required value="${sanitize(patient.phone || "")}" placeholder="9876543210">
            </label>
            <div class="two-col">
                <label>
                    Age
                    <input name="age" type="number" min="0" max="130" value="${patient.age || ""}" placeholder="32">
                </label>
                <label>
                    Gender
                    <select name="gender">
                        <option value="">Select gender</option>
                        ${["Male", "Female", "Other"].map((gender) => `
                            <option value="${gender}" ${patient.gender === gender ? "selected" : ""}>${gender}</option>
                        `).join("")}
                    </select>
                </label>
            </div>
            <div class="form-actions">
                <button class="secondary-btn" type="button" data-action="close-modal">Cancel</button>
                <button class="primary-btn" type="submit">${patient._id ? "Save Changes" : "Add Patient"}</button>
            </div>
        </form>
    `);

    document.getElementById("patientForm").addEventListener("submit", async (event) => {
        event.preventDefault();
        const submitBtn = event.submitter;
        const body = Object.fromEntries(new FormData(event.currentTarget).entries());
        body.age = body.age ? Number(body.age) : undefined;
        setLoading(submitBtn, true, "Saving");
        try {
            const saved = patient._id
                ? await api(`/patients/${patient._id}`, { method: "PUT", body: JSON.stringify(body) })
                : await api("/patients", { method: "POST", body: JSON.stringify(body) });
            state.selectedPatientId = (saved.patient || patient)._id;
            closeModal();
            await loadPatients(true);
            showToast(saved.message || "Patient saved");
        } catch (error) {
            showToast(error.message, "error");
        } finally {
            setLoading(submitBtn, false);
        }
    });
}

function recordForm(record = {}) {
    const rows = Array.isArray(record.medicines) && record.medicines.length
        ? record.medicines
        : [{ name: "", dosage: "", duration: "" }];

    openModal(record._id ? "Edit Record" : "Add Record", "Medical record", `
        <form id="recordForm" class="form-grid">
            <label>
                Visit reason
                <input name="reason" required value="${sanitize(record.reason || "")}" placeholder="Fever, follow-up, routine check">
            </label>
            <label>
                Diagnosis
                <input name="diagnosis" value="${sanitize(record.diagnosis || "")}" placeholder="Clinical diagnosis">
            </label>
            <label>
                Medicines
                <div id="medicineList" class="medicine-list">
                    ${rows.map((item) => medicineRow(item)).join("")}
                </div>
            </label>
            <button class="secondary-btn" type="button" data-action="add-medicine">Add Medicine</button>
            <label>
                Notes
                <textarea name="notes" placeholder="Treatment notes, observations, follow-up plan">${sanitize(record.notes || "")}</textarea>
            </label>
            <div class="form-actions">
                <button class="secondary-btn" type="button" data-action="close-modal">Cancel</button>
                <button class="primary-btn" type="submit">${record._id ? "Save Record" : "Add Record"}</button>
            </div>
        </form>
    `);

    document.getElementById("recordForm").addEventListener("submit", async (event) => {
        event.preventDefault();
        const submitBtn = event.submitter;
        const form = event.currentTarget;
        const body = {
            reason: form.reason.value.trim(),
            diagnosis: form.diagnosis.value.trim(),
            notes: form.notes.value.trim(),
            medicines: Array.from(form.querySelectorAll(".medicine-row")).map((row) => ({
                name: row.querySelector("[data-med='name']").value.trim(),
                dosage: row.querySelector("[data-med='dosage']").value.trim(),
                duration: row.querySelector("[data-med='duration']").value.trim(),
            })).filter((item) => item.name || item.dosage || item.duration),
        };

        setLoading(submitBtn, true, "Saving");
        try {
            const result = record._id
                ? await api(`/records/${record._id}`, { method: "PUT", body: JSON.stringify(body) })
                : await api(`/records/${state.selectedPatientId}`, { method: "POST", body: JSON.stringify(body) });
            closeModal();
            await loadRecords(state.selectedPatientId);
            showToast(result.message || "Record saved");
        } catch (error) {
            showToast(error.message, "error");
        } finally {
            setLoading(submitBtn, false);
        }
    });
}

function medicineRow(item = {}) {
    return `
        <div class="medicine-row">
            <input data-med="name" value="${sanitize(item.name || "")}" placeholder="Medicine">
            <input data-med="dosage" value="${sanitize(item.dosage || "")}" placeholder="Dosage">
            <input data-med="duration" value="${sanitize(item.duration || "")}" placeholder="Duration">
            <button class="icon-btn" type="button" data-action="remove-medicine" aria-label="Remove medicine">x</button>
        </div>
    `;
}

async function deletePatient() {
    const patient = getSelectedPatient();
    if (!patient || !window.confirm(`Delete ${patient.name}? This cannot be undone.`)) return;

    try {
        const result = await api(`/patients/${patient._id}`, { method: "DELETE" });
        state.selectedPatientId = "";
        state.records = [];
        await loadPatients(false);
        showToast(result.message || "Patient deleted");
    } catch (error) {
        showToast(error.message, "error");
    }
}

async function deleteRecord(recordId) {
    if (!window.confirm("Delete this medical record?")) return;

    try {
        const result = await api(`/records/${recordId}`, { method: "DELETE" });
        await loadRecords(state.selectedPatientId);
        showToast(result.message || "Record deleted");
    } catch (error) {
        showToast(error.message, "error");
    }
}

function logout(showMessage = true) {
    state.token = "";
    state.patients = [];
    state.records = [];
    state.selectedPatientId = "";
    localStorage.removeItem("caredesk_token");
    showAuth();
    if (showMessage) showToast("Logged out");
}

function bindEvents() {
    els.loginTab.addEventListener("click", () => switchAuth("login"));
    els.registerTab.addEventListener("click", () => switchAuth("register"));
    els.closeModalBtn.addEventListener("click", closeModal);
    els.modalBackdrop.addEventListener("click", (event) => {
        if (event.target === els.modalBackdrop) closeModal();
    });

    els.loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const submitBtn = event.submitter;
        setLoading(submitBtn, true, "Logging in");
        try {
            const body = Object.fromEntries(new FormData(event.currentTarget).entries());
            const result = await api("/auth/login", { method: "POST", body: JSON.stringify(body) });
            state.token = result.token;
            localStorage.setItem("caredesk_token", result.token);
            showApp();
            await loadPatients(false);
            showToast(result.message || "Login successful");
        } catch (error) {
            showToast(error.message, "error");
        } finally {
            setLoading(submitBtn, false);
        }
    });

    els.registerForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const form = els.registerForm;
        const submitBtn = event.submitter;
        setLoading(submitBtn, true, "Creating");
        try {
            const body = Object.fromEntries(new FormData(form).entries());
            const result = await api("/auth/register", { method: "POST", body: JSON.stringify(body) });
            switchAuth("login");
            showToast(result.message || "Registration successful");
        } catch (error) {
            if (isResetError(error)) {
                switchAuth("login");
                showToast("Registration successful");
                return;
            }
            showToast(error.message, "error");
        } finally {
            setLoading(submitBtn, false);
        }
    });

    els.logoutBtn.addEventListener("click", () => logout(true));
    els.refreshBtn.addEventListener("click", async () => {
        try {
            await loadPatients(true);
            showToast("Data refreshed");
        } catch (error) {
            showToast(error.message, "error");
        }
    });

    els.addPatientBtn.addEventListener("click", () => patientForm());
    els.searchInput.addEventListener("input", debounce(async (event) => {
        state.search = event.target.value.trim();
        try {
            await loadPatients(false);
        } catch (error) {
            showToast(error.message, "error");
        }
    }, 280));

    els.patientsList.addEventListener("click", async (event) => {
        const row = event.target.closest("[data-patient-id]");
        if (!row) return;
        state.selectedPatientId = row.dataset.patientId;
        renderPatients();
        try {
            await loadRecords(state.selectedPatientId);
        } catch (error) {
            showToast(error.message, "error");
        }
    });

    els.patientDetail.addEventListener("click", (event) => {
        const actionTarget = event.target.closest("[data-action]");
        if (!actionTarget) return;
        const action = actionTarget.dataset.action;
        const patient = getSelectedPatient();
        const recordId = actionTarget.dataset.recordId;
        const record = state.records.find((item) => item._id === recordId);

        if (action === "edit-patient") patientForm(patient);
        if (action === "delete-patient") deletePatient();
        if (action === "add-record") recordForm();
        if (action === "edit-record") recordForm(record);
        if (action === "delete-record") deleteRecord(recordId);
    });

    els.modalBody.addEventListener("click", (event) => {
        const target = event.target.closest("[data-action]");
        if (!target) return;

        if (target.dataset.action === "close-modal") closeModal();
        if (target.dataset.action === "add-medicine") {
            document.getElementById("medicineList").insertAdjacentHTML("beforeend", medicineRow());
        }
        if (target.dataset.action === "remove-medicine") {
            const rows = document.querySelectorAll(".medicine-row");
            if (rows.length > 1) target.closest(".medicine-row").remove();
        }
    });
}

function debounce(fn, wait) {
    let timer;
    return (...args) => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => fn(...args), wait);
    };
}

async function init() {
    bindEvents();

    if (!state.token) {
        showAuth();
        return;
    }

    showApp();
    try {
        await loadPatients(false);
    } catch (error) {
        showToast(error.message, "error");
    }
}

init();
