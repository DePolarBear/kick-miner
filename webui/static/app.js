// Kick Drops Miner Web Client - Pure REST polling (no Socket.IO)
// Modeled after Twitch Drops Miner UI

// ==================== i18n ====================
const i18n = {
    zh: {
        'header.initializing': '初始化中...',
        'header.running': '● 运行中',
        'header.stopped': '● 已停止',
        'header.auto': '🤖 自动',
        'header.manual': '手动',
        'header.language': '语言:',
        'header.connected': '● 已连接',
        'tabs.main': '主页', 'tabs.inventory': '活动', 'tabs.settings': '设置', 'tabs.help': '帮助',
        'main.cookies.title': 'Cookie 状态',
        'main.cookies.valid': '✓ Cookies 有效',
        'main.cookies.invalid': '✗ 未找到 Cookies',
        'main.cookies.refresh': '刷新活动',
        'main.progress.title': '当前进度',
        'main.progress.no_drop': '暂无活跃的 Drop',
        'main.progress.manual_mode': '手动模式: 挖掘',
        'main.progress.return_auto': '返回自动模式',
        'main.progress.minutes': '{current} / {required} 分钟',
        'main.progress.remaining': '剩余时间: {time}',
        'main.console.title': '日志',
        'main.channels.title': '频道',
        'main.channels.no_channels': '暂无追踪的频道...',
        'main.channels.watching': '观看中',
        'main.channels.viewers': '观众',
        'main.wanted.title': '目标队列',
        'main.wanted.empty': '暂无目标 Drop...',
        'inv.filters.active': '进行中',
        'inv.filters.upcoming': '即将开始',
        'inv.filters.expired': '已过期',
        'inv.filters.finished': '已完成',
        'inv.filters.search': '输入分类名称搜索...',
        'inv.filters.clear': '清除筛选',
        'inv.empty': '暂无活动数据...',
        'inv.no_match': '没有匹配的活动',
        'inv.status.active': '进行中',
        'inv.status.upcoming': '即将开始',
        'inv.status.expired': '已过期',
        'inv.ends': '结束: {time}',
        'inv.starts': '开始: {time}',
        'inv.progress_unit': '{current} / {required} 分钟 ({pct}%)',
        'inv.claimed': '已领取',
        'inv.claim': '领取',
        'inv.claimed_of': '{claimed} / {total} 已领取',
        'inv.upcoming_info': '即将开始 · {count} 个奖励',
        'inv.expired_info': '已过期 · {unclaimed} / {total} 未领取',
        'inv.expired_all_claimed': '已过期 · {total} / {total} 已全部领取',
        'inv.not_completed': '未完成',
        'inv.claimed_not_completed': '{claimed} / {total} 已领取 · 未完成',
        'inv.unclaimed_not_completed': '{claimed} / {total} 未领取 · 未完成',
        'set.general.title': '通用',
        'set.general.dark_mode': '暗色模式',
        'set.general.proxy': '代理设置',
        'set.general.proxy_help': 'HTTP 代理地址 (例: http://192.168.1.1:7890)',
        'set.general.language': '语言',
        'set.general.auto_claim': '自动领取奖励',
        'set.games.title': '游戏优先级',
        'set.games.help': '按从上到下的顺序挖掘游戏。列表为空时挖掘所有游戏。',
        'set.games.placeholder': '游戏名称，例如 Rust',
        'set.games.add': '添加',
        'set.games.empty': '列表为空 - 挖掘所有游戏',
        'set.games.only': '仅列表中的游戏',
        'set.games.only_desc': '其他游戏永远不会被挖掘',
        'set.games.first': '先列表，再其他游戏',
        'set.games.first_desc': '列表中没有直播时挖掘其他游戏',
        'set.games.all': '所有游戏',
        'set.games.up': '上移', 'set.games.down': '下移', 'set.games.remove': '删除',
        'set.actions.title': '操作',
        'set.actions.start': '启动挖掘',
        'set.actions.stop': '停止挖掘',
        'set.actions.reload': '重新加载',
        'set.actions.save': '保存设置',
        'set.actions.saved': '✓ 已保存',
        'set.actions.test_proxy': '测试代理',
        'set.actions.testing': '测试中...',
        'set.actions.proxy_ok': '✓ 代理连接成功',
        'set.actions.proxy_fail': '✗ 代理连接失败',
        'help.about.title': '关于 Kick Miner',
        'help.about.text': '本应用自动挖掘 Kick 平台的限时 Drop 奖励，无需下载直播流数据。',
        'help.howto.title': '使用方法',
        'help.howto.step1': '将 Kick 的 session_token 放入 cookies.txt 文件',
        'help.howto.step2': '启动容器，挖掘器会自动开始运行',
        'help.howto.step3': '在「活动」标签页查看所有可用活动',
        'help.howto.step4': '在「设置」中配置挖矿策略和代理',
        'help.howto.step5': '在「主页」和「活动」标签页监控进度',
        'help.features.title': '功能特性',
        'help.features.f1': '智能优先级 - Team 掉宝优先，General 自动跟进',
        'help.features.f2': '支持 HTTP 代理',
        'help.features.f3': '同时跟踪多个频道',
        'help.features.f4': '自动频道切换',
        'help.features.f5': '实时进度追踪',
        'help.features.f6': '一键领取奖励',
        'help.notes.title': '注意事项',
        'help.notes.n1': '挖掘期间请勿在同一账号上观看直播',
        'help.notes.n2': '请妥善保管 cookies.txt 和 settings.json 文件',
    },
    en: {
        'header.initializing': 'Initializing...',
        'header.running': '● Running',
        'header.stopped': '● Stopped',
        'header.auto': '🤖 AUTO',
        'header.manual': 'Manual',
        'header.language': 'Language:',
        'header.connected': '● Connected',
        'tabs.main': 'Main', 'tabs.inventory': 'Inventory', 'tabs.settings': 'Settings', 'tabs.help': 'Help',
        'main.cookies.title': 'Cookie Status',
        'main.cookies.valid': '✓ Cookies Valid',
        'main.cookies.invalid': '✗ No Cookies',
        'main.cookies.refresh': 'Refresh Campaigns',
        'main.progress.title': 'Campaign Progress',
        'main.progress.no_drop': 'No active drop',
        'main.progress.manual_mode': 'Manual mode: Mining',
        'main.progress.return_auto': 'Return to Auto Mode',
        'main.progress.minutes': '{current} / {required} minutes',
        'main.progress.remaining': 'Time remaining: {time}',
        'main.console.title': 'Logs',
        'main.channels.title': 'Channels',
        'main.channels.no_channels': 'No channels tracked yet...',
        'main.channels.watching': 'WATCHING',
        'main.channels.viewers': 'viewers',
        'main.wanted.title': 'Wanted Drop Queue',
        'main.wanted.empty': 'No wanted drops queued...',
        'inv.filters.active': 'Active', 'inv.filters.upcoming': 'Upcoming', 'inv.filters.expired': 'Expired',
        'inv.filters.finished': 'Finished',
        'inv.filters.search': 'Type to search categories...', 'inv.filters.clear': 'Clear Filters',
        'inv.empty': 'No campaigns loaded yet...',
        'inv.no_match': 'No campaigns match filters.',
        'inv.status.active': 'Active', 'inv.status.upcoming': 'Upcoming', 'inv.status.expired': 'Expired',
        'inv.ends': 'Ends: {time}',
        'inv.starts': 'Starts: {time}',
        'inv.progress_unit': '{current} / {required} min ({pct}%)',
        'inv.claimed': 'Claimed', 'inv.claim': 'Claim',
        'inv.claimed_of': '{claimed} / {total} claimed',
        'inv.upcoming_info': 'Upcoming · {count} rewards',
        'inv.expired_info': 'Expired · {unclaimed} / {total} unclaimed',
        'inv.expired_all_claimed': 'Expired · {total} / {total} all claimed',
        'inv.not_completed': 'Not Completed',
        'inv.claimed_not_completed': '{claimed} / {total} claimed · Not Completed',
        'inv.unclaimed_not_completed': '{claimed} / {total} unclaimed · Not Completed',
        'set.general.title': 'General', 'set.general.dark_mode': 'Dark Mode',
        'set.general.proxy': 'Proxy Settings', 'set.general.proxy_help': 'HTTP proxy address (e.g. http://192.168.1.1:7890)',
        'set.general.language': 'Language',
        'set.general.auto_claim': 'Claim rewards automatically',
        'set.games.title': 'Game priority',
        'set.games.help': 'Games are farmed from top to bottom. Leave the list empty to farm every game.',
        'set.games.placeholder': 'Game name, e.g. Rust',
        'set.games.add': 'Add',
        'set.games.empty': 'List is empty - every game is farmed',
        'set.games.only': 'Only games in the list',
        'set.games.only_desc': 'Other games are never farmed',
        'set.games.first': 'List first, then any game',
        'set.games.first_desc': 'When nothing from the list is live, other games are farmed',
        'set.games.all': 'All games',
        'set.games.up': 'Move up', 'set.games.down': 'Move down', 'set.games.remove': 'Remove',
        'set.actions.title': 'Actions', 'set.actions.start': 'Start Mining', 'set.actions.stop': 'Stop Mining',
        'set.actions.reload': 'Reload', 'set.actions.save': 'Save Settings', 'set.actions.saved': '✓ Saved',
        'set.actions.test_proxy': 'Test Proxy', 'set.actions.testing': 'Testing...',
        'set.actions.proxy_ok': '✓ Proxy connection successful', 'set.actions.proxy_fail': '✗ Proxy connection failed',
        'help.about.title': 'About Kick Miner',
        'help.about.text': 'Automatically mines timed Kick drops without downloading stream data.',
        'help.howto.title': 'How to Use',
        'help.howto.step1': 'Place your Kick session_token in a cookies.txt file',
        'help.howto.step2': 'Start the container, the miner will auto-run',
        'help.howto.step3': 'View all available campaigns in the Inventory tab',
        'help.howto.step4': 'Set your game priority and proxy in Settings',
        'help.howto.step5': 'Monitor progress in Main and Inventory tabs',
        'help.features.title': 'Features',
        'help.features.f1': 'Smart priority - Team drops first, General auto-follows',
        'help.features.f2': 'HTTP proxy support',
        'help.features.f3': 'Track multiple channels simultaneously',
        'help.features.f4': 'Automatic channel switching',
        'help.features.f5': 'Real-time progress tracking',
        'help.features.f6': 'One-click reward claiming',
        'help.notes.title': 'Notes',
        'help.notes.n1': 'Do not watch streams on the same account while mining',
        'help.notes.n2': 'Keep your cookies.txt and settings.json files secure',
    }
};

