// CareerLense 2.0 Global Client-Side Module
window.CareerLense = (function() {
    'use strict';

    // Automatic CSRF token injection for same-origin mutating fetch calls
    const originalFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
        const opts = Object.assign({}, init);
        const method = (opts.method || 'GET').toUpperCase();
        const urlStr = typeof input === 'string' ? input : (input && input.url) || '';
        const isSameOrigin = !urlStr.startsWith('http') || urlStr.startsWith(window.location.origin);
        if (isSameOrigin && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
            const csrfMeta = document.querySelector('meta[name="csrf-token"]');
            if (csrfMeta && csrfMeta.content) {
                opts.headers = new Headers(opts.headers || {});
                if (!opts.headers.has('X-CSRF-Token')) {
                    opts.headers.set('X-CSRF-Token', csrfMeta.content);
                }
            }
        }
        return originalFetch(input, opts);
    };

    const state = {
        theme: localStorage.getItem('careerlense_theme') || 'system',
        currentResume: null,
        user: null,
        isAiDrawerOpen: false,
        isPaletteOpen: false,
    };

    const COMMAND_ITEMS = [
        { title: 'Dashboard', subtitle: 'Personalized career overview & metrics', url: '/dashboard', icon: 'layout-dashboard', keywords: 'home workspace stats' },
        { title: 'Explore Jobs', subtitle: 'Semantic job search & compatibility scores', url: '/jobs', icon: 'briefcase', keywords: 'jobs search remote software ai' },
        { title: 'Internships', subtitle: 'Paid, remote & campus internship listings', url: '/internships', icon: 'graduation-cap', keywords: 'internships stipend fresher' },
        { title: 'AI Auto Apply & Autopilot', subtitle: 'Configure Manual, Smart Apply & Autopilot', url: '/auto-apply', icon: 'zap', keywords: 'autopilot auto apply automation' },
        { title: 'Application Tracker', subtitle: 'Kanban board, table & calendar tracker', url: '/applications', icon: 'kanban', keywords: 'tracker kanban applied interview' },
        { title: 'AI Career Agent', subtitle: 'Conversational career assistant with tools', url: '/agent', icon: 'sparkles', keywords: 'agent chat assistant ai' },
        { title: 'Smart Profile & Career Twin', subtitle: 'Edit confirmed experience, skills & goals', url: '/profile', icon: 'user-check', keywords: 'profile twin onboarding' },
        { title: 'Resume Builder', subtitle: 'Live A4 preview, PDF & DOCX export', url: '/resume-builder', icon: 'file-plus', keywords: 'builder templates pdf docx' },
        { title: 'Resume Analyzer', subtitle: 'Upload PDF, DOCX, TXT, PNG/JPG for scoring', url: '/resume-analyzer', icon: 'scan-line', keywords: 'analyzer parse upload' },
        { title: 'ATS Resume Checker', subtitle: 'Test ATS readability & keyword alignment', url: '/ats-resume-checker', icon: 'file-check-2', keywords: 'ats readability checker' },
        { title: 'AI Resume Tailor', subtitle: 'Tailor resume truthfully for a target JD', url: '/resume-tailor', icon: 'sliders', keywords: 'tailor customize job description' },
        { title: 'Job Description Matcher', subtitle: 'Compare resume against job requirements', url: '/job-matcher', icon: 'crosshair', keywords: 'matcher skill gap' },
        { title: 'Cover Letter & Writing Tools', subtitle: 'Cover letters, recruiter emails, Hindi/Hinglish', url: '/cover-letter-generator', icon: 'pen-tool', keywords: 'cover letter email outreach' },
        { title: 'AI Interview Coach', subtitle: 'Text, voice & coding mock interviews', url: '/interview-coach', icon: 'mic', keywords: 'interview mock coach voice' },
        { title: 'Career Academy & Coding Practice', subtitle: '19 CS modules, daily code & aptitude tests', url: '/academy', icon: 'book-open', keywords: 'academy dsa python coding aptitude' },
        { title: 'Skill Gap & Career Roadmap', subtitle: '30-day to 1-year career roadmap builder', url: '/career-roadmap', icon: 'map', keywords: 'roadmap skill gap learning' },
        { title: 'GitHub Profile Analyzer', subtitle: 'Inspect repos, READMEs & resume bullets', url: '/github-analyzer', icon: 'git-branch', keywords: 'github repositories portfolio' },
        { title: 'Portfolio Website Builder', subtitle: 'Publish a responsive personal portfolio', url: '/portfolio-builder', icon: 'globe', keywords: 'portfolio website' },
        { title: '26 Free Career & Salary Tools', subtitle: 'CTC in-hand, CGPA %, hike, offer compare', url: '/tools', icon: 'wrench', keywords: 'tools calculator salary cgpa' },
        { title: 'Company Research', subtitle: 'Company profiles & interview prep topics', url: '/companies', icon: 'building-2', keywords: 'company research hiring' },
        { title: 'CareerLense Hire (Employers)', subtitle: 'Post jobs & manage applicant pipelines', url: '/employer', icon: 'building', keywords: 'employer recruiter portal' },
        { title: 'CareerLense Campus (Colleges)', subtitle: 'TPO portal, placement drives & exports', url: '/campus', icon: 'school', keywords: 'college tpo campus placement' },
        { title: 'Pricing & Subscriptions', subtitle: 'Free ₹0, Pro ₹199/mo, Elite ₹499/mo', url: '/pricing', icon: 'credit-card', keywords: 'pricing pro elite razorpay' },
        { title: 'Toggle Light / Dark Mode', subtitle: 'Switch interface theme immediately', action: () => toggleTheme(), icon: 'moon', keywords: 'theme dark light' },
    ];

    function init() {
        initTheme();
        initNavigation();
        initAiDrawer();
        initCommandPalette();
        initWorkspaceSidebar();
        registerServiceWorker();
        checkUserSession();
        checkCurrentResume();
    }

    function registerServiceWorker() {
        if ('serviceWorker' in navigator) {
            navigator.serviceWorker.register('/sw.js').catch(() => {});
        }
    }

    function initTheme() {
        const toggleBtn = document.getElementById('themeToggleBtn');
        if (toggleBtn) toggleBtn.addEventListener('click', toggleTheme);
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
            if (state.theme === 'system') applyTheme('system');
        });
    }

    function applyTheme(theme) {
        state.theme = theme;
        localStorage.setItem('careerlense_theme', theme);
        const systemDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        if (theme === 'dark' || (theme === 'system' && systemDark)) {
            document.documentElement.classList.add('dark');
        } else {
            document.documentElement.classList.remove('dark');
        }
    }

    function toggleTheme() {
        const currentIsDark = document.documentElement.classList.contains('dark');
        applyTheme(currentIsDark ? 'light' : 'dark');
        showToast(`Switched to ${currentIsDark ? 'Light' : 'Dark'} mode`, 'info');
    }

    function initNavigation() {
        const mobileMenuBtn = document.getElementById('mobileMenuBtn');
        const mobileMenu = document.getElementById('mobileMenu');
        if (mobileMenuBtn && mobileMenu) {
            mobileMenuBtn.addEventListener('click', () => {
                const expanded = mobileMenuBtn.getAttribute('aria-expanded') === 'true';
                mobileMenuBtn.setAttribute('aria-expanded', String(!expanded));
                mobileMenu.classList.toggle('hidden');
            });
        }

        const toolsBtn = document.getElementById('aiToolsDropdownBtn');
        const toolsMenu = document.getElementById('aiToolsDropdownMenu');
        if (toolsBtn && toolsMenu) {
            toolsBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                toolsMenu.classList.toggle('hidden');
            });
            document.addEventListener('click', (e) => {
                if (!toolsBtn.contains(e.target) && !toolsMenu.contains(e.target)) {
                    toolsMenu.classList.add('hidden');
                }
            });
        }

        const userMenuBtn = document.getElementById('userMenuBtn');
        const userDropdown = document.getElementById('userDropdown');
        if (userMenuBtn && userDropdown) {
            userMenuBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                userDropdown.classList.toggle('hidden');
            });
            document.addEventListener('click', (e) => {
                if (!userMenuBtn.contains(e.target) && !userDropdown.contains(e.target)) {
                    userDropdown.classList.add('hidden');
                }
            });
        }
    }

    function initWorkspaceSidebar() {
        const sidebar = document.getElementById('workspaceSidebar');
        const backdrop = document.getElementById('workspaceSidebarBackdrop');
        const collapseBtn = document.getElementById('sidebarCollapseBtn');
        const mobileSidebarBtn = document.getElementById('mobileSidebarOpenBtn');
        const mobileCloseBtn = document.getElementById('mobileSidebarCloseBtn');
        if (!sidebar) return;

        function setDesktopCollapsed(collapsed) {
            sidebar.classList.toggle('collapsed', collapsed);
            sidebar.classList.toggle('w-64', !collapsed);
            sidebar.classList.toggle('w-16', collapsed);
            sidebar.querySelectorAll('.sidebar-label, .sidebar-group-title').forEach(el => {
                el.classList.toggle('hidden', collapsed);
            });
            localStorage.setItem('careerlense_sidebar_collapsed', String(collapsed));
        }

        function openMobileSidebar() {
            sidebar.classList.remove('hidden', 'collapsed', 'w-16');
            sidebar.classList.add('fixed', 'inset-y-0', 'left-0', 'z-50', 'flex', 'w-64', 'shadow-2xl');
            sidebar.querySelectorAll('.sidebar-label, .sidebar-group-title').forEach(el => el.classList.remove('hidden'));
            backdrop?.classList.remove('hidden');
        }

        function closeMobileSidebar() {
            sidebar.classList.add('hidden');
            sidebar.classList.remove('fixed', 'inset-y-0', 'left-0', 'z-50', 'flex', 'shadow-2xl');
            backdrop?.classList.add('hidden');
        }

        if (window.innerWidth >= 1024 && localStorage.getItem('careerlense_sidebar_collapsed') === 'true') {
            setDesktopCollapsed(true);
        }

        collapseBtn?.addEventListener('click', () => {
            if (window.innerWidth < 1024) {
                closeMobileSidebar();
            } else {
                setDesktopCollapsed(!sidebar.classList.contains('collapsed'));
            }
        });
        mobileSidebarBtn?.addEventListener('click', openMobileSidebar);
        mobileCloseBtn?.addEventListener('click', closeMobileSidebar);
        backdrop?.addEventListener('click', closeMobileSidebar);
    }

    // Global Command Palette (Ctrl+K / Cmd+K)
    function initCommandPalette() {
        const modal = document.getElementById('commandPaletteModal');
        const input = document.getElementById('commandPaletteInput');
        const list = document.getElementById('commandPaletteList');
        const openBtn = document.getElementById('commandPaletteOpenBtn');
        const closeBtn = document.getElementById('commandPaletteCloseBtn');
        if (!modal || !input || !list) return;

        let activeIndex = 0;
        let filtered = COMMAND_ITEMS.slice();

        function renderList() {
            list.innerHTML = '';
            if (filtered.length === 0) {
                list.innerHTML = '<div class="p-6 text-center text-xs text-slate-400">No matching commands or pages found.</div>';
                return;
            }
            filtered.slice(0, 10).forEach((item, idx) => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = `w-full text-left px-3.5 py-2.5 rounded-xl flex items-center justify-between gap-3 text-xs transition-colors ${idx === activeIndex ? 'bg-brand-50 dark:bg-brand-950/70 text-brand-700 dark:text-brand-300' : 'hover:bg-slate-100 dark:hover:bg-slate-800/80 text-slate-700 dark:text-slate-200'}`;
                btn.innerHTML = `
                    <div class="flex items-center gap-3 min-w-0">
                        <div class="w-8 h-8 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center shrink-0">
                            <i data-lucide="${item.icon}" class="w-4 h-4 text-brand-600 dark:text-brand-400"></i>
                        </div>
                        <div class="truncate">
                            <div class="font-semibold truncate">${escapeHtml(item.title)}</div>
                            <div class="text-[11px] text-slate-400 truncate">${escapeHtml(item.subtitle)}</div>
                        </div>
                    </div>
                    <span class="text-[10px] font-mono text-slate-400 shrink-0">${item.url ? item.url : 'Action'}</span>
                `;
                btn.addEventListener('click', () => executeItem(item));
                list.appendChild(btn);
            });
            if (window.lucide) window.lucide.createIcons();
        }

        function executeItem(item) {
            closePalette();
            if (item.action) {
                item.action();
            } else if (item.url) {
                window.location.href = item.url;
            }
        }

        function openPalette() {
            modal.classList.remove('hidden');
            state.isPaletteOpen = true;
            input.value = '';
            filtered = COMMAND_ITEMS.slice();
            activeIndex = 0;
            renderList();
            setTimeout(() => input.focus(), 30);
        }

        function closePalette() {
            modal.classList.add('hidden');
            state.isPaletteOpen = false;
        }

        openBtn?.addEventListener('click', openPalette);
        closeBtn?.addEventListener('click', closePalette);
        modal.addEventListener('click', (e) => {
            if (e.target === modal) closePalette();
        });

        input.addEventListener('input', () => {
            const q = input.value.trim().toLowerCase();
            filtered = !q ? COMMAND_ITEMS.slice() : COMMAND_ITEMS.filter(item =>
                `${item.title} ${item.subtitle} ${item.keywords}`.toLowerCase().includes(q)
            );
            activeIndex = 0;
            renderList();
        });

        document.addEventListener('keydown', (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
                e.preventDefault();
                state.isPaletteOpen ? closePalette() : openPalette();
                return;
            }
            if (!state.isPaletteOpen) return;
            if (e.key === 'Escape') {
                closePalette();
            } else if (e.key === 'ArrowDown') {
                e.preventDefault();
                activeIndex = Math.min(Math.min(9, filtered.length - 1), activeIndex + 1);
                renderList();
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                activeIndex = Math.max(0, activeIndex - 1);
                renderList();
            } else if (e.key === 'Enter' && filtered[activeIndex]) {
                e.preventDefault();
                executeItem(filtered[activeIndex]);
            }
        });
    }

    // CareerLense AI Assistant Drawer
    function initAiDrawer() {
        const toggleBtn = document.getElementById('aiAssistantToggleBtn');
        const closeBtn = document.getElementById('closeAiDrawerBtn');
        const drawer = document.getElementById('aiDrawer');
        const backdrop = document.getElementById('aiDrawerBackdrop');
        const chatForm = document.getElementById('aiChatForm');

        function openDrawer() {
            drawer?.classList.remove('translate-x-full');
            backdrop?.classList.remove('hidden');
            state.isAiDrawerOpen = true;
            document.getElementById('aiChatInput')?.focus();
        }

        function closeDrawer() {
            drawer?.classList.add('translate-x-full');
            backdrop?.classList.add('hidden');
            state.isAiDrawerOpen = false;
        }

        toggleBtn?.addEventListener('click', openDrawer);
        closeBtn?.addEventListener('click', closeDrawer);
        backdrop?.addEventListener('click', closeDrawer);

        let drawerInFlight = false;
        chatForm?.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (drawerInFlight) return;
            const input = document.getElementById('aiChatInput');
            const message = input.value.trim();
            if (!message) return;

            drawerInFlight = true;
            input.value = '';
            appendChatMessage('user', message);
            const typingId = appendTypingIndicator();

            try {
                const res = await fetch('/api/ai/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ message })
                });
                const data = await res.json();
                removeMessage(typingId);
                if (data.success) {
                    appendChatMessage('bot', data.reply, data.cards || []);
                } else {
                    appendChatMessage('bot', data.error || 'Sorry, I encountered an error answering that.');
                }
            } catch (err) {
                removeMessage(typingId);
                appendChatMessage('bot', 'Network error. Please try again.');
            } finally {
                drawerInFlight = false;
            }
        });
    }

    function formatReplyHtml(text) {
        return escapeHtml(text || '')
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/\*(.*?)\*/g, '<em>$1</em>')
            .replace(/`([^`]+)`/g, '<code class="px-1 py-0.5 rounded bg-slate-200 dark:bg-slate-700 font-mono text-[11px]">$1</code>')
            .replace(/\n/g, '<br>');
    }

    function appendChatMessage(sender, text, cards = []) {
        const container = document.getElementById('aiChatMessages');
        if (!container) return;

        const isUser = sender === 'user';
        const msgDiv = document.createElement('div');
        msgDiv.className = `flex gap-2.5 ${isUser ? 'justify-end' : ''}`;

        const bubbleClass = isUser
            ? 'bg-brand-600 text-white rounded-2xl rounded-tr-sm ml-auto max-w-[85%] p-3'
            : 'bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 rounded-2xl rounded-tl-sm max-w-[88%] p-3';

        const formatted = formatReplyHtml(text);

        let cardsHtml = '';
        if (cards && cards.length) {
            cardsHtml = '<div class="mt-2 space-y-1.5">';
            cards.forEach(c => {
                cardsHtml += `<div class="p-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-[11px]"><div class="font-bold text-brand-600 dark:text-brand-400">${escapeHtml(c.title || 'Result')}</div>`;
                if (c.url) cardsHtml += `<a href="${escapeHtml(c.url)}" class="underline text-brand-600">Open &rarr;</a>`;
                if (c.items && Array.isArray(c.items)) {
                    c.items.slice(0, 3).forEach(it => {
                        const label = typeof it === 'string' ? it : `${it.title || it.job_title || ''} ${it.company ? '@ ' + it.company : ''}`;
                        cardsHtml += `<div class="truncate">• ${escapeHtml(label)}</div>`;
                    });
                }
                cardsHtml += '</div>';
            });
            cardsHtml += '</div>';
        }

        msgDiv.innerHTML = isUser ? `<div class="${bubbleClass} leading-relaxed">${formatted}</div>` : `
            <div class="w-7 h-7 rounded-lg bg-brand-600/10 text-brand-600 dark:text-brand-400 flex items-center justify-center shrink-0">
                <i data-lucide="bot" class="w-4 h-4"></i>
            </div>
            <div class="${bubbleClass} leading-relaxed">${formatted}${cardsHtml}</div>
        `;

        container.appendChild(msgDiv);
        container.scrollTop = container.scrollHeight;
        if (window.lucide) window.lucide.createIcons();
    }

    function appendTypingIndicator() {
        const container = document.getElementById('aiChatMessages');
        const id = 'typing_' + Date.now();
        const div = document.createElement('div');
        div.id = id;
        div.className = 'flex gap-2.5';
        div.innerHTML = `
            <div class="w-7 h-7 rounded-lg bg-brand-600/10 text-brand-600 dark:text-brand-400 flex items-center justify-center shrink-0">
                <i data-lucide="bot" class="w-4 h-4"></i>
            </div>
            <div class="bg-slate-100 dark:bg-slate-800 text-slate-500 rounded-2xl rounded-tl-sm p-3 flex items-center gap-1.5 text-xs">
                <span class="w-2 h-2 rounded-full bg-brand-500 animate-bounce"></span>
                <span class="w-2 h-2 rounded-full bg-brand-500 animate-bounce [animation-delay:0.2s]"></span>
                <span class="w-2 h-2 rounded-full bg-brand-500 animate-bounce [animation-delay:0.4s]"></span>
            </div>
        `;
        container.appendChild(div);
        container.scrollTop = container.scrollHeight;
        if (window.lucide) window.lucide.createIcons();
        return id;
    }

    function removeMessage(id) {
        document.getElementById(id)?.remove();
    }

    function sendPresetPrompt(promptText) {
        const input = document.getElementById('aiChatInput');
        if (input) {
            input.value = promptText;
            document.getElementById('aiChatForm')?.dispatchEvent(new Event('submit'));
        }
    }

    function showToast(message, type = 'info', duration = 3500) {
        const container = document.getElementById('toastContainer');
        if (!container) return;

        const toast = document.createElement('div');
        toast.className = 'pointer-events-auto flex items-center gap-3 p-3.5 rounded-xl shadow-xl border text-xs font-medium transition-all transform duration-300 translate-y-2 opacity-0';
        const typeStyles = {
            success: 'bg-white dark:bg-slate-900 border-emerald-500/30 text-emerald-900 dark:text-emerald-300',
            error: 'bg-white dark:bg-slate-900 border-rose-500/30 text-rose-900 dark:text-rose-300',
            warning: 'bg-white dark:bg-slate-900 border-amber-500/30 text-amber-900 dark:text-amber-300',
            info: 'bg-white dark:bg-slate-900 border-brand-500/30 text-slate-800 dark:text-slate-200',
        };
        const icons = {
            success: '<i data-lucide="check-circle-2" class="w-4 h-4 text-emerald-500 shrink-0"></i>',
            error: '<i data-lucide="alert-circle" class="w-4 h-4 text-rose-500 shrink-0"></i>',
            warning: '<i data-lucide="alert-triangle" class="w-4 h-4 text-amber-500 shrink-0"></i>',
            info: '<i data-lucide="info" class="w-4 h-4 text-brand-500 shrink-0"></i>',
        };
        toast.className += ` ${typeStyles[type] || typeStyles.info}`;
        toast.innerHTML = `
            ${icons[type] || icons.info}
            <span class="flex-grow">${escapeHtml(message)}</span>
            <button onclick="this.parentElement.remove()" class="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200" aria-label="Dismiss notification">
                <i data-lucide="x" class="w-3.5 h-3.5"></i>
            </button>
        `;
        container.appendChild(toast);
        if (window.lucide) window.lucide.createIcons();
        requestAnimationFrame(() => toast.classList.remove('translate-y-2', 'opacity-0'));
        setTimeout(() => {
            toast.classList.add('opacity-0', 'translate-y-2');
            setTimeout(() => toast.remove(), 300);
        }, duration);
    }

    async function checkUserSession() {
        try {
            const res = await fetch('/api/auth/me');
            const data = await res.json();
            const label = document.getElementById('sessionUserLabel');
            const authLinks = document.getElementById('authLinks');
            const guestCtas = document.getElementById('headerGuestCtas');
            const userCta = document.getElementById('headerDashboardCta');
            const mobileGuestCtas = document.getElementById('mobileGuestCtas');
            const mobileDashboardCta = document.getElementById('mobileDashboardCta');

            if (data.authenticated && data.user) {
                state.user = data.user;
                if (label) label.textContent = `${data.user.name} (${data.user.plan_tier || 'free'})`;
                if (guestCtas) { guestCtas.classList.add('hidden'); guestCtas.classList.remove('flex'); }
                if (userCta) { userCta.classList.remove('hidden'); userCta.classList.add('flex'); }
                if (mobileGuestCtas) { mobileGuestCtas.classList.add('hidden'); }
                if (mobileDashboardCta) { mobileDashboardCta.classList.remove('hidden'); }
                if (authLinks) {
                    authLinks.innerHTML = `
                        <a href="/dashboard" class="flex items-center gap-2 px-4 py-2 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-semibold">
                            <i data-lucide="layout-dashboard" class="w-4 h-4"></i> Career Dashboard
                        </a>
                        <a href="/profile" class="flex items-center gap-2 px-4 py-2 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs">
                            <i data-lucide="user-check" class="w-4 h-4"></i> Smart Profile
                        </a>
                        <button onclick="window.CareerLense.logout()" class="w-full text-left flex items-center gap-2 px-4 py-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs">
                            <i data-lucide="log-out" class="w-4 h-4"></i> Sign Out
                        </button>
                    `;
                    if (window.lucide) window.lucide.createIcons();
                }
            } else {
                if (guestCtas) { guestCtas.classList.remove('hidden'); guestCtas.classList.add('flex'); }
                if (userCta) { userCta.classList.add('hidden'); userCta.classList.remove('flex'); }
                if (mobileGuestCtas) { mobileGuestCtas.classList.remove('hidden'); }
                if (mobileDashboardCta) { mobileDashboardCta.classList.add('hidden'); }
            }
        } catch (e) {}
    }

    async function checkCurrentResume() {
        try {
            const res = await fetch('/api/resume/current');
            const data = await res.json();
            if (data.resume) state.currentResume = data.resume;
        } catch (e) {}
    }

    async function clearSession() {
        if (!confirm('Clear your current session and delete temporary uploaded resume files?')) return;
        try {
            await fetch('/api/resume/clear-session', { method: 'POST' });
            state.currentResume = null;
            showToast('Session and temporary files cleared.', 'success');
            setTimeout(() => { window.location.href = '/'; }, 700);
        } catch (e) {
            showToast('Failed to clear session.', 'error');
        }
    }

    async function logout() {
        try {
            await fetch('/api/auth/logout', { method: 'POST' });
            showToast('Signed out successfully.', 'info');
            setTimeout(() => { window.location.reload(); }, 500);
        } catch (e) {}
    }

    function escapeHtml(text) {
        if (!text) return '';
        const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' };
        return String(text).replace(/[&<>"']/g, m => map[m]);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    return {
        showToast,
        clearSession,
        logout,
        sendPresetPrompt,
        toggleTheme,
        escapeHtml,
        formatReplyHtml,
        getState: () => state,
    };
})();
