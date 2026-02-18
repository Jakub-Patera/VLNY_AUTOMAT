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

            // Refresh data on tab switch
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

    // Status Steps
    const stepUpload = document.getElementById('step-upload');
    const stepTranscribe = document.getElementById('step-transcribe');
    const stepAnalyze = document.getElementById('step-analyze');

    // Results
    const chaptersList = document.getElementById('chapters-list');
    const keywordsList = document.getElementById('keywords-list');
    const transcriptText = document.getElementById('transcript-text');

    const downloadBtn = document.getElementById('download-btn');
    const analyzeBtn = document.getElementById('analyze-btn');
    const downloadCsvBtn = document.getElementById('download-csv-btn');
    const showNameInput = document.getElementById('show-name');
    const newBtn = document.getElementById('new-btn'); // Added new button

    const automationList = document.getElementById('automation-list');
    const refreshAutomationBtn = document.getElementById('refresh-automation-btn');

    const keywordsCloud = document.getElementById('keywords-cloud');
    const searchInput = document.getElementById('search-input');
    const searchBtn = document.getElementById('search-btn');
    const searchResults = document.getElementById('search-results');

    let currentTranscript = null;
    let currentFullText = "";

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
            // Initial load after auth
            loadDashboard();
            refreshAutomationList();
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

            // Clear form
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

        const headers = options.headers || {};
        // Ensure headers uses Authorization
        const authHeaders = {
            ...headers,
            'Authorization': `Bearer ${token}`
        };
        options.headers = authHeaders;

        const response = await fetch(url, options);

        if (response.status === 401) {
            logout();
            throw new Error('Unauthorized');
        }

        return response;
    }

    if (loginForm) loginForm.addEventListener('submit', handleLogin);
    if (logoutBtn) logoutBtn.addEventListener('click', logout);
    // --- END AUTH LOGIC ---

    // Handle selection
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

    // Drag and drop
    if (dropZone) {
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.style.borderColor = 'var(--primary)';
            dropZone.style.background = 'rgba(139, 92, 246, 0.05)';
        });

        dropZone.addEventListener('dragleave', (e) => {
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
        statusText.innerText = `Přepisuji ${file.name}...`;

        const formData = new FormData();
        formData.append('file', file);
        showNameInput.value = file.name.replace(/\.[^/.]+$/, ""); // Pre-fill with filename without extension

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

        // Try to parse if it's our JSON format, otherwise treat as plain text lines
        try {
            const data = JSON.parse(text);
            if (data.transcript) {
                currentTranscript = data.transcript;
                currentFullText = data.full_text || "";
            } else {
                throw new Error("Not our JSON");
            }
        } catch (e) {
            // Treat as plain text, split by lines if possible or just one big block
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

        // Reset analysis state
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

        let csvContent = "data:text/csv;charset=utf-8," + "\uFEFF"; // BOM for Excel

        rows.forEach(row => {
            const escapedRow = row.map(text => {
                const escaped = String(text).replace(/"/g, '""');
                return `"${escaped}"`;
            }).join(';'); // Using semicolon for Czech Excel compatibility
            csvContent += escapedRow + "\r\n";
        });

        const encodedUri = encodeURI(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);

        const now = new Date();
        const dateStr = now.toISOString().split('T')[0];
        const fileName = `export_${showName.replace(/[^a-z0-9]/gi, '_').toLowerCase()}_${dateStr}.csv`;

        link.setAttribute("download", fileName);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    function renderAnalysis(data) {
        currentChapters = data.chapters || [];
        currentKeywords = data.keywords || [];
        analyzeBtn.innerText = "Hotovo";

        chaptersContainer.innerHTML = data.chapters.map(chapter => `
            <div class="chapter-item">
                <span class="chapter-title">${chapter.title}</span>
                <span class="timestamp">${formatTime(chapter.start_time)}</span>
            </div>
        `).join('') || '<p>Žádné kapitoly.</p>';

        keywordsContainer.innerHTML = data.keywords.map(word => `
            <span class="tag">${word}</span>
        `).join('') || '<p>Žádná klíčová slova.</p>';
    }

    function downloadTranscript() {
        if (!currentTranscript && !currentFullText) {
            alert("Není co stahovat.");
            return;
        }

        const content = currentFullText || currentTranscript.map(l => `[${formatTime(l.start)}] ${l.text}`).join('\n');

        // Using encodeURIComponent with Data URI for better compatibility with small text files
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

    function formatTime(seconds) {
        const h = Math.floor(seconds / 3600);
        const m = Math.floor((seconds % 3600) / 60);
        const s = Math.floor(seconds % 60);

        const mm = String(m).padStart(2, '0');
        const ss = String(s).padStart(2, '0');

        if (h > 0) {
            return `${h}:${mm}:${ss}`;
        }
        return `${mm}:${ss}`;
    }

    // Dashboard Logic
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

    // Keyword Cloud Click Handler
    if (keywordsCloud) {
        keywordsCloud.addEventListener('click', (e) => {
            const tag = e.target.closest('.keyword-tag');
            if (tag && tag.dataset.keyword) {
                searchInput.value = tag.dataset.keyword;
                performSearch();
                // Scroll to results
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
                    <h4>${r.filename}</h4>
                    <div class="result-meta">${r.podcast} | ${r.episode}</div>
                    <div class="result-snippet">"...${r.preview}..."</div>
                </div>
            `).join('');
        } catch (e) {
            console.error(e);
            searchResults.innerHTML = '<p>Chyba vyhledávání.</p>';
        }
    }

    async function refreshAutomationList() {
        try {
            const response = await authenticatedFetch('/automation/list');
            if (!response.ok) throw new Error("Nelze načíst historii");
            const data = await response.json();

            if (data.length === 0) {
                automationList.innerHTML = '<p class="placeholder-text">Zatím žádná automaticky zpracovaná videa.</p>';
                return;
            }

            automationList.innerHTML = data.files.map(item => `
                <div class="automation-item" data-filename="${item.name.replace(/"/g, '&quot;')}" style="cursor: pointer;">
                    <div class="automation-info">
                        <span class="automation-title">${item.name}</span>
                        <span class="automation-meta">${item.podcast || "-"} | ${item.episode || "-"}</span>
                    </div>
                    <span class="timestamp small">${new Date(item.processed_at).toLocaleString('cs-CZ')}</span>
                </div>
            `).join('');
        } catch (error) {
            console.error(error);
        }
    }

    function resetUI() {
        // Reset steps
        [stepUpload, stepTranscribe, stepAnalyze].forEach(s => {
            s.className = 'step pending';
        });

        statusSection.classList.add('hidden');
        resultSection.classList.add('hidden');
        uploadSection.classList.remove('hidden');

        fileInput.value = '';
        currentTranscript = null;
        currentFullText = "";
        showNameInput.value = "";
    }

    // Modal Logic
    const modal = document.getElementById('detail-modal');
    const closeModalBtn = document.querySelector('.close-modal');
    let currentDetailData = null;

    window.openDetail = async function (filename) {
        console.log('Opening detail window for:', filename);
        modal.classList.add('visible'); // Use add visible
        modal.classList.remove('hidden'); // Legacy support

        document.querySelector('.modal-body').scrollTop = 0;

        // Reset/Loading state
        document.getElementById('modal-title').innerText = "Načítám...";

        try {
            console.log('Fetching detail...');
            const response = await authenticatedFetch(`/automation/detail?filename=${encodeURIComponent(filename)}`);
            if (!response.ok) throw new Error("Nelze načíst detail");

            const data = await response.json();
            console.log('Detail data received:', data);
            currentDetailData = data;

            // Populate Modal
            document.getElementById('modal-title').innerText = data.episode || data.filename;
            document.getElementById('modal-podcast').innerText = data.podcast || "-";
            document.getElementById('modal-episode').innerText = data.episode || "-";
            document.getElementById('modal-filename').innerText = data.filename;

            // Summary
            const summaryDiv = document.getElementById('modal-summary');
            if (data.analysis?.summary) {
                summaryDiv.innerHTML = `<p>${data.analysis.summary}</p>`;
            } else {
                summaryDiv.innerHTML = "<p><em>Shrnutí není k dispozici.</em></p>";
            }

            // Highlights
            const highlightsDiv = document.getElementById('modal-highlights');
            const highlights = data.analysis?.highlights || [];
            if (highlights.length > 0) {
                highlightsDiv.innerHTML = highlights.map(h => `
                    <div class="highlight-card">
                        <h5>${h.title}</h5>
                        <p>${h.perex}</p>
                    </div>
                `).join('');
            } else {
                highlightsDiv.innerHTML = "<p class='full-width'><em>Žádné hlavní myšlenky.</em></p>";
            }

            // Chapters
            const chaptersDiv = document.getElementById('modal-chapters');
            const chapters = data.analysis?.chapters || [];
            if (chapters.length > 0) {
                chaptersDiv.innerHTML = chapters.map(c =>
                    `<div class="chapter-item">
                        <span class="timestamp">${c.time}</span> ${c.title}
                    </div>`
                ).join('');
            } else {
                chaptersDiv.innerHTML = "<p>Žádné kapitoly.</p>";
            }

            // Keywords
            const keywordsDiv = document.getElementById('modal-keywords');
            const keywords = data.analysis?.keywords || [];
            if (keywords.length > 0) {
                keywordsDiv.innerHTML = keywords.map(k => `<span class="tag">${k}</span>`).join('');
            } else {
                keywordsDiv.innerHTML = "<p>Žádná klíčová slova.</p>";
            }

            // Transcript
            const transcriptDiv = document.getElementById('modal-transcript');
            if (data.transcript && data.transcript.length > 0) {
                transcriptDiv.innerHTML = data.transcript.map(t =>
                    `<p><span class="timestamp">[${formatTime(t.start)}]</span> ${t.text}</p>`
                ).join('');
            } else {
                transcriptDiv.innerHTML = "<p>Přepis není k dispozici.</p>";
            }

        } catch (error) {
            console.error(error);
            alert("Chyba při načítání detailu: " + error.message);
            closeModal();
        }
    };

    function closeModal() {
        console.log('Closing modal');
        modal.classList.remove('visible');
        modal.classList.add('hidden');
        currentDetailData = null;
    }

    closeModalBtn.addEventListener('click', closeModal);

    // Close on outside click
    window.addEventListener('click', (e) => {
        if (e.target === modal) closeModal();
    });

    // Modal Downloads
    document.getElementById('modal-download-txt').addEventListener('click', () => {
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

    document.getElementById('modal-download-csv').addEventListener('click', () => {
        if (!currentDetailData) return;

        const showName = currentDetailData.podcast || "Podcast";
        const dateStr = new Date().toLocaleDateString('cs-CZ');
        const transcription = currentDetailData.transcript.map(l => `[${formatTime(l.start)}] ${l.text}`).join(' '); // One line for CSV usually better or separated? Keeping consistent with previous logic
        const chapters = (currentDetailData.analysis?.chapters || []).map(c => `${c.time} ${c.title}`).join(' | ');
        const keywords = (currentDetailData.analysis?.keywords || []).join(', ');

        const header = ["Datum", "Název pořadu", "Přepis", "Kapitoly", "Klíčová slova"];
        const row = [dateStr, showName, transcription, chapters, keywords];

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

    // Drag & Drop
    if (dropZone) {
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.style.borderColor = 'var(--primary-color)';
        });

        dropZone.addEventListener('dragleave', (e) => {
            e.preventDefault();
            dropZone.style.borderColor = 'var(--glass-border)';
        });

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.style.borderColor = 'var(--glass-border)';
            if (e.dataTransfer.files.length > 0) handleUpload(e.dataTransfer.files[0]);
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
            console.log('Clicked on automation list', e.target);
            const item = e.target.closest('.automation-item');
            console.log('Closest item:', item);
            if (item && item.dataset.filename) {
                console.log('Opening detail for:', item.dataset.filename);
                window.openDetail(item.dataset.filename);
            } else {
                console.log('No filename found on item');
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
        // Refresh only if tab is active to save resources AND we are logged in
        const dashboardTab = document.getElementById('dashboard-tab');
        const repoTab = document.getElementById('repository-tab');
        const token = localStorage.getItem('token');

        if (token) {
            if (dashboardTab && dashboardTab.classList.contains('active')) loadDashboard();
            if (repoTab && repoTab.classList.contains('active')) refreshAutomationList();
        }
    }, 30000);
});