const state = { lang: 'en', dark_mode: true, proxy: '', priority_games: [], priority_mode: 'only', campaigns: {}, lastLogCount: 0 };
const t = (key, r = {}) => { let s = i18n[state.lang]?.[key] || i18n.en[key] || key; Object.entries(r).forEach(([k,v]) => s = s.replaceAll(`{${k}}`, v)); return s; };

function applyI18n() {
    document.querySelectorAll('[data-i18n]').forEach(el => { const k = el.getAttribute('data-i18n'); const v = t(k); if (v) el.textContent = v; });
    document.querySelectorAll('[data-i18n-ph]').forEach(el => { const k = el.getAttribute('data-i18n-ph'); const v = t(k); if (v) el.placeholder = v; });
}

// ==================== Image Helper ====================
function imgUrl(url) {
    if (!url) return '';
    if (url.startsWith('/api/')) return url;
    if (url.startsWith('http')) return '/api/image_proxy?url=' + encodeURIComponent(url);
    return '/api/image_proxy?url=' + encodeURIComponent('https://files.kick.com/' + url.replace(/^\//, ''));
}

function makeImg(src, alt, cls) {
    const img = document.createElement('img');
    img.src = imgUrl(src); img.alt = alt || ''; if (cls) img.className = cls;
    img.onerror = () => { img.style.display = 'none'; };
    return img;
}

function el(tag, attrs = {}, text, cb) {
    const e = document.createElement(tag);
    Object.entries(attrs).forEach(([k,v]) => k === 'class' ? e.className = v : e.setAttribute(k, v));
    if (text != null) e.textContent = text;
    if (cb) cb(e);
    return e;
}

// ==================== Tab Navigation ====================
document.querySelectorAll('.tab-button').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.tab-button').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById(btn.dataset.tab + '-tab').classList.add('active');
    });
});

