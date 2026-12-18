// Kick Miner web UI - plain JS, polls the backend REST API.
'use strict';

const $ = (id) => document.getElementById(id);
const ui = {
    status: null,          // last /api/status
    campaigns: [],         // last /api/campaigns
    settings: { priority_games: [], priority_mode: 'only', auto_claim: true, proxy: '' },
    selectedChannel: null, // username selected in the channel table
    selectedGame: -1,      // index in the game priority list
    selectedPriorityChannel: -1,
    lastLogKey: '',
    logStick: true,        // keep the log scrolled to the newest line
};

// ==================== helpers ====================
function el(tag, attrs = {}, text) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
        if (k === 'class') e.className = v;
        else if (v !== undefined && v !== null) e.setAttribute(k, v);
    }
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
}

async function api(path, body) {
    const opts = body === undefined ? {} : {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    };
    const r = await fetch(path, opts);
    let data = {};
    try { data = await r.json(); } catch { /* not JSON */ }
    if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
    return data;
}

function toast(message, kind = 'info') {
    const t = el('div', { class: `toast ${kind}` }, message);
    $('toasts').appendChild(t);
    setTimeout(() => { t.classList.add('hide'); setTimeout(() => t.remove(), 350); }, kind === 'err' ? 6000 : 3000);
}

// Runs an action for a button: spinner while busy, toast with the result.
async function withBusy(button, action, okMessage) {
    if (button) { button.classList.add('busy'); button.disabled = true; }
    try {
        const result = await action();
        const msg = typeof okMessage === 'function' ? okMessage(result) : okMessage;
        if (msg) toast(msg, 'ok');
        return result;
    } catch (e) {
        toast(e.message || 'Something went wrong', 'err');
    } finally {
        if (button) { button.classList.remove('busy'); button.disabled = false; }
    }
}

