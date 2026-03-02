document.addEventListener('DOMContentLoaded', () => {
    // Tabs
    const tabs = document.querySelectorAll('.tab-btn');
    const contents = document.querySelectorAll('.tab-content');

    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            tabs.forEach(t => t.classList.remove('active'));
            contents.forEach(c => c.classList.remove('active'));

            tab.classList.add('active');
            document.getElementById(`${tab.dataset.tab}-tab`).classList.add('active');

            if (tab.dataset.tab === 'dashboard') loadDashboard();
            if (tab.dataset.tab === 'repository') refreshAutomationList();
        });
    });

    // Elements
    const fileInput = document.getElementById('file-input');
    const selectBtn = document.getElementById('select-btn');
    const dropZone = document.getElementById('drop-zone');
    const statusSection = document.getElementById('status-section');
    const resultSection = document.getElementById('result-section');
    const uploadSection = document.getElementById('upload-section');

    const stepUpload = document.getElementById('step-upload');
    const stepTranscribe = document.getElementById('step-transcribe');
    const stepAnalyze = document.getElementById('step-analyze');

    const chaptersList = document.getElementById('chapters-list');
    const keywordsList = document.getElementById('keywords-list');
    const transcriptText = document.getElementById('transcript-text');

    const downloadBtn = document.getElementById('download-btn');
    const analyzeBtn = document.getElementById('analyze-btn');
    const downloadCsvBtn = document.getElementById('download-csv-btn');
    const showNameInput = document.getElementById('show-name');
    const newBtn = document.getElementById('new-btn');

    const automationList = document.getElementById('automation-list');
    const refreshAutomationBtn = document.getElementById('refresh-automation-btn');

    const keywordsCloud = document.getElementById('keywords-cloud');
    const searchInput = document.getElementById('search-input');
    const searchBtn = document.getElementById('search-btn');
    const searchResults = document.getElementById('search-results');

    let currentTranscript = null;
    let currentFullText = "";
    let currentChapters = [];
    let currentKeywords = [];

    // --- CATEGORIES STATE ---
    let allCategories = [];       // [{slug, name, ...}]
    let activeCategory = '';      // '' = all

    // --- AUTHENTICATION LOGIC ---
    const loginOverlay = document.getElementById('login-overlay');
    const loginForm = document.getElementById('login-form');
    const loginError = document.getElementById('login-error');
    const logoutBtn = document.getElementById('logout-btn');

    function checkAuth() {
        const token = localStorage.getItem('token');
        if (!token) {
            showLogin();
        } else {
            if (loginOverlay) loginOverlay.classList.add('hidden');
            if (logoutBtn) logoutBtn.classList.remove('hidden');
            loadCategories().then(() => {
                loadDashboard();
                refreshAutomationList();
            });
        }
    }

    function showLogin() {
        if (loginOverlay) loginOverlay.classList.remove('hidden');
        if (logoutBtn) logoutBtn.classList.add('hidden');
    }

    async function handleLogin(e) {
        e.preventDefault();
        const usernameInput = document.getElementById('username');
        const passwordInput = document.getElementById('password');

        try {
            const formData = new FormData();
            formData.append('username', usernameInput.value);
            formData.append('password', passwordInput.value);

            const response = await fetch('/token', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) throw new Error('Invalid credentials');

            const data = await response.json();
            localStorage.setItem('token', data.access_token);

            passwordInput.value = '';
            loginError.classList.add('hidden');

            checkAuth();
        } catch (error) {
            console.error(error);
            loginError.classList.remove('hidden');
        }
    }

    function logout() {
        localStorage.removeItem('token');
        checkAuth();
    }

    async function authenticatedFetch(url, options = {}) {
        const token = localStorage.getItem('token');
        if (!token) {
            showLogin();
            throw new Error('No token');
        }

        const headers = { ...(options.headers || {}), 'Authorization': `Bearer ${token}` };
        options.headers = headers;

        const response = await fetch(url, options);

        if (response.status === 401) {
            logout();
            throw new Error('Unauthorized');
        }

        return response;
    }

    if (loginForm) loginForm.addEventListener('submit', handleLogin);
    if (logoutBtn) logoutBtn.addEventListener('click', logout);

    // --- CATEGORIES ---

    // Color map: slug → CSS class (defined in style.css)
    function categoryBadgeHtml(slug, isPrimary = false) {
        if (!slug) return '';
        const cat = allCategories.find(c => c.slug === slug);
        const label = cat ? cat.name : slug;
        const primaryClass = isPrimary ? 'cat-badge--primary' : 'cat-badge--secondary';
        return `<span class="cat-badge cat-badge--${slug} ${primaryClass}" title="${isPrimary ? 'Hlavní' : 'Vedlejší'} kategorie">${label}</span>`;
    }

    function categoryBadgesHtml(primary, secondary = []) {
        let html = '';
        if (primary) html += categoryBadgeHtml(primary, true);
        secondary.forEach(s => { html += categoryBadgeHtml(s, false); });
        return html || '<span class="cat-badge cat-badge--none">Bez kategorie</span>';
    }

    async function loadCategories() {
        try {
            const response = await authenticatedFetch('/categories');
            const data = await response.json();
            allCategories = data.categories || [];
            renderCategoryFilterBar();
        } catch (e) {
            console.error('Could not load categories', e);
        }
    }

    function renderCategoryFilterBar() {
        const bar = document.getElementById('category-filter-bar');
        if (!bar) return;

        // Keep the "Vše" button, append category buttons
        bar.innerHTML = `<button class="cat-filter-btn ${activeCategory === '' ? 'active' : ''}" data-category="">Vše</button>`;
        allCategories.forEach(cat => {
            bar.innerHTML += `<button class="cat-filter-btn cat-filter-btn--${cat.slug} ${activeCategory === cat.slug ? 'active' : ''}" data-category="${cat.slug}">${cat.name}</button>`;
        });

        bar.querySelectorAll('.cat-filter-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                activeCategory = btn.dataset.category;
                bar.querySelectorAll('.cat-filter-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                refreshAutomationList();
            });
        });
    }

    // --- UPLOAD TAB ---

    if (selectBtn) {
        selectBtn.addEventListener('click', () => {
            if (fileInput) fileInput.click();
        });
    }

    if (fileInput) {
        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleUpload(e.target.files[0]);
            }
        });
    }

    if (dropZone) {
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.style.borderColor = 'var(--primary)';
            dropZone.style.background = 'rgba(139, 92, 246, 0.05)';
        });

        dropZone.addEventListener('dragleave', () => {
            dropZone.style.borderColor = 'var(--glass-border)';
            dropZone.style.background = 'transparent';
        });

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.style.borderColor = 'var(--glass-border)';
            dropZone.style.background = 'transparent';
            if (e.dataTransfer.files.length > 0) {
                handleUpload(e.dataTransfer.files[0]);
            }
        });
    }

    async function handleUpload(file) {
        if (file.name.endsWith('.txt')) {
            handleTextFile(file);
            return;
        }

        uploadSection.classList.add('hidden');
        statusSection.classList.remove('hidden');

        const formData = new FormData();
        formData.append('file', file);
        showNameInput.value = file.name.replace(/\.[^/.]+$/, "");

        try {
            const response = await authenticatedFetch('/transcribe', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Chyba při přepisu audia');
            }

            const data = await response.json();
            currentTranscript = data.transcript;
            currentFullText = data.full_text;
            showTranscriptionResults(data);
        } catch (error) {
            console.error(error);
            alert(`Chyba: ${error.message}`);
            resetUI();
        }
    }

    async function handleTextFile(file) {
        const text = await file.text();
        uploadSection.classList.add('hidden');
        resultSection.classList.remove('hidden');
        showNameInput.value = file.name.replace(/\.[^/.]+$/, "");

        try {
            const data = JSON.parse(text);
            if (data.transcript) {
                currentTranscript = data.transcript;
                currentFullText = data.full_text || "";
            } else {
                throw new Error("Not our JSON");
            }
        } catch (e) {
            const lines = text.split('\n').filter(l => l.trim());
            currentTranscript = lines.map((l, i) => {
                const match = l.match(/^\[(\d+\.?\d*)\]/);
                return {
                    text: l.replace(/^\[\d+\.?\d*\]\s*/, ''),
                    start: match ? parseFloat(match[1]) : i * 2
                };
            });
            currentFullText = text;
        }

        showTranscriptionResults({ transcript: currentTranscript });
    }

    function showTranscriptionResults(data) {
        statusSection.classList.add('hidden');
        resultSection.classList.remove('hidden');

        const chaptersContainer = document.getElementById('chapters-list');
        const keywordsContainer = document.getElementById('keywords-list');
        const transcriptContainer = document.getElementById('transcript-text');

        chaptersContainer.innerHTML = '<p class="placeholder-text">Klikněte na tlačítko "Analyzovat přes AI" pro vygenerování kapitol a klíčových slov.</p>';
        keywordsContainer.innerHTML = '';
        analyzeBtn.disabled = false;
        analyzeBtn.innerText = "Analyzovat přes AI";

        transcriptContainer.innerHTML = data.transcript.map(line => `
            <div class="transcript-line">
                <span class="timestamp">${formatTime(line.start)}</span>
                <span class="text">${line.text}</span>
            </div>
        `).join('');
    }

    async function startAnalysis() {
        if (!currentTranscript) return;

        analyzeBtn.disabled = true;
        analyzeBtn.innerText = "Analyzuji...";

        try {
            const response = await authenticatedFetch('/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ transcript: currentTranscript })
            });

            if (!response.ok) throw new Error("Analýza selhala");

            const data = await response.json();
            renderAnalysis(data);
        } catch (error) {
            console.error(error);
            alert("Analýza selhala: " + error.message);
            analyzeBtn.disabled = false;
            analyzeBtn.innerText = "Zkusit znovu";
        }
    }

    function renderAnalysis(data) {
        currentChapters = data.chapters || [];
        currentKeywords = data.keywords || [];
        analyzeBtn.innerText = "Hotovo";

        const chaptersContainer = document.getElementById('chapters-list');
        const keywordsContainer = document.getElementById('keywords-list');

        chaptersContainer.innerHTML = currentChapters.map(chapter => `
            <div class="chapter-item">
                <span class="chapter-title">${chapter.title}</span>
                <span class="timestamp">${formatTime(chapter.start_time)}</span>
            </div>
        `).join('') || '<p>Žádné kapitoly.</p>';

        keywordsContainer.innerHTML = currentKeywords.map(word => `
            <span class="tag">${word}</span>
        `).join('') || '<p>Žádná klíčová slova.</p>';
    }

    function downloadTranscript() {
        if (!currentTranscript && !currentFullText) {
            alert("Není co stahovat.");
            return;
        }

        const content = currentFullText || currentTranscript.map(l => `[${formatTime(l.start)}] ${l.text}`).join('\n');
        const element = document.createElement('a');
        element.setAttribute('href', 'data:text/plain;charset=utf-8,' + encodeURIComponent(content));

        const now = new Date();
        const dateStr = now.toISOString().split('T')[0];
        const timeStr = now.getHours().toString().padStart(2, '0') + now.getMinutes().toString().padStart(2, '0');
        element.setAttribute('download', `prepis_${dateStr}_${timeStr}.txt`);

        element.style.display = 'none';
        document.body.appendChild(element);
        element.click();
        document.body.removeChild(element);
    }

    function downloadCSV() {
        if (!currentTranscript) {
            alert("Není co exportovat.");
            return;
        }

        const showName = showNameInput.value || "Bez názvu";
        const transcription = currentFullText || currentTranscript.map(l => `[${formatTime(l.start)}] ${l.text}`).join('\n');
        const chapters = currentChapters.map(c => `${c.title} [${formatTime(c.start_time)}]`).join('\n');
        const keywords = currentKeywords.join(', ');

        const rows = [
            ["Název pořadu", "Přepis", "Kapitoly", "Klíčová slova"],
            [showName, transcription, chapters, keywords]
        ];

        let csvContent = "data:text/csv;charset=utf-8," + "\uFEFF";
        rows.forEach(row => {
            const escapedRow = row.map(text => `"${String(text).replace(/"/g, '""')}"`).join(';');
            csvContent += escapedRow + "\r\n";
        });

        const encodedUri = encodeURI(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);
        const now = new Date();
        const dateStr = now.toISOString().split('T')[0];
        link.setAttribute("download", `export_${showName.replace(/[^a-z0-9]/gi, '_').toLowerCase()}_${dateStr}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    function formatTime(seconds) {
        const h = Math.floor(seconds / 3600);
        const m = Math.floor((seconds % 3600) / 60);
        const s = Math.floor(seconds % 60);
        const mm = String(m).padStart(2, '0');
        const ss = String(s).padStart(2, '0');
        if (h > 0) return `${h}:${mm}:${ss}`;
        return `${mm}:${ss}`;
    }

    // --- DASHBOARD ---

    async function loadDashboard() {
        try {
            const response = await authenticatedFetch('/stats/global');
            const data = await response.json();

            if (data.top_keywords.length === 0) {
                keywordsCloud.innerHTML = '<p class="placeholder-text">Zatím žádná data.</p>';
                return;
            }

            keywordsCloud.innerHTML = data.top_keywords.map(k =>
                `<span class="keyword-tag" data-keyword="${k.text}" style="font-size: ${Math.max(0.8, Math.min(1.5, k.count / 2))}rem">
                    ${k.text} (${k.count})
                </span>`
            ).join('');
        } catch (e) {
            console.error(e);
        }
    }

    if (keywordsCloud) {
        keywordsCloud.addEventListener('click', (e) => {
            const tag = e.target.closest('.keyword-tag');
            if (tag && tag.dataset.keyword) {
                searchInput.value = tag.dataset.keyword;
                performSearch();
                document.querySelector('.input-group').scrollIntoView({ behavior: 'smooth' });
            }
        });
    }

    async function performSearch() {
        const query = searchInput.value.trim();
        if (!query) return;

        searchResults.innerHTML = '<p>Vyhledávám...</p>';
        try {
            const response = await authenticatedFetch('/search', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ query })
            });
            const data = await response.json();
            const results = data.results || [];

            if (results.length === 0) {
                searchResults.innerHTML = '<p>Nebylo nic nalezeno.</p>';
                return;
            }

            searchResults.innerHTML = results.map(r => `
                <div class="result-item-preview" data-filename="${r.filename.replace(/"/g, '&quot;')}" style="cursor: pointer;">
                    <div class="result-header">
                        <h4>${r.filename}</h4>
                        <div class="cat-badges-row">${categoryBadgesHtml(r.category_primary, r.category_secondary || [])}</div>
                    </div>
                    <div class="result-meta">${r.podcast} | ${r.episode}</div>
                    <div class="result-snippet">"...${r.preview}..."</div>
                </div>
            `).join('');
        } catch (e) {
            console.error(e);
            searchResults.innerHTML = '<p>Chyba vyhledávání.</p>';
        }
    }

    // --- ARCHIVE (AUTOMATION LIST) ---

    async function refreshAutomationList() {
        try {
            const url = activeCategory
                ? `/automation/list?category=${encodeURIComponent(activeCategory)}`
                : '/automation/list';

            const response = await authenticatedFetch(url);
            if (!response.ok) throw new Error("Nelze načíst historii");
            const data = await response.json();

            if (!data.files || data.files.length === 0) {
                automationList.innerHTML = '<p class="placeholder-text">Zatím žádná automaticky zpracovaná videa.</p>';
                return;
            }

            automationList.innerHTML = data.files.map(item => `
                <div class="automation-item" data-filename="${item.name.replace(/"/g, '&quot;')}" style="cursor: pointer;">
                    <div class="automation-info">
                        <span class="automation-title">${item.name}</span>
                        <span class="automation-meta">${item.podcast || "-"} | ${item.episode || "-"}</span>
                        <div class="cat-badges-row mt-1">${categoryBadgesHtml(item.category_primary, item.category_secondary || [])}</div>
                    </div>
                    <span class="timestamp small">${new Date(item.processed_at).toLocaleString('cs-CZ')}</span>
                </div>
            `).join('');
        } catch (error) {
            console.error(error);
        }
    }

    function resetUI() {
        [stepUpload, stepTranscribe, stepAnalyze].forEach(s => {
            if (s) s.className = 'step pending';
        });

        if (statusSection) statusSection.classList.add('hidden');
        if (resultSection) resultSection.classList.add('hidden');
        if (uploadSection) uploadSection.classList.remove('hidden');

        if (fileInput) fileInput.value = '';
        currentTranscript = null;
        currentFullText = "";
        if (showNameInput) showNameInput.value = "";
    }

    // --- MODAL ---

    const modal = document.getElementById('detail-modal');
    const closeModalBtn = document.querySelector('.close-modal');
    let currentDetailData = null;
    let currentDetailFilename = null;

    window.openDetail = async function (filename) {
        currentDetailFilename = filename;
        modal.classList.add('visible');
        modal.classList.remove('hidden');
        document.querySelector('.modal-body').scrollTop = 0;
        document.getElementById('modal-title').innerText = "Načítám...";

        // Reset category editor
        hideCategoryEditor();

        try {
            const response = await authenticatedFetch(`/automation/detail?filename=${encodeURIComponent(filename)}`);
            if (!response.ok) throw new Error("Nelze načíst detail");

            const data = await response.json();
            currentDetailData = data;

            document.getElementById('modal-title').innerText = data.episode || data.filename;
            document.getElementById('modal-podcast').innerText = data.podcast || "-";
            document.getElementById('modal-episode').innerText = data.episode || "-";
            document.getElementById('modal-filename').innerText = data.filename;

            // Categories view
            renderModalCategoriesView(data.category_primary, data.category_secondary || []);

            // Summary
            const summaryDiv = document.getElementById('modal-summary');
            summaryDiv.innerHTML = data.analysis?.summary
                ? `<p>${data.analysis.summary}</p>`
                : "<p><em>Shrnutí není k dispozici.</em></p>";

            // Highlights
            const highlightsDiv = document.getElementById('modal-highlights');
            const highlights = data.analysis?.highlights || [];
            highlightsDiv.innerHTML = highlights.length > 0
                ? highlights.map(h => `
                    <div class="highlight-card">
                        <h5>${h.title}</h5>
                        <p>${h.perex}</p>
                    </div>`).join('')
                : "<p class='full-width'><em>Žádné hlavní myšlenky.</em></p>";

            // Chapters
            const chaptersDiv = document.getElementById('modal-chapters');
            const chapters = data.analysis?.chapters || [];
            chaptersDiv.innerHTML = chapters.length > 0
                ? chapters.map(c => `
                    <div class="chapter-item">
                        <span class="timestamp">${c.time || formatTime(c.start_time)}</span> ${c.title}
                    </div>`).join('')
                : "<p>Žádné kapitoly.</p>";

            // Keywords
            const keywordsDiv = document.getElementById('modal-keywords');
            const keywords = data.analysis?.keywords || [];
            keywordsDiv.innerHTML = keywords.length > 0
                ? keywords.map(k => `<span class="tag">${k}</span>`).join('')
                : "<p>Žádná klíčová slova.</p>";

            // Transcript
            const transcriptDiv = document.getElementById('modal-transcript');
            transcriptDiv.innerHTML = data.transcript && data.transcript.length > 0
                ? data.transcript.map(t => `<p><span class="timestamp">[${formatTime(t.start)}]</span> ${t.text}</p>`).join('')
                : "<p>Přepis není k dispozici.</p>";

        } catch (error) {
            console.error(error);
            alert("Chyba při načítání detailu: " + error.message);
            closeModal();
        }
    };

    function renderModalCategoriesView(primary, secondary) {
        const view = document.getElementById('modal-categories-view');
        if (!view) return;

        const badgesHtml = categoryBadgesHtml(primary, secondary);
        view.innerHTML = `
            <div class="modal-cat-row">
                <div class="cat-badges-row">${badgesHtml}</div>
                <button class="btn-small btn-secondary cat-edit-btn" id="cat-edit-trigger">✏️ Upravit</button>
            </div>
        `;

        document.getElementById('cat-edit-trigger')?.addEventListener('click', showCategoryEditor);
    }

    function showCategoryEditor() {
        if (!currentDetailData) return;

        const editor = document.getElementById('modal-categories-editor');
        editor.classList.remove('hidden');
        document.getElementById('cat-edit-trigger')?.setAttribute('disabled', 'true');

        // Build <option> list
        const noneOption = '<option value="">— žádná —</option>';
        const options = allCategories.map(c =>
            `<option value="${c.slug}">${c.name}</option>`
        ).join('');

        const primarySel = document.getElementById('cat-primary-select');
        const sec1Sel = document.getElementById('cat-secondary-1-select');
        const sec2Sel = document.getElementById('cat-secondary-2-select');

        primarySel.innerHTML = options;
        sec1Sel.innerHTML = options;
        sec2Sel.innerHTML = noneOption + options;

        // Pre-fill current values
        primarySel.value = currentDetailData.category_primary || '';
        sec1Sel.value = (currentDetailData.category_secondary || [])[0] || '';
        sec2Sel.value = (currentDetailData.category_secondary || [])[1] || '';
    }

    function hideCategoryEditor() {
        const editor = document.getElementById('modal-categories-editor');
        if (editor) editor.classList.add('hidden');
        const msg = document.getElementById('cat-save-msg');
        if (msg) { msg.classList.add('hidden'); msg.textContent = ''; }
    }

    document.getElementById('cat-cancel-btn')?.addEventListener('click', hideCategoryEditor);

    document.getElementById('cat-save-btn')?.addEventListener('click', async () => {
        if (!currentDetailFilename) return;

        const primary = document.getElementById('cat-primary-select').value;
        const sec1 = document.getElementById('cat-secondary-1-select').value;
        const sec2 = document.getElementById('cat-secondary-2-select').value;
        const secondary = [sec1, sec2].filter(Boolean);

        const msg = document.getElementById('cat-save-msg');
        msg.classList.remove('hidden', 'cat-save-msg--error');
        msg.textContent = 'Ukládám...';

        try {
            const response = await authenticatedFetch(
                `/episodes/${encodeURIComponent(currentDetailFilename)}/categories`,
                {
                    method: 'PATCH',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ category_primary: primary, category_secondary: secondary })
                }
            );

            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || 'Chyba uložení');
            }

            // Update local state
            currentDetailData.category_primary = primary;
            currentDetailData.category_secondary = secondary;

            msg.textContent = '✅ Uloženo';
            renderModalCategoriesView(primary, secondary);
            hideCategoryEditor();

            // Refresh archive list in background
            refreshAutomationList();

        } catch (e) {
            msg.classList.add('cat-save-msg--error');
            msg.textContent = `❌ ${e.message}`;
        }
    });

    function closeModal() {
        modal.classList.remove('visible');
        modal.classList.add('hidden');
        currentDetailData = null;
        currentDetailFilename = null;
    }

    if (closeModalBtn) closeModalBtn.addEventListener('click', closeModal);
    window.addEventListener('click', (e) => {
        if (e.target === modal) closeModal();
    });

    // Modal Downloads
    document.getElementById('modal-download-txt')?.addEventListener('click', () => {
        if (!currentDetailData) return;
        const content = currentDetailData.transcript.map(l => `[${formatTime(l.start)}] ${l.text}`).join('\n');
        const blob = new Blob([content], { type: 'text/plain' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${currentDetailData.filename.replace(/\.[^/.]+$/, "")}_transcript.txt`;
        a.click();
        URL.revokeObjectURL(url);
    });

    document.getElementById('modal-download-csv')?.addEventListener('click', () => {
        if (!currentDetailData) return;
        const showName = currentDetailData.podcast || "Podcast";
        const dateStr = new Date().toLocaleDateString('cs-CZ');
        const transcription = currentDetailData.transcript.map(l => `[${formatTime(l.start)}] ${l.text}`).join(' ');
        const chapters = (currentDetailData.analysis?.chapters || []).map(c => `${c.time || ''} ${c.title}`).join(' | ');
        const keywords = (currentDetailData.analysis?.keywords || []).join(', ');
        const categories = [currentDetailData.category_primary, ...(currentDetailData.category_secondary || [])].filter(Boolean).join(', ');

        const header = ["Datum", "Název pořadu", "Kategorie", "Přepis", "Kapitoly", "Klíčová slova"];
        const row = [dateStr, showName, categories, transcription, chapters, keywords];

        const escape = (text) => `"${String(text).replace(/"/g, '""')}"`;
        const csvContent = "\uFEFF" + header.map(escape).join(';') + "\n" + row.map(escape).join(';');

        const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
        const link = document.createElement("a");
        const url = URL.createObjectURL(blob);
        link.setAttribute("href", url);
        link.setAttribute("download", `${currentDetailData.filename.replace(/\.[^/.]+$/, "")}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    });

    // Event Listeners
    if (selectBtn) selectBtn.addEventListener('click', () => fileInput.click());

    if (fileInput) {
        fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) handleUpload(e.target.files[0]);
        });
    }

    if (newBtn) newBtn.addEventListener('click', resetUI);
    if (downloadBtn) downloadBtn.addEventListener('click', downloadTranscript);
    if (downloadCsvBtn) downloadCsvBtn.addEventListener('click', downloadCSV);
    if (analyzeBtn) analyzeBtn.addEventListener('click', startAnalysis);

    if (refreshAutomationBtn) refreshAutomationBtn.addEventListener('click', refreshAutomationList);
    if (searchBtn) searchBtn.addEventListener('click', performSearch);
    if (searchInput) {
        searchInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') performSearch();
        });
    }

    // Event Delegation for dynamic items
    if (automationList) {
        automationList.addEventListener('click', (e) => {
            const item = e.target.closest('.automation-item');
            if (item && item.dataset.filename) {
                window.openDetail(item.dataset.filename);
            }
        });
    }

    if (searchResults) {
        searchResults.addEventListener('click', (e) => {
            const item = e.target.closest('.result-item-preview');
            if (item && item.dataset.filename) {
                window.openDetail(item.dataset.filename);
            }
        });
    }

    // Initial load
    checkAuth();

    // Poll every 30 seconds
    setInterval(() => {
        const dashboardTab = document.getElementById('dashboard-tab');
        const repoTab = document.getElementById('repository-tab');
        const token = localStorage.getItem('token');

        if (token) {
            if (dashboardTab && dashboardTab.classList.contains('active')) loadDashboard();
            if (repoTab && repoTab.classList.contains('active')) refreshAutomationList();
        }
    }, 30000);
});