// ==================== Data Fetching ====================

// 版本检测
async function fetchAndDisplayVersion() {
    try {
        const response = await fetch('/api/version');
        if (!response.ok) throw new Error('Failed to fetch version');

        const data = await response.json();
        const versionElement = document.getElementById('current-version');
        if (versionElement) {
            let versionText = data.current_version;
            // 如果当前版本是最新的，显示 (latest)
            if (data.latest_version && data.current_version === data.latest_version) {
                versionText += ' (latest)';
            }
            versionElement.textContent = versionText;
        }

        // 显示更新提示
        if (data.update_available && data.latest_version) {
            const updateIndicator = document.getElementById('footer-update-indicator');
            const latestVersionSpan = document.getElementById('latest-version');
            const updateLink = document.getElementById('footer-update-link');

            if (updateIndicator && latestVersionSpan && updateLink) {
                latestVersionSpan.textContent = data.latest_version;
                updateLink.href = data.download_url;
                updateIndicator.style.display = 'inline-block';
            }
        }
    } catch (error) {
        console.warn('Could not fetch version information:', error);
        const versionElement = document.getElementById('current-version');
        if (versionElement && versionElement.textContent === 'Loading...') {
            versionElement.textContent = 'Unknown';
        }
    }
}

// 页面加载时获取版本信息
fetchAndDisplayVersion();