function imgUrl(url) {
    if (!url) return '';
    if (url.startsWith('/api/')) return url;
    if (url.startsWith('http')) return '/api/image_proxy?url=' + encodeURIComponent(url);
    // Kick gives reward images as paths like "drops/reward-image/x.png" on its CDN
    return '/api/image_proxy?url=' + encodeURIComponent('https://ext.cdn.kick.com/' + url.replace(/^\//, ''));
}

// <img> that falls back to a placeholder when the picture can't be loaded
const brokenImages = new Set();   // don't ask again for pictures Kick doesn't have
function kickImage(url, cls, placeholder) {
    const box = el('div', { class: cls });
    const ph = () => { box.innerHTML = ''; box.appendChild(el('span', { class: 'img-ph' }, placeholder)); };
    if (!url || brokenImages.has(url)) { ph(); return box; }
    const img = el('img', { alt: '', loading: 'lazy', src: imgUrl(url) });
    img.addEventListener('error', () => { brokenImages.add(url); ph(); });
    box.appendChild(img);
    return box;
}

function fmtMinutes(min) {
    min = Math.max(0, Math.round(min));
    const h = Math.floor(min / 60), m = min % 60;
    return h ? `${h}h ${m}m` : `${m}m`;
}

function fmtDate(s) {
    if (!s) return '';
    const d = new Date(s);
    return isNaN(d) ? '' : d.toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

const lower = (s) => (s || '').toLowerCase();
// "War Thunder", "warthunder" and "WAR-THUNDER" are the same game
const norm = (s) => { const l = lower(s); return l.replace(/[^\p{L}\p{N}]+/gu, '') || l; };
const sameGame = (a, b) => norm(a) === norm(b);

// Kick's spelling of a game typed by the user, if a campaign for it is known
function canonicalGame(name) {
    const hit = ui.campaigns.find(c => sameGame(c.category?.name, name));
    return hit ? hit.category.name : name;
}
function gameCampaignInfo(name) {
    const camps = ui.campaigns.filter(c => sameGame(c.category?.name, name) && !campaignFinished(c));
    const active = camps.filter(c => c.status === 'active').length;
    const upcoming = camps.filter(c => c.status === 'upcoming').length;
    if (!ui.campaigns.length) return { text: '', has: false };
    if (!active && !upcoming) return { text: 'no Kick drops now', has: false };
    const parts = [];
    if (active) parts.push(`${active} active`);
    if (upcoming) parts.push(`${upcoming} upcoming`);
    return { text: parts.join(' · '), has: active > 0 };
}

// progress of one reward: per-reward progress if Kick sends it, else campaign minutes
function rewardProgress(camp, r) {
    return Math.max(Number(r.progress) || 0, Number(camp.progress_units) || 0);
}
function rewardDone(camp, r) {
    return r.claimed || (r.required_units > 0 && rewardProgress(camp, r) >= r.required_units);
}
function campaignFinished(camp) {
    const rw = camp.rewards || [];
    return rw.length > 0 && rw.every(r => r.claimed);
}
function isMyGame(camp) {
    const games = ui.settings.priority_games || [];
    if (!games.length) return true;
    return games.some(g => sameGame(g, camp.category?.name));
}

// ==================== tabs ====================
function openTab(name) {
    document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
    document.querySelectorAll('.tab-page').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
    if (name === 'inventory' && !ui.campaigns.length) loadCampaigns().catch(() => {});
    if (name === 'main' && ui.logStick) $('log').scrollTop = $('log').scrollHeight;
}
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => openTab(t.dataset.tab)));
document.querySelectorAll('[data-goto]').forEach(b => b.addEventListener('click', () => openTab(b.dataset.goto)));

// ==================== status (polled) ====================
async function loadStatus() {
    try {
        ui.status = await api('/api/status');
        renderStatus();
    } catch (e) {
        $('status-chip').textContent = 'Offline';
        $('status-chip').className = 'status-chip stopped';
    }
}

function renderStatus() {
    const s = ui.status;
    const f = s.farmer || {};
    const action = f.current_action || 'Idle';

    const chip = $('status-chip');
    chip.textContent = action;
    chip.className = 'status-chip ' + ({ Farming: 'farming', Waiting: 'waiting' }[action] || 'stopped');

    $('farmer-status').textContent = action === 'Farming' ? 'Mining' : action === 'Waiting' ? 'Waiting for drops' : 'Stopped';
    const checked = f.last_check && f.status === 'RUNNING'
        ? ` · last check ${new Date(f.last_check * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}` : '';
    $('farmer-detail').textContent = (f.current_streamer
        ? `Watching ${f.current_streamer}${f.game ? ' · ' + f.game : ''}${f.channel_type === 'Manual' ? ' · manual switch' : ''}`
        : (f.status === 'RUNNING' ? 'Waiting - no drops to earn right now for your games' : 'Press Start to begin mining.')) + checked;
    $('btn-start').disabled = f.status === 'RUNNING';
    $('btn-stop').disabled = f.status !== 'RUNNING';

    $('login-status').textContent = s.authenticated ? 'Logged in (cookies saved)' : 'Not logged in';
    $('login-status').className = s.authenticated ? 'yes' : 'no';
    $('btn-logout').disabled = !s.authenticated;

    const games = s.priority_games || [];
    $('priority-summary').textContent = games.length
        ? games.map((g, i) => `${i + 1}. ${g}`).join('\n') + (ui.settings.priority_mode === 'first' ? '\n+ any other game' : '')
        : 'All games (list is empty)';
    $('priority-summary').style.whiteSpace = 'pre-line';

    renderLog(f.logs || []);
    renderChannels(s.channels || []);
    renderPriorityChannels(s.priorities || []);
    renderProgress();
}

function renderLog(lines) {
    const key = lines.length + '|' + (lines[lines.length - 1] || '');
    if (key === ui.lastLogKey) return;
    ui.lastLogKey = key;
    const box = $('log');
    box.innerHTML = '';
    for (const line of lines) {
        let cls = 'line';
        if (/claimed|✓|logged in|imported/i.test(line)) cls += ' log-good';
        else if (/error|failed|✗|can't|offline/i.test(line)) cls += ' log-bad';
        else if (/switching/i.test(line)) cls += ' log-switch';
        box.appendChild(el('div', { class: cls }, line));
    }
    if (ui.logStick) box.scrollTop = box.scrollHeight;
}
$('log').addEventListener('scroll', () => {
    const box = $('log');
    if (box.clientHeight) ui.logStick = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
});

// ==================== channels ====================
function renderChannels(rows) {
    const body = $('channels-body');
    body.innerHTML = '';
    $('channels-empty').style.display = rows.length ? 'none' : 'block';
    if (ui.selectedChannel && !rows.some(r => r.username === ui.selectedChannel && r.live && !r.watching)) {
        ui.selectedChannel = null;
    }
    for (const r of rows) {
        const tr = el('tr', { class: [r.watching ? 'watching' : '', r.live ? '' : 'offline',
            ui.selectedChannel === r.username ? 'selected' : ''].join(' ') });
        const radio = el('input', { type: 'radio', name: 'channel-pick' });
        radio.checked = ui.selectedChannel === r.username;
        radio.disabled = !r.live || r.watching;
        tr.appendChild(el('td')).appendChild(radio);
        tr.appendChild(el('td', {}, (r.watching ? '▶ ' : '') + r.username));
        const st = el('td', { class: r.live ? 'st-online' : 'st-offline' }, r.live ? 'ONLINE ✓' : 'OFFLINE');
        tr.appendChild(st);
        tr.appendChild(el('td', {}, r.game || '-'));
        const gift = el('td', { class: r.campaign ? 'yes' : 'no', title: r.campaign || 'No campaign' }, r.campaign ? '✓' : '✕');
        tr.appendChild(gift);
        tr.appendChild(el('td', { class: 'num' }, r.viewers != null ? Number(r.viewers).toLocaleString() : '-'));
        tr.addEventListener('click', () => {
            if (!r.live || r.watching) return;
            ui.selectedChannel = ui.selectedChannel === r.username ? null : r.username;
            renderChannels(ui.status?.channels || []);
        });
        body.appendChild(tr);
    }
    const sw = $('btn-switch');
    if (!sw.classList.contains('busy')) {
        sw.disabled = !ui.selectedChannel;
        sw.title = ui.selectedChannel ? `Watch ${ui.selectedChannel} now` : 'Select a live channel first';
    }
}

$('btn-switch').addEventListener('click', (e) => {
    const name = ui.selectedChannel;
    if (!name) return;
    withBusy(e.currentTarget, async () => {
        await api('/api/switch', { username: name });
        ui.selectedChannel = null;
        setTimeout(loadStatus, 1500);
    }, `Switching to ${name}...`);
});

// ==================== campaign progress (Main) ====================
function renderProgress() {
    const f = ui.status?.farmer || {};
    let camp = null;
    if (f.campaign_id) camp = ui.campaigns.find(c => c.id === f.campaign_id);
    if (!camp && f.campaign) camp = ui.campaigns.find(c => c.name === f.campaign && c.status === 'active');

    $('cp-game').textContent = f.game || camp?.category?.name || '...';
    $('cp-campaign').textContent = camp?.name || f.campaign || '...';

    if (!camp || !f.current_streamer) {
        $('cp-campaign-text').textContent = f.current_streamer ? 'No campaign data yet' : '-%';
        $('cp-drop').textContent = f.current_streamer ? '...' : 'Not mining';
        $('cp-drop-text').textContent = '-%';
        $('cp-campaign-bar').style.width = '0';
        $('cp-drop-bar').style.width = '0';
        return;
    }
    const rewards = (camp.rewards || []).filter(r => r.required_units > 0);
    const maxReq = Math.max(1, ...rewards.map(r => r.required_units));
    const units = Number(camp.progress_units) || 0;
    const cPct = Math.min(100, Math.round(units / maxReq * 100));
    $('cp-campaign-text').textContent = `${cPct}% · ${camp.claimed_drops || 0} / ${camp.total_drops || rewards.length} drops claimed`;
    $('cp-campaign-bar').style.width = cPct + '%';

    const next = rewards.find(r => !rewardDone(camp, r));
    if (!next) {
        $('cp-drop').textContent = 'All drops done - claiming / moving on';
        $('cp-drop-text').textContent = '100%';
        $('cp-drop-bar').style.width = '100%';
        $('cp-drop-bar').classList.add('done');
        return;
    }
    $('cp-drop-bar').classList.remove('done');
    const p = rewardProgress(camp, next);
    const pct = Math.min(100, Math.round(p / next.required_units * 100));
    $('cp-drop').textContent = next.name || 'Next drop';
    $('cp-drop-text').textContent = `${pct}% · ${p} / ${next.required_units} min · ~${fmtMinutes(next.required_units - p)} left`;
    $('cp-drop-bar').style.width = pct + '%';
}

// ==================== inventory ====================
async function loadCampaigns(fresh = false) {
    if (ui.status && !ui.status.authenticated) {
        ui.campaigns = [];
        renderInventory();
        $('inventory-empty').textContent = 'Not logged in - import your Kick cookies on the Main tab first.';
        return 0;
    }
    try {
        const d = await api('/api/campaigns' + (fresh ? '?fresh=1' : ''));
        ui.campaigns = d.campaigns || [];
        $('inv-updated').textContent = 'Updated ' + new Date().toLocaleTimeString();
        renderInventory();
        renderProgress();
        updateGameOptions();
        renderGameList();
        return ui.campaigns.length;
    } catch (e) {
        $('inventory-empty').textContent = 'Could not load campaigns: ' + e.message;
        $('inventory-empty').style.display = 'block';
        throw e;
    }
}

function renderInventory() {
    const show = {
        active: $('f-active').checked, upcoming: $('f-upcoming').checked,
        expired: $('f-expired').checked, finished: $('f-finished').checked, mine: $('f-mine').checked,
    };
    const grid = $('inventory');
    grid.innerHTML = '';
    const list = ui.campaigns.filter(c => {
        if (show.mine && !isMyGame(c)) return false;
        if (campaignFinished(c)) return show.finished;
        if (c.status === 'active') return show.active;
        if (c.status === 'upcoming') return show.upcoming;
        return show.expired;
    });
    // my games first (in priority order), then active before upcoming
    const games = (ui.settings.priority_games || []).map(norm);
    const rank = (c) => { const i = games.indexOf(norm(c.category?.name)); return i < 0 ? 999 : i; };
    const order = { active: 0, upcoming: 1 };
    list.sort((a, b) => rank(a) - rank(b) || (order[a.status] ?? 2) - (order[b.status] ?? 2));

    $('inventory-empty').style.display = list.length ? 'none' : 'block';
    $('inventory-empty').textContent = ui.campaigns.length ? 'No campaigns match the filters.' : 'No campaigns loaded.';

    for (const c of list) grid.appendChild(campaignCard(c));
}

function campaignCard(c) {
    const card = el('div', { class: 'card camp' });
    const finished = campaignFinished(c);

    // left: game cover + campaign info
    const info = el('div', { class: 'camp-info' });
    info.appendChild(kickImage(c.category?.image_url, 'camp-cover', '🎮'));
    const text = el('div', { class: 'camp-text' });
    text.appendChild(el('div', { class: 'game' }, c.category?.name || 'Unknown game'));
    text.appendChild(el('div', { class: 'name' }, c.name));
    const st = finished ? 'finished' : (['active', 'upcoming'].includes(c.status) ? c.status : 'expired');
    const badges = el('div', { class: 'badges' });
    badges.appendChild(el('span', { class: 'badge ' + (st === 'finished' ? 'expired' : st) }, st));
    if (isMyGame(c) && (ui.settings.priority_games || []).length) badges.appendChild(el('span', { class: 'badge mine' }, 'my game'));
    text.appendChild(badges);
    if (c.starts_at && c.status === 'upcoming') text.appendChild(el('div', { class: 'dates' }, 'Starts ' + fmtDate(c.starts_at)));
    if (c.ends_at) text.appendChild(el('div', { class: 'dates' }, 'Ends ' + fmtDate(c.ends_at)));
    const claimed = (c.rewards || []).filter(r => r.claimed).length;
    text.appendChild(el('div', { class: 'dates' }, `${claimed} / ${(c.rewards || []).length} claimed`));
    text.appendChild(el('div', { class: 'camp-type' }, c.channels?.length
        ? `Streamer drops: ${c.channels.slice(0, 5).join(', ')}${c.channels.length > 5 ? ', ...' : ''}`
        : 'General drops - any stream of the game'));
    info.appendChild(text);
    card.appendChild(info);

    // right: drops side by side
    const drops = el('div', { class: 'camp-drops' });
    for (const r of c.rewards || []) drops.appendChild(rewardTile(c, r));
    card.appendChild(drops);
    return card;
}

function rewardTile(c, r) {
    const p = rewardProgress(c, r), req = r.required_units || 0;
    const pct = r.claimed ? 100 : (req ? Math.min(100, Math.round(p / req * 100)) : 0);
    const tile = el('div', { class: 'drop-tile' + (r.claimed ? ' claimed' : '') });
    tile.appendChild(kickImage(r.image_url, 'drop-img', '🎁'));
    tile.appendChild(el('div', { class: 'drop-name', title: r.name || '' }, r.name || 'Reward'));
    const bar = el('div', { class: 'bar small' });
    const fill = el('div', { class: 'bar-fill' + (pct >= 100 ? ' done' : '') });
    fill.style.width = pct + '%';
    bar.appendChild(fill);
    tile.appendChild(bar);
    tile.appendChild(el('div', { class: 'drop-min' }, `${Math.min(p, req)} / ${req} min · ${pct}%`));
    if (r.claimed) {
        tile.appendChild(el('div', { class: 'claimed-tag' }, '✓ Claimed'));
    } else if (req && p >= req && c.status === 'active') {
        const btn = el('button', { class: 'btn btn-small' }, 'Claim');
        btn.addEventListener('click', () => withBusy(btn, async () => {
            await api('/api/claim', { campaign_id: c.id, reward_id: r.id });
            await loadCampaigns();
        }, `Claimed ${r.name || 'reward'}`));
        tile.appendChild(btn);
    }
    return tile;
}

['f-active', 'f-upcoming', 'f-expired', 'f-finished', 'f-mine'].forEach(id => $(id).addEventListener('change', renderInventory));

$('btn-refresh').addEventListener('click', (e) => withBusy(e.currentTarget, async () => {
    if (!ui.status?.authenticated) throw new Error('Log in first - Main tab > Import cookies');
    await api('/api/refresh', {});
    const n = await loadCampaigns(true);
    setTimeout(loadStatus, 1500);
    return n;
}, (n) => `Campaigns refreshed (${n}) - the miner is checking again`));

// ==================== settings ====================
async function loadSettings() {
    try {
        ui.settings = await api('/api/settings');
        $('s-autoclaim').checked = ui.settings.auto_claim !== false;
        $('s-mode').value = ui.settings.priority_mode === 'first' ? 'first' : 'only';
        $('s-proxy').value = ui.settings.proxy || '';
        renderGameList();
        renderInventory();
    } catch (e) { toast('Could not load settings: ' + e.message, 'err'); }
}

async function saveSettings(partial) {
    const d = await api('/api/settings', partial);
    ui.settings = d.settings;
    if (ui.status) { ui.status.priority_games = ui.settings.priority_games; renderStatus(); }
    renderGameList();
    renderInventory();
    return d;
}

$('s-autoclaim').addEventListener('change', (e) => {
    withBusy(null, () => saveSettings({ auto_claim: e.target.checked }),
        e.target.checked ? 'Auto-claim on' : 'Auto-claim off');
});
$('s-mode').addEventListener('change', (e) => {
    withBusy(null, () => saveSettings({ priority_mode: e.target.value }), 'Priority mode saved');
});
$('btn-proxy-save').addEventListener('click', (e) => withBusy(e.currentTarget,
    () => saveSettings({ proxy: $('s-proxy').value.trim() }), 'Proxy saved (restart the container to apply)'));
$('btn-proxy-test').addEventListener('click', (e) => withBusy(e.currentTarget, async () => {
    const d = await api('/api/test_proxy', { proxy: $('s-proxy').value.trim() });
    if (!d.ok) throw new Error(d.error || 'Proxy test failed');
    return d;
}, (d) => d.message || 'Proxy works'));

// ---- game priority list ----
function renderGameList() {
    const ul = $('game-list');
    ul.innerHTML = '';
    const games = ui.settings.priority_games || [];
    if (ui.selectedGame >= games.length) ui.selectedGame = games.length - 1;
    if (!games.length) ul.appendChild(el('li', { class: 'empty' }, 'Empty - every game is farmed'));
    games.forEach((g, i) => {
        const li = el('li', { class: i === ui.selectedGame ? 'selected' : '' });
        li.appendChild(el('span', {}, g));
        const info = gameCampaignInfo(g);
        if (info.text) li.appendChild(el('span', { class: 'game-note' + (info.has ? ' has-drops' : '') }, info.text));
        li.addEventListener('click', () => { ui.selectedGame = i; renderGameList(); });
        ul.appendChild(li);
    });
    const sel = ui.selectedGame >= 0 && ui.selectedGame < games.length;
    document.querySelectorAll('[data-move]').forEach(b => {
        const m = b.dataset.move;
        b.disabled = !sel || ((m === 'top' || m === 'up') && ui.selectedGame === 0)
            || ((m === 'down' || m === 'bottom') && ui.selectedGame === games.length - 1);
    });
}

function addGame() {
    const typed = $('game-input').value.trim();
    if (!typed) { toast('Type a game name first', 'err'); return; }
    const name = canonicalGame(typed);
    const games = ui.settings.priority_games || [];
    if (games.some(g => sameGame(g, name))) { toast(`${name} is already in the list`, 'err'); return; }
    const info = gameCampaignInfo(name);
    withBusy($('btn-game-add'), async () => {
        await saveSettings({ priority_games: [...games, name] });
        $('game-input').value = '';
        ui.selectedGame = games.length;
        renderGameList();
    }, info.has || !ui.campaigns.length ? `${name} added - the miner switches if needed`
        : `${name} added, but Kick has no drop campaign for it right now`);
}
$('btn-game-add').addEventListener('click', addGame);
$('game-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addGame(); } });

document.querySelectorAll('[data-move]').forEach(b => b.addEventListener('click', () => {
    const games = [...(ui.settings.priority_games || [])];
    const i = ui.selectedGame;
    if (i < 0 || i >= games.length) return;
    const [g] = games.splice(i, 1);
    const m = b.dataset.move;
    let j = i;
    if (m === 'remove') j = Math.min(i, games.length - 1);
    else {
        j = { top: 0, up: i - 1, down: i + 1, bottom: games.length }[m];
        games.splice(j, 0, g);
    }
    withBusy(b, async () => { await saveSettings({ priority_games: games }); ui.selectedGame = j; renderGameList(); },
        m === 'remove' ? `${g} removed` : 'Order saved');
}));

function updateGameOptions() {
    const dl = $('game-options');
    dl.innerHTML = '';
    [...new Set(ui.campaigns.map(c => c.category?.name).filter(Boolean))].sort()
        .forEach(n => dl.appendChild(el('option', { value: n })));
}

// ---- priority channels ----
function renderPriorityChannels(names) {
    const ul = $('channel-list');
    const key = names.join(',');
    if (ul.dataset.key === key && ul.childElementCount) return;
    ul.dataset.key = key;
    ul.innerHTML = '';
    if (ui.selectedPriorityChannel >= names.length) ui.selectedPriorityChannel = -1;
    if (!names.length) ul.appendChild(el('li', { class: 'empty' }, 'No priority channels'));
    names.forEach((n, i) => {
        const li = el('li', { class: i === ui.selectedPriorityChannel ? 'selected' : '' }, n);
        li.addEventListener('click', () => { ui.selectedPriorityChannel = i; ul.dataset.key = ''; renderPriorityChannels(names); });
        ul.appendChild(li);
    });
    $('btn-channel-remove').disabled = ui.selectedPriorityChannel < 0;
}

function addPriorityChannel() {
    const name = $('channel-input').value.trim().replace(/^https?:\/\/(www\.)?kick\.com\//i, '').replace(/\/.*$/, '');
    if (!/^[a-zA-Z0-9_-]{1,50}$/.test(name)) { toast('Use the channel name from the URL, e.g. kick.com/xqc -> xqc', 'err'); return; }
    withBusy($('btn-channel-add'), async () => {
        await api('/api/set_priority', { username: name, enable: true });
        $('channel-input').value = '';
        await loadStatus();
    }, `${name} added to priority channels`);
}
$('btn-channel-add').addEventListener('click', addPriorityChannel);
$('channel-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addPriorityChannel(); } });
$('btn-channel-remove').addEventListener('click', (e) => {
    const names = ui.status?.priorities || [];
    const name = names[ui.selectedPriorityChannel];
    if (!name) return;
    withBusy(e.currentTarget, async () => {
        await api('/api/set_priority', { username: name, enable: false });
        ui.selectedPriorityChannel = -1;
        await loadStatus();
    }, `${name} removed`);
});

// ==================== start / stop / login ====================
$('btn-start').addEventListener('click', (e) => withBusy(e.currentTarget, async () => {
    await api('/api/start', {});
    await loadStatus();
}, 'Mining started'));
$('btn-stop').addEventListener('click', (e) => withBusy(e.currentTarget, async () => {
    await api('/api/stop_farmer', {});
    // the farmer finishes its current step first
    for (let i = 0; i < 10 && ui.status?.farmer?.status === 'RUNNING'; i++) {
        await new Promise(r => setTimeout(r, 1000));
        await loadStatus();
    }
}, 'Mining stopped'));

function openImport() {
    $('import-text').value = '';
    $('import-file').value = '';
    $('import-dialog').hidden = false;
}
function closeImport() { $('import-dialog').hidden = true; }
$('btn-import').addEventListener('click', openImport);
$('btn-import-cancel').addEventListener('click', closeImport);
$('import-dialog').addEventListener('click', (e) => { if (e.target.id === 'import-dialog') closeImport(); });
$('import-file').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (file) $('import-text').value = await file.text();
});
$('btn-import-save').addEventListener('click', (e) => {
    const content = $('import-text').value;
    if (!content.trim()) { toast('Choose a file or paste the cookies first', 'err'); return; }
    withBusy(e.currentTarget, async () => {
        await api('/api/save_cookies', { content });
        $('import-text').value = '';   // don't keep the secret in the page
        closeImport();
        await loadStatus();
        loadCampaigns().catch(() => {});
    }, 'Cookies imported - logged in');
});
$('btn-logout').addEventListener('click', (e) => {
    if (!confirm('Remove the saved Kick login from this server and stop mining?')) return;
    withBusy(e.currentTarget, async () => { await api('/api/logout', {}); await loadStatus(); }, 'Logged out');
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('import-dialog').hidden) closeImport(); });

// ==================== init ====================
(async function init() {
    api('/api/version').then(v => { $('version').textContent = v.current_version || '-'; }).catch(() => {});
    await loadSettings();
    await loadStatus();
    loadCampaigns().catch(() => {});
    setInterval(loadStatus, 3000);
    setInterval(() => loadCampaigns().catch(() => {}), 60000);
})();