async function fetchStatus() {
    try {
        const r = await fetch('/api/status'); if (!r.ok) return;
        const d = await r.json();
        state.farmer = d.farmer;  // 保存 farmer 状态
        const running = d.farmer?.status === 'RUNNING';
        document.getElementById('status-text').textContent = running ? t('header.running') : t('header.stopped');
        document.getElementById('status-text').className = running ? 'status-running' : 'status-stopped';

        // Cookie status
        const cs = document.getElementById('cookie-status');
        cs.textContent = d.authenticated ? t('main.cookies.valid') : t('main.cookies.invalid');
        cs.className = 'cookie-status ' + (d.authenticated ? 'valid' : 'invalid');

        // Channels
        renderChannels(d.priorities || []);

        // Current streamer
        const streamer = d.farmer?.current_streamer;
        const action = d.farmer?.current_action;
        const connEl = document.getElementById('connection-indicator');
        if (streamer) {
            connEl.textContent = '● ' + streamer;
            connEl.className = 'connected watching';
        } else if (running && action === 'Waiting') {
            connEl.textContent = '\u23f3 \u7b49\u5f85\u4e2d';
            connEl.className = 'waiting';
        } else if (running) {
            connEl.textContent = t('header.connected');
            connEl.className = 'connected';
        } else {
            connEl.textContent = t('header.stopped');
            connEl.className = 'disconnected';
        }

        // Logs
        if (d.farmer?.logs) renderLogs(d.farmer.logs);
    } catch (e) { console.warn('fetchStatus:', e); }
}

async function fetchCampaigns() {
    try {
        const r = await fetch('/api/campaigns'); if (!r.ok) return;
        const d = await r.json();
        state.campaigns = {};
        (d.campaigns || []).forEach(c => { state.campaigns[c.id] = c; });
        renderInventory();
        renderProgress();
        updatePriorityGameOptions();
    } catch (e) { console.warn('fetchCampaigns:', e); }
}

async function fetchSettings() {
    try {
        const r = await fetch('/api/settings'); if (!r.ok) return;
        const d = await r.json();
        state.lang = d.language || 'en';
        state.dark_mode = d.dark_mode !== false;
        state.proxy = d.proxy || '';
        state.priority_games = Array.isArray(d.priority_games) ? d.priority_games : [];
        state.priority_mode = d.priority_mode === 'first' ? 'first' : 'only';
        state.auto_claim = d.auto_claim !== false;
        // Apply dark mode
        document.body.classList.toggle('dark-mode', state.dark_mode);
        document.getElementById('dark-mode').checked = state.dark_mode;
        // Apply language selector
        document.getElementById('language').value = state.lang;
        // Apply proxy input
        const proxyInput = document.getElementById('proxy-input');
        if (proxyInput) proxyInput.value = state.proxy;
        // Apply game priority
        const modeRadio = document.querySelector(`input[name="priority_mode"][value="${state.priority_mode}"]`);
        if (modeRadio) modeRadio.checked = true;
        renderPriorityGames();
        // Apply auto-claim
        const autoClaimCheckbox = document.getElementById('auto-claim');
        if (autoClaimCheckbox) autoClaimCheckbox.checked = state.auto_claim;
        applyI18n();
    } catch (e) { console.warn('fetchSettings:', e); }
}

async function saveSettings(partial) {
    try {
        const r = await fetch('/api/settings', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(partial)
        });
        if (r.ok) {
            const d = await r.json();
            // Update local state
            Object.assign(state, {
                lang: d.settings.language || state.lang,
                dark_mode: d.settings.dark_mode !== false,
                proxy: d.settings.proxy || '',
                priority_games: Array.isArray(d.settings.priority_games) ? d.settings.priority_games : state.priority_games,
                priority_mode: d.settings.priority_mode || state.priority_mode,
                auto_claim: d.settings.auto_claim !== false,
            });
        }
        return r.ok;
    } catch (e) { return false; }
}

// ==================== Game priority ====================
function renderPriorityGames() {
    const list = document.getElementById('priority-game-list');
    if (!list) return;
    list.innerHTML = '';
    const games = state.priority_games;
    if (!games.length) {
        list.appendChild(el('li', {class: 'priority-empty'}, t('set.games.empty')));
    }
    games.forEach((name, i) => {
        const li = el('li', {class: 'priority-item'});
        li.appendChild(el('span', {class: 'priority-name'}, name));
        const btns = el('span', {class: 'priority-buttons'});
        const mk = (label, title, disabled, fn) => {
            const b = el('button', {class: 'icon-button', title: t(title), type: 'button'}, label);
            b.disabled = disabled;
            b.onclick = fn;
            return b;
        };
        btns.appendChild(mk('▲', 'set.games.up', i === 0, () => moveGame(i, -1)));
        btns.appendChild(mk('▼', 'set.games.down', i === games.length - 1, () => moveGame(i, 1)));
        btns.appendChild(mk('✕', 'set.games.remove', false, () => removeGame(i)));
        li.appendChild(btns);
        list.appendChild(li);
    });
    const badge = document.getElementById('games-badge-text');
    if (badge) {
        badge.textContent = games.length
            ? games.join(' > ') + (state.priority_mode === 'first' ? ' > …' : '')
            : t('set.games.all');
    }
}

async function savePriorityGames() {
    renderPriorityGames();
    await saveSettings({priority_games: state.priority_games, priority_mode: state.priority_mode});
    renderPriorityGames();
}

function addGame() {
    const input = document.getElementById('priority-game-input');
    const name = (input?.value || '').trim();
    if (!name) return;
    if (!state.priority_games.some(g => g.toLowerCase() === name.toLowerCase())) {
        state.priority_games = [...state.priority_games, name];
        savePriorityGames();
    }
    input.value = '';
}

function moveGame(i, dir) {
    const j = i + dir;
    const games = [...state.priority_games];
    if (j < 0 || j >= games.length) return;
    [games[i], games[j]] = [games[j], games[i]];
    state.priority_games = games;
    savePriorityGames();
}

function removeGame(i) {
    state.priority_games = state.priority_games.filter((_, k) => k !== i);
    savePriorityGames();
}

function updatePriorityGameOptions() {
    // Suggest games that currently have drop campaigns
    const dl = document.getElementById('priority-game-options');
    if (!dl) return;
    const names = [...new Set(Object.values(state.campaigns).map(c => c.category?.name).filter(Boolean))].sort();
    dl.innerHTML = '';
    names.forEach(n => { const o = document.createElement('option'); o.value = n; dl.appendChild(o); });
}

// ==================== Render: Channels ====================
function renderChannels(priorities) {
    const container = document.getElementById('channels-list');
    container.innerHTML = '';
    if (!priorities.length) { container.appendChild(el('p', {class:'empty-message'}, t('main.channels.no_channels'))); return; }
    priorities.forEach(name => {
        const div = el('div', {class:'channel-item'});
        div.appendChild(el('div', {class:'channel-name'}, name));
        container.appendChild(div);
    });
}

// ==================== Render: Logs ====================
const logTranslations = [
    ['Auto-starting farmer (cookies detected)...', '检测到 Cookies，自动启动挖掘器...'],
    ['No cookies found. Farmer idle. Use web UI to configure.', '未找到 Cookies。挖掘器空闲。请通过 Web UI 配置。'],
    ['No cookies found. Waiting...', '未找到 Cookies，等待中...'],
    ['Farmer started for category: Auto (Smart Priority)', '挖掘器启动，模式: 智能优先级'],
    ['No active campaigns or auth error.', '无活跃活动或认证失败。'],
    ['No suitable streamers found. Retrying in 60s...', '未找到合适的主播，60秒后重试...'],
    ['Farmer stopped.', '挖掘器已停止。'],
    ['Stop requested.', '已请求停止。'],
    ['Failed to get connection token.', '获取连接 Token 失败。'],
];

function translateLog(line) {
    if (state.lang !== 'zh') return line;
    for (const [en, zh] of logTranslations) {
        if (line.includes(en)) return line.replace(en, zh);
    }
    let m = line.match(/Smart priority: (\d+) Team drops, (\d+) General drops/);
    if (m) return line.replace(m[0], `智能优先级: ${m[1]} 个 Team 掉宝, ${m[2]} 个通用掉宝`);
    m = line.match(/Found Team streamer: (\S+) \(live\) → (.+)/);
    if (m) return line.replace(m[0], `找到 Team 主播: ${m[1]} (直播中) → ${m[2]}`);
    m = line.match(/No Team streamers live, falling back to random (.+) streamer/);
    if (m) return line.replace(m[0], `无 Team 主播在线，回退到随机 ${m[1]} 主播`);
    m = line.match(/Farming: (\S+) \[(.+)\]/);
    if (m) return line.replace(m[0], `挖矿中: ${m[1]} [${m[2]}]`);
    m = line.match(/Found livestream_id: (\d+)/);
    if (m) return line.replace(m[0], `找到 livestream_id: ${m[1]}`);
    m = line.match(/Warning: Could not get livestream_id, using channel_id as fallback/);
    if (m) return '警告: 无法获取 livestream_id，使用 channel_id 作为备用';
    return line;
}

function renderLogs(logs) {
    const c = document.getElementById('console-output');
    if (logs.length !== state.lastLogCount) {
        c.innerHTML = '';
        logs.forEach(line => {
            const d = document.createElement('div');
            d.textContent = translateLog(line);
            c.appendChild(d);
        });
        c.scrollTop = c.scrollHeight;
        state.lastLogCount = logs.length;
    }
}

// ==================== Render: Progress ====================
function renderProgress() {
    // 优先显示当前正在刷的活动
    const currentCampaign = state.farmer?.campaign;
    let active = null;
    if (currentCampaign) {
        active = Object.values(state.campaigns).find(c => c.name === currentCampaign && c.status === 'active');
    }
    // 如果没找到当前活动，找第一个 active 的
    if (!active) {
        active = Object.values(state.campaigns).find(c => c.status === 'active');
    }
    const noDrop = document.getElementById('no-drop-message');
    const dropInfo = document.getElementById('drop-info');
    if (!active) { noDrop.style.display = 'block'; dropInfo.style.display = 'none'; return; }

    noDrop.style.display = 'none'; dropInfo.style.display = 'block';
    document.getElementById('drop-name').textContent = active.name;
    document.getElementById('drop-game').textContent = active.category?.name || '';

    // Check if all rewards are complete using campaign-level progress_units
    const rewards = active.rewards || [];
    const campaignUnits = active.progress_units || 0;
    const allDone = rewards.length > 0 && rewards.every(r => r.claimed || (r.required_units > 0 && campaignUnits >= r.required_units));
    
    if (allDone) {
        // All rewards completed - show "no active drop" like reference
        noDrop.style.display = 'block';
        dropInfo.style.display = 'none';
        return;
    } else {
        // Find next unclaimed reward
        const nextReward = rewards.find(r => !r.claimed && r.required_units > 0 && campaignUnits < r.required_units);
        if (nextReward) {
            const pct = Math.min(100, Math.round((campaignUnits / nextReward.required_units) * 100));
            document.getElementById('progress-fill').style.width = pct + '%';
            document.getElementById('progress-fill').textContent = pct + '%';
            document.getElementById('progress-text').textContent = t('main.progress.minutes', {current: campaignUnits, required: nextReward.required_units});
        } else if (rewards.length > 0) {
            // All done but claimed is false (claim pending) - show no active drop
            noDrop.style.display = 'block';
            dropInfo.style.display = 'none';
            return;
        }
    }
}

// ==================== Render: Inventory ====================
let selectedGames = [];

function getFilters() {
    return {
        active: document.getElementById('filter-active')?.checked,
        upcoming: document.getElementById('filter-upcoming')?.checked,
        expired: document.getElementById('filter-expired')?.checked,
        finished: document.getElementById('filter-finished')?.checked,
        games: [...selectedGames],
    };
}

function matchFilter(c, f) {
    const finished = c.total_drops > 0 && c.claimed_drops === c.total_drops;
    const anyOn = f.active || f.upcoming || f.expired || f.finished || f.games.length;
    if (!anyOn) return true;
    let statusOk = false;
    if (f.active && c.status === 'active') statusOk = true;
    if (f.upcoming && c.status === 'upcoming') statusOk = true;
    if (f.expired && c.status === 'expired') statusOk = true;
    if (f.finished && finished) statusOk = true;
    const hasStatus = f.active || f.upcoming || f.expired || f.finished;
    if (hasStatus && !statusOk) return false;
    if (f.games.length && !f.games.includes(c.category?.name || '')) return false;
    return true;
}

function renderInventory() {
    const container = document.getElementById('inventory-grid');
    container.innerHTML = '';
    const all = Object.values(state.campaigns);
    const filtered = all.filter(c => matchFilter(c, getFilters()));
    if (!all.length) { container.appendChild(el('p', {class:'empty-message'}, t('inv.empty'))); return; }
    if (!filtered.length) { container.appendChild(el('p', {class:'empty-message'}, t('inv.no_match'))); return; }

    filtered.forEach(camp => {
        const card = el('div', {class:'campaign-card'});

        // Header
        const header = el('div', {class:'campaign-header'});
        const gameDiv = el('div', {class:'campaign-game'});
        gameDiv.appendChild(el('span', {class:'campaign-game-name'}, camp.category?.name || ''));
        const priorityLabel = camp.priority === 'specific' ? '🎯 Team' : '🌐 General';
        gameDiv.appendChild(el('span', {class:'campaign-badge priority'}, priorityLabel));
        gameDiv.appendChild(el('span', {class:'campaign-badge ' + (camp.status || '')}, t('inv.status.' + camp.status, {}, camp.status)));
        header.appendChild(gameDiv);
        header.appendChild(el('div', {class:'campaign-name-link'}, camp.name));
        if (camp.organization?.name) {
            header.appendChild(el('div', {class:'campaign-org'}, camp.organization.name));
        }
        card.appendChild(header);

        // Channels
        if (camp.channels && camp.channels.length) {
            card.appendChild(el('div', {class:'campaign-channels'}, '📺 ' + camp.channels.join(', ')));
        }

        // Status line
        const st = el('div', {class:'campaign-status'});
        const totalRewards = camp.total_drops || camp.rewards?.length || 0;
        const claimedCount = camp.claimed_drops || 0;
        const unclaimedCount = totalRewards - claimedCount;
        if (camp.status === 'upcoming') {
            st.appendChild(el('span', {}, t('inv.upcoming_info', {count: totalRewards})));
        } else if (camp.status === 'expired') {
            if (unclaimedCount === 0 && totalRewards > 0) {
                st.appendChild(el('span', {}, t('inv.expired_all_claimed', {total: totalRewards})));
            } else {
                // 过期且有未领取奖励，显示"X / Y 未领取 · 未完成"
                st.appendChild(el('span', {}, t('inv.unclaimed_not_completed', {claimed: claimedCount, total: totalRewards})));
            }
        } else {
            // 如果没有任何奖励被领取，显示"X / Y 未领取 · 未完成"
            if (claimedCount === 0 && totalRewards > 0) {
                st.appendChild(el('span', {}, t('inv.unclaimed_not_completed', {claimed: claimedCount, total: totalRewards})));
            } else {
                st.appendChild(el('span', {}, t('inv.claimed_of', {claimed: claimedCount, total: totalRewards})));
            }
        }
        card.appendChild(st);

        // Timing
        if (camp.status === 'active' && camp.ends_at)
            card.appendChild(el('div', {class:'campaign-timing'}, t('inv.ends', {time: new Date(camp.ends_at).toLocaleString()})));
        else if (camp.status === 'upcoming' && camp.starts_at)
            card.appendChild(el('div', {class:'campaign-timing'}, t('inv.starts', {time: new Date(camp.starts_at).toLocaleString()})));

        // Rewards
        const drops = el('div', {class:'campaign-drops'});
        (camp.rewards || []).forEach(r => {
            const item = el('div', {class:'drop-item' + (r.claimed ? ' claimed' : '')});
            const rh = el('div', {class:'drop-item-header'});
            rh.appendChild(el('strong', {}, r.name));
            item.appendChild(rh);

            // Use campaign-level progress_units, cap at required for each reward
            const campUnits = camp.progress_units || 0;
            const effectiveProgress = r.claimed ? r.required_units : Math.min(campUnits, r.required_units || 0);
            const pct = r.required_units ? Math.min(100, Math.round((effectiveProgress / r.required_units) * 100)) : 0;
            const bar = el('div', {class:'progress-bar'});
            bar.appendChild(el('div', {class:'progress-fill', style:`width:${pct}%`}));
            item.appendChild(bar);
            item.appendChild(el('div', {}, t('inv.progress_unit', {current: effectiveProgress, required: r.required_units||0, pct: pct})));

            if (r.claimed) {
                item.appendChild(el('div', {class:'claimed-text'}, '✓ ' + t('inv.claimed')));
            } else if (pct >= 100) {
                const btn = el('button', {class:'claim-btn'}, t('inv.claim'));
                btn.onclick = async (e) => {
                    e.stopPropagation();
                    btn.disabled = true; btn.textContent = '...';
                    try {
                        const resp = await fetch('/api/claim', {method:'POST', headers:{'Content-Type':'application/json'},
                            body: JSON.stringify({campaign_id: camp.id, reward_id: r.id})});
                        if (resp.ok) { btn.textContent = '✓'; btn.classList.add('claimed'); fetchCampaigns(); }
                        else { btn.textContent = '✗'; setTimeout(() => { btn.textContent = t('inv.claim'); btn.disabled = false; }, 2000); }
                    } catch { btn.textContent = t('inv.claim'); btn.disabled = false; }
                };
                item.appendChild(btn);
            }
            drops.appendChild(item);
        });
        card.appendChild(drops);
        container.appendChild(card);
    });
    updateGameDropdown();
}

function updateGameDropdown() {
    const games = [...new Set(Object.values(state.campaigns).map(c => c.category?.name).filter(Boolean))].sort();
    const dropdown = document.getElementById('game-dropdown-list');
    if (!dropdown) return;
    dropdown.innerHTML = '';
    games.forEach(name => {
        const isSelected = selectedGames.includes(name);
        const item = el('div', {class:'dropdown-item' + (isSelected ? ' selected' : '')});
        const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = isSelected;
        const label = document.createElement('label'); label.textContent = name;
        item.appendChild(cb); item.appendChild(label);
        item.onclick = () => {
            const idx = selectedGames.indexOf(name);
            if (idx >= 0) selectedGames.splice(idx, 1); else selectedGames.push(name);
            updateGameTags(); renderInventory();
        };
        dropdown.appendChild(item);
    });
}

function updateGameTags() {
    const container = document.getElementById('selected-game-tags');
    container.innerHTML = '';
    selectedGames.forEach(name => {
        const tag = el('div', {class:'game-tag'});
        tag.appendChild(el('span', {class:'game-tag-name'}, name));
        const btn = el('button', {class:'game-tag-remove'}, '×');
        btn.onclick = (e) => { e.stopPropagation(); selectedGames.splice(selectedGames.indexOf(name), 1); updateGameTags(); renderInventory(); };
        tag.appendChild(btn); container.appendChild(tag);
    });
}

// ==================== Event Listeners ====================
document.addEventListener('DOMContentLoaded', () => {
    // Language selector
    document.getElementById('language').onchange = async (e) => {
        state.lang = e.target.value;
        state.lastLogCount = 0;
        applyI18n();
        fetchStatus();
        await saveSettings({language: state.lang});
    };

    // Dark mode
    document.getElementById('dark-mode').onchange = async (e) => {
        state.dark_mode = e.target.checked;
        document.body.classList.toggle('dark-mode', state.dark_mode);
        localStorage.setItem('darkMode', state.dark_mode);
        await saveSettings({dark_mode: state.dark_mode});
    };
    if (localStorage.getItem('darkMode') !== 'false') document.body.classList.add('dark-mode');
    document.getElementById('dark-mode').checked = document.body.classList.contains('dark-mode');

    // Auto-claim checkbox
    const autoClaimEl = document.getElementById('auto-claim');
    if (autoClaimEl) {
        autoClaimEl.onchange = async (e) => {
            state.auto_claim = e.target.checked;
            await saveSettings({auto_claim: state.auto_claim});
        };
    }

    // Game priority
    document.getElementById('priority-game-add')?.addEventListener('click', addGame);
    document.getElementById('priority-game-input')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); addGame(); }
    });
    document.querySelectorAll('input[name="priority_mode"]').forEach(radio => {
        radio.addEventListener('change', (e) => {
            state.priority_mode = e.target.value;
            savePriorityGames();
        });
    });

    // Proxy input
    const proxyInput = document.getElementById('proxy-input');
    const proxySaveBtn = document.getElementById('proxy-save-btn');
    const proxyTestBtn = document.getElementById('proxy-test-btn');
    const proxyTestResult = document.getElementById('proxy-test-result');

    if (proxySaveBtn && proxyInput) {
        proxySaveBtn.addEventListener('click', async () => {
            state.proxy = proxyInput.value.trim();
            await saveSettings({proxy: state.proxy});
            proxySaveBtn.textContent = t('set.actions.saved');
            setTimeout(() => { proxySaveBtn.textContent = t('set.actions.save'); }, 2000);
        });
    }

    if (proxyTestBtn && proxyInput && proxyTestResult) {
        proxyTestBtn.addEventListener('click', async () => {
            const proxyUrl = proxyInput.value.trim();
            if (!proxyUrl) {
                proxyTestResult.textContent = '请输入代理地址';
                proxyTestResult.style.display = 'block';
                proxyTestResult.className = 'verify-result error';
                return;
            }

            proxyTestBtn.disabled = true;
            proxyTestBtn.textContent = t('set.actions.testing');
            proxyTestResult.style.display = 'none';

            try {
                const resp = await fetch('/api/test_proxy', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({proxy: proxyUrl}),
                });
                const data = await resp.json();

                proxyTestResult.style.display = 'block';
                if (data.ok) {
                    proxyTestResult.textContent = data.message || t('set.actions.proxy_ok');
                    proxyTestResult.className = 'verify-result success';
                } else {
                    proxyTestResult.textContent = data.error || t('set.actions.proxy_fail');
                    proxyTestResult.className = 'verify-result error';
                }
            } catch (e) {
                proxyTestResult.style.display = 'block';
                proxyTestResult.textContent = t('set.actions.proxy_fail') + ': ' + e.message;
                proxyTestResult.className = 'verify-result error';
            } finally {
                proxyTestBtn.disabled = false;
                proxyTestBtn.textContent = t('set.actions.test_proxy');
            }
        });
    }

    // Refresh button
    document.getElementById('btn-refresh-campaigns')?.addEventListener('click', fetchCampaigns);

    // Start/Stop
    document.getElementById('start-btn')?.addEventListener('click', () => fetch('/api/start', {method:'POST'}).then(fetchStatus));
    document.getElementById('stop-btn')?.addEventListener('click', () => fetch('/api/stop_farmer', {method:'POST'}).then(fetchStatus));
    document.getElementById('reload-btn')?.addEventListener('click', () => { fetchStatus(); fetchCampaigns(); });

    // Inventory filters
    ['filter-active','filter-upcoming','filter-expired','filter-finished'].forEach(id => {
        document.getElementById(id)?.addEventListener('change', renderInventory);
    });
    document.getElementById('clear-filters-btn')?.addEventListener('click', () => {
        ['filter-active','filter-upcoming','filter-expired','filter-finished'].forEach(id => { const el = document.getElementById(id); if(el) el.checked = false; });
        selectedGames = []; updateGameTags(); renderInventory();
    });

    // Game search
    const search = document.getElementById('inventory-game-search');
    if (search) {
        search.addEventListener('focus', () => { document.getElementById('game-dropdown-list').style.display = 'block'; });
        document.addEventListener('click', (e) => { if (!e.target.closest('.game-dropdown-container')) document.getElementById('game-dropdown-list').style.display = 'none'; });
    }

    // Initial fetch
    applyI18n();
    fetchSettings();
    fetchStatus();
    fetchCampaigns();

    // Polling
    setInterval(fetchStatus, 5000);
    setInterval(fetchCampaigns, 30000);
});
