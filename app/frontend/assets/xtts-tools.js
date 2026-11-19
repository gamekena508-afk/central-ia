let xttsApi;
let xttsData = {
    voices: [],
    fused: [],
    selectedTTS: null,
    selectedFusionA: null,
    selectedFusionB: null,
    selectedFusionMany: Object.create(null),
    engines: null
};

// --- Navegação ---
function switchTab(tab) { navigate("xtts-"+tab); }
function showToast(message) { toast(message); }

async function updateEngineStatus() {
    try {
        const r = await fetch(`${xttsApi}/engines/status`);
        if (!r.ok) return;
        const data = await r.json();
        xttsData.engines = data;
        const vram = data.vram || {};
        const configured = data.configured ?? '--';
        const loaded = data.loaded ?? '--';
        const allocated = vram.allocated_gb ?? '--';
        const total = vram.total_gb ?? '--';
        const perEngine = vram.per_engine_estimated_gb ?? '--';
        const failed = (data.slots || []).filter(s => s.status !== 'ready').length;
        document.getElementById('engine-stats').innerHTML = `
            <span class="engine-pill">Instâncias: ${loaded}/${configured}</span>
            <span class="engine-pill">VRAM app: ${allocated}/${total} GB</span>
            <span class="engine-pill">Por instância: ${perEngine} GB</span>
            ${failed ? `<span class="engine-pill" style="color:#fca5a5;">Falhas: ${failed}</span>` : ''}
        `;
        const select = document.getElementById('engine-count-select');
        if (select && String(select.value) !== String(configured)) {
            select.value = configured;
        }
    } catch(e) {}
}

async function saveEngineConfig() {
    const engineCount = Number(document.getElementById('engine-count-select').value);
    try {
        const r = await fetch(`${xttsApi}/engines/config`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ engine_count: engineCount })
        });
        if (!r.ok) throw new Error("Falha ao salvar engines");
        const data = await r.json();
        showToast(`Quantidade salva: ${data.configured}. Reinicie o servidor para aplicar.`);
        updateEngineStatus();
    } catch(e) {
        showToast("Erro ao salvar a quantidade de instâncias");
    }
}

async function loadData() {
    try {
        const r = await fetch(`${xttsApi}/voices`);
        const data = await r.json();
        xttsData.voices = data.wav;
        xttsData.fused = data.fused;
        renderVoiceGrids();
        loadBiometryUsers();
    } catch(e) {
        showToast("Erro ao carregar dados do servidor");
    }
}

// Mini-onda decorativa da linha de voz: altura das barras derivada do nome,
// então é estável entre renders (não pisca) e não depende do áudio.
function waveBars(name) {
    let h = 2166136261;
    for (let i = 0; i < String(name).length; i++) {
        h = (Math.imul(h ^ String(name).charCodeAt(i), 16777619)) >>> 0;
    }
    let out = '';
    for (let i = 0; i < 10; i++) {
        h = (Math.imul(h, 1103515245) + 12345) >>> 0;
        out += `<i style="height:${20 + (h >>> 16) % 80}%"></i>`;
    }
    return `<div class="wave-mini" aria-hidden="true">${out}</div>`;
}

function renderVoiceGrids() {
    // Verifica se algo mudou antes de re-renderizar tudo
    const currentDataHash = JSON.stringify(xttsData.voices) + JSON.stringify(xttsData.fused) + xttsData.selectedTTS + xttsData.selectedFusionA + xttsData.selectedFusionB + JSON.stringify(xttsData.selectedFusionMany);
    if (xttsData.lastGridsHash === currentDataHash) return;
    xttsData.lastGridsHash = currentDataHash;

    const ttsGrid = document.getElementById('tts-voice-grid');

    const allItems = [
        ...xttsData.voices.map(v => ({...v, type: 'wav'})),
        ...xttsData.fused.map(f => ({...f, type: 'fused'}))
    ];

    // Render TTS Grid
    ttsGrid.innerHTML = allItems.map(item => `
        <div class="voice-card ${xttsData.selectedTTS === item.name ? 'selected' : ''}" onclick="selectVoice('tts', ${esc(JSON.stringify(item.name))})">
            <div class="voice-tag tag-${item.type}">${item.type}</div>
            <div class="vc-meta">
                <div class="vc-name">${esc(item.name)}</div>
                ${item.duration ? `<div class="vc-dur">${item.duration}s</div>` : ''}
            </div>
            ${waveBars(item.name)}
            <button onclick="playVoicePreview('${item.type}', ${esc(JSON.stringify(item.name))}, event)" class="play-btn" title="Ouvir Preview"><span>▶</span></button>
        </div>
    `).join('');

    const fuseGridMany = document.getElementById('fusion-grid-many');
    if (fuseGridMany) {
        fuseGridMany.innerHTML = xttsData.voices.map(item => `
            <div class="voice-card ${xttsData.selectedFusionMany[item.name] ? 'selected' : ''}" onclick="selectVoice('fusionMany', ${esc(JSON.stringify(item.name))})">
                <div style="display: flex; justify-content: space-between; align-items: start;">
                    <div class="voice-tag tag-wav">WAV</div>
                    <button onclick="playVoicePreview('wav', ${esc(JSON.stringify(item.name))}, event)" class="play-btn" title="Ouvir Preview"><span>▶</span></button>
                </div>
                <div style="font-weight: 600; font-size: 0.8rem;">${esc(item.name)}</div>
                ${xttsData.selectedFusionMany[item.name] ? `<div style="font-size: 0.7rem; color: var(--pink); margin-top: 0.4rem;">Selecionada</div>` : ''}
            </div>
        `).join('');
    }

    // Render Fusion Grids (Apenas originais)
    const fuseGridA = document.getElementById('fusion-grid-a');
    if (fuseGridA) {
        fuseGridA.innerHTML = xttsData.voices.map(item => `
            <div class="voice-card ${xttsData.selectedFusionA === item.name ? 'selected' : ''}" id="fuse-a-${esc(item.name)}" onclick="selectVoice('fusionA', ${esc(JSON.stringify(item.name))})">
                <div style="display: flex; justify-content: space-between; align-items: start;">
                    <div class="voice-tag tag-wav">WAV</div>
                    <button onclick="playVoicePreview('wav', ${esc(JSON.stringify(item.name))}, event)" class="play-btn" title="Ouvir Preview"><span>▶</span></button>
                </div>
                <div style="font-weight: 600; font-size: 0.8rem;">${esc(item.name)}</div>
            </div>
        `).join('');
    }

    const fuseGridB = document.getElementById('fusion-grid-b');
    if (fuseGridB) {
        fuseGridB.innerHTML = xttsData.voices.map(item => `
            <div class="voice-card ${xttsData.selectedFusionB === item.name ? 'selected' : ''}" id="fuse-b-${esc(item.name)}" onclick="selectVoice('fusionB', ${esc(JSON.stringify(item.name))})">
                <div style="display: flex; justify-content: space-between; align-items: start;">
                    <div class="voice-tag tag-wav">WAV</div>
                    <button onclick="playVoicePreview('wav', ${esc(JSON.stringify(item.name))}, event)" class="play-btn" title="Ouvir Preview"><span>▶</span></button>
                </div>
                <div style="font-weight: 600; font-size: 0.8rem;">${esc(item.name)}</div>
            </div>
        `).join('');
    }

    // Render Fusion History Grid
    const historyGrid = document.getElementById('fusion-history-grid');
    if (historyGrid) {
        if (xttsData.fused.length === 0) {
            historyGrid.innerHTML = '<div style="color: var(--muted); padding: 1rem; font-size: 0.8rem;">Nenhuma fusão gerada ainda.</div>';
        } else {
            historyGrid.innerHTML = xttsData.fused.map(item => `
                <div class="voice-card">
                    <div style="display: flex; justify-content: space-between; align-items: start;">
                        <div class="voice-tag tag-fused">FUSED</div>
                        <button onclick="playVoicePreview('fused', ${esc(JSON.stringify(item.name))}, event)" class="play-btn" title="Ouvir Preview"><span>▶</span></button>
                    </div>
                    <div style="font-weight: 600; font-size: 0.8rem;">${esc(item.name)}</div>
                    <button onclick="window.lastFusedName=${esc(JSON.stringify(item.name))}; useFusionVoice()" style="margin-top:0.8rem; width:100%; padding:0.4rem; font-size:0.7rem; background:rgba(124,58,237,0.1); border:1px solid var(--purple); color:#a78bfa; border-radius:6px; cursor:pointer;">✅ Usar</button>
                </div>
            `).join('');
        }
    }

    // Populate Youtube target voice
    const ytTarget = document.getElementById('yt-target-voice');
    if (ytTarget) {
        const currentVal = ytTarget.value;
        ytTarget.innerHTML = '<option value=""> Nenhuma (Extrair qualquer fala humana) </option>' +
            xttsData.voices.map(v => `<option value="${esc(v.file)}">${esc(v.name)}</option>`).join('');
        ytTarget.value = currentVal;
    }
}

function selectVoice(target, name) {
    if (target === 'tts') {
        xttsData.selectedTTS = name;
    } else if (target === 'fusionA') {
        xttsData.selectedFusionA = name;
    } else if (target === 'fusionB') {
        xttsData.selectedFusionB = name;
    } else if (target === 'fusionMany') {
        if (xttsData.selectedFusionMany[name]) {
            delete xttsData.selectedFusionMany[name];
        } else {
            xttsData.selectedFusionMany[name] = true;
        }
    }
    renderVoiceGrids();
}

let currentAudioPreview = null;
let currentAudioUrl = null;
let previewRequest = 0;
function getPreviewPlayer() {
    let player = document.getElementById('voice-preview-player');
    if (!player) {
        const panel = document.createElement('section');
        panel.setAttribute('aria-label', 'Ouvir voz selecionada');
        panel.style.cssText = 'position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:9999;padding:12px;background:var(--bg,#171923);border:1px solid var(--muted,#666);border-radius:12px;width:min(480px,calc(100vw - 32px));box-sizing:border-box';
        const label = document.createElement('div');
        label.id = 'voice-preview-label';
        label.style.cssText = 'margin-bottom:8px;overflow-wrap:anywhere';
        player = document.createElement('audio');
        player.id = 'voice-preview-player';
        player.controls = true;
        player.preload = 'auto';
        player.style.width = '100%';
        panel.append(label, player);
        document.body.append(panel);
    }
    return player;
}
// Only one visible player speaks at a time, including generated audio.
document.addEventListener('play', (event) => {
    if (event.target.tagName !== 'AUDIO') return;
    document.querySelectorAll('audio').forEach(audio => {
        if (audio !== event.target) audio.pause();
    });
}, true);
async function playVoicePreview(type, name, event) {
    if (event) event.stopPropagation();
    const request = ++previewRequest;
    const player = getPreviewPlayer();
    player.pause();
    document.getElementById('voice-preview-label').textContent = 'Carregando: ' + name;
    try {
        const response = await fetch(`${xttsApi}/voices/play/${type}/${encodeURIComponent(name)}`);
        if (!response.ok) throw new Error('Preview indisponivel');
        const blob = await response.blob();
        if (request !== previewRequest) return;
        player.removeAttribute('src');
        player.load();
        if (currentAudioUrl) URL.revokeObjectURL(currentAudioUrl);
        currentAudioUrl = URL.createObjectURL(blob);
        currentAudioPreview = player;
        player.src = currentAudioUrl;
        document.getElementById('voice-preview-label').textContent = name;
        try {
            await player.play();
        } catch (error) {
            showToast('Use o player para iniciar a reproducao.');
        }
    } catch(e) {
        if (request !== previewRequest) return;
        document.getElementById('voice-preview-label').textContent = 'Preview indisponivel: ' + name;
        showToast('Arquivo de audio indisponivel para preview.');
    }
}

// --- TTS ---
async function synthesize() {
    const text = document.getElementById('tts-text').value.trim();
    if (!text) return showToast("Digite um texto!");
    if (!xttsData.selectedTTS) return showToast("Selecione uma voz!");

    const btn = document.getElementById('btn-synthesize');
    btn.disabled = true;
    btn.innerHTML = "<span>⏳ Processando...</span>";

    const t0 = Date.now();
    const item = [...xttsData.voices, ...xttsData.fused].find(i => i.name === xttsData.selectedTTS);
    const endpoint = item.type === 'fused' ? '/synthesize_fused' : '/synthesize';
    // Presets de voz do Rei — enviados ao backend em /synthesize e /synthesize_fused.
    // Sem isto o servidor cai nos defaults (rep=2.0), que produz artefato e voz robotica.
    /* Medido em 2026-08-09 contra a referencia do Pai, 10 amostras por config,
       formante F1 da vogal medido com Whisper local:
         temp 0.72 (antigo) -> F1 medio 416 Hz, 1 acerto em 10
         temp 0.30 (agora)  -> F1 medio 449 Hz, 2 acertos em 9
         temp 0.15          -> F1 medio 328 Hz, 0 acertos  (temperatura baixa demais PIORA)
       O ganho de pronuncia e pequeno e esta dentro do ruido; o que muda de
       verdade e o tom, que fica mais contido. Foi este o parametro do audio
       que o Pai aprovou. Nao baixar mais que 0.30. */
    const VOICE_PRESETS = {
        natural:    { temperature: 0.85, top_k: 60, top_p: 0.92, repetition_penalty: 1.05 },
        expressivo: { temperature: 0.88, top_k: 55, top_p: 0.90, repetition_penalty: 1.00 },
        controlado: { temperature: 0.30, top_k: 30, top_p: 0.80, repetition_penalty: 1.20 }
    };
    const presetEl = document.getElementById('tts-preset');
    const presetName = presetEl ? presetEl.value : 'controlado';
    const gen = VOICE_PRESETS[presetName] || VOICE_PRESETS.controlado;
    const lang = document.getElementById('tts-lang').value;

    const body = item.type === 'fused'
        ? { text, embedding_name: item.name, language: lang, ...gen }
        : { text, speaker_wav: item.path, language: lang, ...gen };
    console.log('[Celia] preset=' + presetName, gen);

    try {
        const r = await fetch(`${xttsApi}${endpoint}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });

        if (!r.ok) throw new Error("Erro na síntese");

        const blob = await r.blob();
        const url = URL.createObjectURL(blob);
        const player = document.getElementById('audio-player');
        player.src = url;
        document.getElementById('tts-result').style.display = 'block';
        document.getElementById('tts-time').innerText = `${Date.now() - t0}ms`;
        player.play();
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = "<span>⚡ Gerar Áudio</span>";
    }
}

// --- Fusion ---
function buildFusionVariantWeights(count, variantIndex) {
    const base = Array(count).fill(1);
    if (count === 2) {
        const presets = [[70, 30], [30, 70], [55, 45], [45, 55], [50, 50]];
        return presets[variantIndex % presets.length];
    }
    base[variantIndex % count] = 3;
    base[(variantIndex + 1) % count] = 2;
    return base;
}

async function fuseVoices() {
    const selected = Object.keys(xttsData.selectedFusionMany);
    if (selected.length < 2) return showToast("Selecione pelo menos duas vozes!");
    const name = document.getElementById('fusion-name').value.trim();
    if (!name) return showToast("Dê um nome à nova voz!");
    let phrase = document.getElementById('fusion-phrase').value.trim();
    if (!phrase) phrase = "Olá, esta é minha nova voz criada por fusão neural.";

    const btn = document.getElementById('btn-fuse');
    btn.disabled = true;
    btn.innerHTML = `<span>Gerando 5 variações...</span>`;

    try {
        for (let i = 0; i < 5; i++) {
            btn.innerHTML = `<span>Gerando variação ${i + 1}/5...</span>`;
            const variantName = `${name}_v${i + 1}`;
            const r = await fetch(`${xttsApi}/voices/fuse_many`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    voices: selected.map(v => `${v}.wav`),
                    weights: buildFusionVariantWeights(selected.length, i),
                    name: variantName,
                    preview_text: phrase,
                    preview_language: "pt"
                })
            });

            if (!r.ok) {
                const err = await r.json();
                throw new Error(err.detail || "Erro na fusão");
            }
        }

        showToast("5 variações de voz criadas com sucesso!");
        window.lastFusedName = `${name}_v1`;
        loadData();
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = "<span>Gerar 5 Variações</span>";
    }
}

function useFusionVoice() {
    if (!window.lastFusedName) return;
    switchTab('tts');
    setTimeout(() => {
        const allItems = [...xttsData.voices, ...xttsData.fused];
        const found = allItems.find(i => i.name === window.lastFusedName);
        if (found) {
            xttsData.selectedTTS = window.lastFusedName;
            renderVoiceGrids();
            showToast(`✅ Voz "${window.lastFusedName}" selecionada!`);
        }
    }, 500);
}

// --- Biometria ---
async function loadBiometryUsers() {
    try {
        const r = await fetch(`${xttsApi}/biometry/users`);
        const data = await r.json();

        // Só atualiza se a lista de usuários mudar
        const currentUsersHash = JSON.stringify(data.users);
        if (xttsData.lastUsersHash === currentUsersHash) return;
        xttsData.lastUsersHash = currentUsersHash;

        xttsData.biometryUsers = data.users;

        // Popula lista de tags (biometria)
        const list = document.getElementById('bio-user-list');
        if (list) {
            list.innerHTML = data.users.map(u => `
                <div style="background: rgba(124, 58, 237, 0.1); padding: 0.5rem 1rem; border-radius: 100px; font-size: 0.7rem; border: 1px solid var(--purple-glow);">
                    ${esc(u.name)}
                    <span style="margin-left: 0.5rem; cursor: pointer; color: #ef4444;" onclick="deleteBiometry(${esc(JSON.stringify(u.name))})">×</span>
                </div>
            `).join('');
        }

        // Popula dropdown do Isolador (Apenas Biometria)
        const isoSelect = document.getElementById('iso-user-name');
        if (isoSelect) {
            const currentVal = isoSelect.value;
            isoSelect.innerHTML = '<option value="">Selecione um locutor...</option>' +
                data.users.map(u => `<option value="${esc(u.name)}">${esc(u.name)}</option>`).join('');
            isoSelect.value = currentVal;
        }

        // Popula dropdown do YouTube (WAVs + Biometrias)
        const ytTarget = document.getElementById('yt-target-voice');
        if (ytTarget) {
            const currentVal = ytTarget.value;
            let options = '<option value=""> Nenhuma (Extrair qualquer fala humana) </option>';

            // Adiciona WAVs
            options += '<optgroup label="Biblioteca WAV">';
            options += xttsData.voices.map(v => `<option value="${esc(v.file)}">${esc(v.name)}</option>`).join('');
            options += '</optgroup>';

            // Adiciona Biometrias
            if (data.users.length > 0) {
                options += '<optgroup label="Biometrias Salvas">';
                options += data.users.map(u => `<option value="${esc(u.name)}.pkl">${esc(u.name)}</option>`).join('');
                options += '</optgroup>';
            }

            ytTarget.innerHTML = options;
            ytTarget.value = currentVal;
        }
    } catch(e) {}
}

async function registerBiometry() {
    const name = document.getElementById('bio-reg-name').value.trim();
    const file = document.getElementById('bio-reg-file').files[0];
    if (!name || !file) return showToast("Preencha nome e selecione áudio!");

    const formData = new FormData();
    formData.append('user_name', name);
    formData.append('file', file);

    try {
        const r = await fetch(`${xttsApi}/biometry/register`, { method: 'POST', body: formData });
        if (r.ok) {
            showToast("✅ Usuário registrado!");
            loadBiometryUsers();
        }
    } catch(e) { showToast("Erro no registro"); }
}

async function identifyVoice() {
    const file = document.getElementById('bio-file').files[0];
    if (!file) return;

    document.getElementById('radar-line').style.display = 'block';
    document.getElementById('radar-status').innerHTML = "<div>🔍 Analisando...</div>";

    const formData = new FormData();
    formData.append('file', file);

    try {
        const r = await fetch(`${xttsApi}/biometry/identify`, { method: 'POST', body: formData });
        const data = await r.json();

        document.getElementById('bio-result').style.display = 'block';
        document.getElementById('bio-match-name').innerText = data.best_match.toUpperCase();
        document.getElementById('bio-match-conf').innerText = `Confiança: ${data.confidence}%`;

        if (data.identified) {
            document.getElementById('bio-match-name').parentElement.style.borderColor = 'var(--cyan)';
        } else {
            document.getElementById('bio-match-name').innerText = "DESCONHECIDO";
            document.getElementById('bio-match-name').parentElement.style.borderColor = '#ef4444';
        }
    } catch(e) { showToast("Erro na análise"); }
    finally {
        document.getElementById('radar-line').style.display = 'none';
        document.getElementById('radar-status').innerHTML = "<div>🎙️</div><div style='font-size:0.8rem; color:var(--muted);'>Análise Completa</div>";
    }
}

async function isolateVoice() {
    const userName = document.getElementById('iso-user-name').value;
    const file = document.getElementById('iso-file').files[0];
    const confidence = document.getElementById('iso-confidence').value;

    if (!userName || !file) return showToast("Selecione o locutor e o arquivo de áudio!");

    const btn = document.getElementById('btn-isolate');
    btn.disabled = true;
    btn.innerHTML = "<span>⏳ Isolando Voz...</span>";

    const formData = new FormData();
    formData.append('user_name', userName);
    formData.append('file', file);
    formData.append('confidence_target', confidence);

    try {
        const r = await fetch(`${xttsApi}/biometry/isolate`, {
            method: 'POST',
            body: formData
        });

        if (!r.ok) throw new Error("Erro no isolamento");

        const blob = await r.blob();
        const url = URL.createObjectURL(blob);
        const player = document.getElementById('iso-player');
        player.src = url;
        document.getElementById('iso-result').style.display = 'block';
        player.play();
        showToast("✅ Voz isolada com sucesso!");
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = "<span>🚀 Isolar Voz</span>";
    }
}

async function deleteBiometry(name) {
    if(!confirm(`Excluir biometria de ${name}?`)) return;
    try {
        await fetch(`${xttsApi}/biometry/${name}`, { method: 'DELETE' });
        loadBiometryUsers();
    } catch(e) {}
}

function audioTreatmentPreviewUrl(path, kind) {
    if (!path) return "";
    const fileName = path.split(/[\\/]/).pop().replace(/\.wav$/i, "");
    return `${xttsApi}/audio_treatment/play/${kind}/${encodeURIComponent(fileName)}?t=${Date.now()}`;
}

function resetAudioTreatmentPreviews(prefix) {
    const box = document.getElementById(`${prefix}-treatment-preview`);
    const voice = document.getElementById(`${prefix}-voice-preview`);
    const background = document.getElementById(`${prefix}-background-preview`);
    [voice, background].forEach(audio => {
        if (!audio) return;
        audio.pause();
        audio.removeAttribute('src');
        audio.load();
    });
    if (box) box.style.display = "none";
}

function showAudioTreatmentPreviews(prefix, data) {
    const box = document.getElementById(`${prefix}-treatment-preview`);
    const voice = document.getElementById(`${prefix}-voice-preview`);
    const background = document.getElementById(`${prefix}-background-preview`);
    if (!box || !voice || !background || !data.used_audio_treatment) {
        resetAudioTreatmentPreviews(prefix);
        return;
    }
    voice.src = audioTreatmentPreviewUrl(data.voice_or_singing_path, "voz_ou_canto");
    background.src = audioTreatmentPreviewUrl(data.background_or_track_path, "fundo_ou_trilha");
    voice.load();
    background.load();
    box.style.display = "block";
}

async function downloadAudioTreatmentResult(data, kind, suffix) {
    const url = audioTreatmentPreviewUrl(
        kind === "voz_ou_canto" ? data.voice_or_singing_path : data.background_or_track_path,
        kind
    );
    if (!url) return;
    const response = await fetch(url);
    if (!response.ok) throw new Error("Falha ao baixar audio tratado");
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objectUrl;
    a.download = `${data.name || 'audio'}_${suffix}.wav`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

// --- Biblioteca ---
async function uploadVoice() {
    resetAudioTreatmentPreviews("upload");
    const input = document.getElementById('lib-upload');
    const file = input.files[0];
    if (!file) return;
    const name = document.getElementById('lib-upload-name').value.trim();
    const formData = new FormData();
    formData.append('file', file);
    if (name) formData.append('name', name);
    if (document.getElementById('lib-separate-audio').checked) {
        formData.append('separate_audio', 'true');
    }

    showToast("⏳ Convertendo e salvando na Biblioteca...");
    try {
        const r = await fetch(`${xttsApi}/voices/upload`, { method: 'POST', body: formData });
        if (r.ok) {
            showToast("✅ Arquivo importado e salvo!");
            const data = await r.json();
            showAudioTreatmentPreviews("upload", data);
            document.getElementById('lib-upload-name').value = '';
            input.value = '';
            loadData();
        } else {
            const err = await r.json();
            showToast("Erro: " + err.detail);
        }
    } catch(e) { showToast("Erro no upload"); }
}

async function convertAudio(saveToLib = false) {
    resetAudioTreatmentPreviews("library");
    const input = document.getElementById('conv-file');
    const file = input.files[0];
    if (!file) return showToast("Selecione um arquivo!");
    const format = document.getElementById('conv-format').value;
    const speed = document.getElementById('conv-speed').value;
    const name = document.getElementById('conv-name').value.trim();

    const formData = new FormData();
    formData.append('file', file);
    formData.append('format', format);
    formData.append('speed', speed);
    if (saveToLib) formData.append('save_to_library', 'true');
    if (name) formData.append('custom_name', name);
    const separateAudio = document.getElementById('conv-separate-audio').checked;
    if (separateAudio) {
        formData.append('separate_audio', 'true');
    }

    showToast(saveToLib ? "⏳ Processando e salvando..." : (separateAudio ? "⏳ Separando e baixando..." : "⏳ Convertendo..."));
    try {
        const r = await fetch(`${xttsApi}/convert`, { method: 'POST', body: formData });
        if (r.ok) {
            if (saveToLib) {
                const data = await r.json();
                showAudioTreatmentPreviews("library", data);
                showToast("✅ Arquivo salvo no acervo!");
                loadData();
                document.getElementById('conv-name').value = '';
                input.value = '';
            } else if (separateAudio) {
                const data = await r.json();
                showAudioTreatmentPreviews("library", data);
                await downloadAudioTreatmentResult(data, "voz_ou_canto", "voz_ou_canto");
                await downloadAudioTreatmentResult(data, "fundo_ou_trilha", "fundo_ou_trilha");
                showToast("Voz/canto e fundo/trilha baixados!");
                input.value = '';
            } else {
                const blob = await r.blob();
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = name ? `${name}.${format}` : `converted.${format}`;
                a.click();
                showToast("✅ Download iniciado!");
                input.value = '';
            }
        } else {
            const err = await r.json();
            showToast("Erro: " + err.detail);
        }
    } catch(e) { showToast("Erro na conversão"); }
}

function updateTrimDisplay() {
    const disp = document.getElementById('trim-display');
    if (disp) {
        disp.innerText = `⏳ Seleção: ${trimStart.toFixed(2)}s até ${trimEnd.toFixed(2)}s`;
    }
}

async function trimAudio() {
    const file = document.getElementById('trim-file').files[0];
    if (!file) return showToast("Selecione um arquivo de áudio ou vídeo!");
    const name = document.getElementById('trim-name').value.trim();
    const useVad = document.getElementById('trim-vad').checked;
    const action = document.getElementById('trim-action').value;

    const formData = new FormData();
    formData.append('file', file);
    formData.append('start_time', trimStart.toFixed(2));
    formData.append('end_time', trimEnd.toFixed(2));
    if (name) formData.append('custom_name', name);
    if (useVad) formData.append('remove_silence', 'true');
    if (action) formData.append('action_type', action);

    showToast("⏳ Processando e limpando o áudio...");
    try {
        const r = await fetch(`${xttsApi}/convert/trim`, { method: 'POST', body: formData });
        if (r.ok) {
            showToast("✅ Áudio cortado com sucesso!");
            loadData();
            document.getElementById('trim-name').value = '';
        } else {
            const err = await r.json();
            showToast("Erro: " + err.detail);
        }
    } catch(e) { showToast("Erro no corte"); }
}

// --- Timeline Visual do Cortador ---
let trimAudioBuffer = null;
let trimDuration = 0;
let trimStart = 0;
let trimEnd = 0;
let isDraggingTrim = false;
let dragHandle = null;
let animationFrameId = null;

const trimPlayer = document.getElementById('trim-audio-player');
const trimCanvas = document.getElementById('trim-canvas');

trimPlayer.addEventListener('play', () => { drawWaveform(); });
trimPlayer.addEventListener('seeked', () => { drawWaveform(); });

document.getElementById('trim-file').addEventListener('change', async function(e) {
    const file = e.target.files[0];
    if (!file) return;

    const url = URL.createObjectURL(file);
    trimPlayer.src = url;

    const arrayBuffer = await file.arrayBuffer();
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    try {
        trimAudioBuffer = await ctx.decodeAudioData(arrayBuffer);
        trimDuration = trimAudioBuffer.duration;
        trimStart = 0;
        trimEnd = trimDuration;

        updateTrimDisplay();
        drawWaveform();
    } catch (err) {
        showToast("Erro ao gerar gráfico visual do áudio.");
    }
});

function drawWaveform() {
    if (!trimAudioBuffer) return;
    const width = trimCanvas.width;
    const height = trimCanvas.height;
    const ctx = trimCanvas.getContext('2d');

    ctx.clearRect(0, 0, width, height);

    const data = trimAudioBuffer.getChannelData(0);
    const step = Math.ceil(data.length / width);
    const amp = height / 2;

    ctx.fillStyle = '#4b5563';
    for (let i = 0; i < width; i++) {
        let min = 1.0;
        let max = -1.0;
        for (let j = 0; j < step; j++) {
            const datum = data[(i * step) + j];
            if (datum < min) min = datum;
            if (datum > max) max = datum;
        }
        ctx.fillRect(i, (1 + min) * amp, 1, Math.max(1, (max - min) * amp));
    }

    const startX = (trimStart / trimDuration) * width;
    const endX = (trimEnd / trimDuration) * width;

    ctx.fillStyle = 'rgba(34, 211, 238, 0.25)';
    ctx.fillRect(startX, 0, endX - startX, height);

    ctx.fillStyle = '#22d3ee';
    ctx.fillRect(startX - 2, 0, 4, height);
    ctx.fillRect(endX - 2, 0, 4, height);

    if (trimDuration > 0) {
        const playX = (trimPlayer.currentTime / trimDuration) * width;
        ctx.fillStyle = '#ef4444';
        ctx.fillRect(playX - 1, 0, 2, height);
    }

    if (!trimPlayer.paused) {
        animationFrameId = requestAnimationFrame(drawWaveform);
    }
}

trimCanvas.addEventListener('mousemove', (e) => {
    if (!trimAudioBuffer) return;
    const rect = trimCanvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const time = (x / rect.width) * trimDuration;

    if (!dragHandle) {
        const startHover = Math.abs(time - trimStart) < (trimDuration * 0.02);
        const endHover = Math.abs(time - trimEnd) < (trimDuration * 0.02);
        if (startHover || endHover) trimCanvas.style.cursor = 'ew-resize';
        else trimCanvas.style.cursor = 'crosshair';
    }

    if (dragHandle === 'start') {
        trimStart = Math.min(time, trimEnd - 0.1);
        trimStart = Math.max(0, trimStart);
        updateTrimDisplay();
        drawWaveform();
    } else if (dragHandle === 'end') {
        trimEnd = Math.max(time, trimStart + 0.1);
        trimEnd = Math.min(trimDuration, trimEnd);
        updateTrimDisplay();
        drawWaveform();
    } else if (dragHandle === 'new_start') {
        trimStart = parseFloat(trimCanvas.getAttribute('data-drag-start'));
        trimEnd = time;
        dragHandle = 'new';
        updateTrimDisplay();
        drawWaveform();
    } else if (dragHandle === 'new') {
        trimEnd = time;
        updateTrimDisplay();
        drawWaveform();
    }
});

trimCanvas.addEventListener('mousedown', (e) => {
    if (!trimAudioBuffer) return;
    const rect = trimCanvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const time = (x / rect.width) * trimDuration;

    const startHover = Math.abs(time - trimStart) < (trimDuration * 0.02);
    const endHover = Math.abs(time - trimEnd) < (trimDuration * 0.02);

    if (startHover) {
        dragHandle = 'start';
    } else if (endHover) {
        dragHandle = 'end';
    } else {
        trimPlayer.currentTime = time;
        drawWaveform();
        dragHandle = 'new_start';
        trimCanvas.setAttribute('data-drag-start', time);
    }
});

window.addEventListener('mouseup', () => {
    if (dragHandle === 'new_start') {
        dragHandle = null;
    } else if (dragHandle === 'new') {
        if (trimStart > trimEnd) {
            let temp = trimStart; trimStart = trimEnd; trimEnd = temp;
        }
        dragHandle = null;
    } else {
        dragHandle = null;
    }
    if(trimAudioBuffer) updateTrimDisplay();
});

// ─── Lab de Criação ──────────────────────────────────────────────────

// Estado interno dos parâmetros do lab
const labParams = { gender: 50, age: 35, pitch: 50, expr: 50, speed: 50 };
let lastCreatedName = null;

// Mapas de label para cada parâmetro
const labelMaps = {
    gender: [[0,20,'♀ Muito Feminino'],[20,40,'♀ Feminino'],[40,60,'Neutro'],[60,80,'♂ Masculino'],[80,100,'♂ Muito Masculino']],
    age:    [[0,20,'🧒 Jovem'],[20,40,'🧒 Adolescente'],[40,60,'🧑 Adulto'],[60,80,'👨 Maduro'],[80,100,'👴 Idoso']],
    pitch:  [[0,20,'🔊 Muito Agudo'],[20,40,'🔊 Agudo'],[40,60,'🎵 Médio'],[60,80,'🔉 Grave'],[80,100,'🔉 Muito Grave']],
    expr:   [[0,20,'😐 Monotônico'],[20,40,'😐 Neutro'],[40,60,'🙂 Balanceado'],[60,80,'😊 Expressivo'],[80,100,'🎭 Dramático']],
    speed:  [[0,20,'🐢 Muito Lento'],[20,40,'🐢 Lento'],[40,60,'⚡ Normal'],[60,80,'🐇 Rápido'],[80,100,'🐇 Muito Rápido']]
};

function getLabel(param, value) {
    for (const [lo, hi, label] of labelMaps[param]) {
        if (value >= lo && value <= hi) return label;
    }
    return '';
}

function updateSlider(param, value) {
    labParams[param] = parseInt(value);
    // Atualiza label
    const labelEl = document.getElementById(`val-${param}`);
    if (labelEl) labelEl.innerText = getLabel(param, parseInt(value));
    // Anima DNA
    animateDNA();
}

function animateDNA() {
    const vals = [
        labParams.gender, labParams.age, labParams.pitch, labParams.expr, labParams.speed,
        (labParams.gender + labParams.pitch) / 2,
        (labParams.age + labParams.expr) / 2,
        (labParams.pitch + labParams.speed) / 2,
        (labParams.gender + labParams.age) / 2,
        (labParams.expr + labParams.speed) / 2,
    ];
    vals.forEach((v, i) => {
        const bar = document.getElementById(`dna-${i}`);
        if (bar) bar.style.height = Math.max(6, Math.round(v * 0.54 + 6)) + 'px';
    });
}

async function createVoice() {
    const name = document.getElementById('create-name').value.trim();
    if (!name) return showToast('⚠️ Dê um nome à voz!');
    const previewText = document.getElementById('create-preview-text').value.trim()
        || 'Olá, esta é minha nova voz criada diretamente da matriz neural.';
    const lang = document.getElementById('create-lang').value;

    const btn = document.getElementById('btn-create-voice');
    btn.disabled = true;
    btn.innerHTML = '<span>⏳ Criando voz…</span>';

    try {
        const payload = {
            name: name,
            gender:         labParams.gender  / 100,
            age:            labParams.age     / 100,
            pitch:          labParams.pitch   / 100,
            expressiveness: labParams.expr    / 100,
            speed:          labParams.speed   / 100,
            preview_text:   previewText,
            preview_language: lang
        };

        const r = await fetch(`${xttsApi}/voices/generate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (!r.ok) {
            const err = await r.json();
            throw new Error(err.detail || 'Erro no servidor');
        }

        const data = await r.json();
        lastCreatedName = data.name;

        // Montar resumo do DNA
        const summary = `
            <b>Voz ${esc(data.name)}</b><br>
            ⚤ Gênero: <b>${getLabel('gender', labParams.gender)}</b><br>
            🕰️ Idade: <b>${getLabel('age', labParams.age)}</b><br>
            🎵 Tom: <b>${getLabel('pitch', labParams.pitch)}</b><br>
            ✨ Expressividade: <b>${getLabel('expr', labParams.expr)}</b><br>
            ⚡ Velocidade: <b>${getLabel('speed', labParams.speed)}</b>
        `;
        document.getElementById('create-dna-summary').innerHTML = summary;

        // Buscar preview do servidor para reproduzir
        const previewR = await fetch(`${xttsApi}/synthesize_fused`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: previewText, embedding_name: data.name, language: lang })
        });
        if (previewR.ok) {
            const blob = await previewR.blob();
            const url = URL.createObjectURL(blob);
            const audio = document.getElementById('create-audio');
            audio.src = url;
            audio.play();
        }

        document.getElementById('create-result').style.display = 'block';
        showToast(`🎉 Voz "${data.name}" criada com sucesso!`);
        loadData(); // Atualiza lista global de vozes

    } catch(e) {
        showToast('❌ Erro: ' + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span>🧪 Criar e Ouvir Voz</span>';
    }
}

function useCreatedVoice() {
    if (!lastCreatedName) return;
    switchTab('tts');
    // Espera o grid atualizar e seleciona a voz
    setTimeout(() => {
        const allItems = [...xttsData.voices, ...xttsData.fused];
        const found = allItems.find(i => i.name === lastCreatedName);
        if (found) {
            xttsData.selectedTTS = lastCreatedName;
            renderVoiceGrids();
            showToast(`✅ Voz "${lastCreatedName}" selecionada!`);
        }
    }, 500);
}

async function downloadYoutubeVoice() {
    const url = document.getElementById('yt-url').value.trim();
    const name = document.getElementById('yt-name').value.trim() || 'minha_voz';
    const duration = parseInt(document.getElementById('yt-duration').value) || 60;
    const targetVoice = document.getElementById('yt-target-voice').value;

    if (!url) return showToast("Insira a URL do YouTube!");

    const btn = document.getElementById('btn-yt-download');
    btn.disabled = true;
    btn.innerHTML = "<span>⏳ Processando (Pode demorar vários minutos)...</span>";

    try {
        const r = await fetch(`${xttsApi}/voices/download_yt`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                url: url,
                name: name,
                max_duration: duration,
                target_voice: targetVoice ? targetVoice : null,
                similarity_threshold: parseFloat(document.getElementById('yt-similarity').value) / 100,
                separate_audio: document.getElementById('yt-separate-audio').checked
            })
        });

        if (!r.ok) {
            const err = await r.json();
            throw new Error(err.detail || "Erro ao processar");
        }

        const data = await r.json();
        showAudioTreatmentPreviews("yt", data);
        showToast(`Voz salva com sucesso: ${data.name} (${data.duration_seconds}s)`);
        loadData(); // Atualiza a lista
        switchTab('tts'); // Muda pra tab de síntese
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = "<span>📥 Baixar e Extrair Voz</span>";
    }
}

async function downloadYoutubeRaw() {
    const url = document.getElementById('ytdl-url').value.trim();
    if (!url) return showToast("Insira a URL do YouTube!");

    const formatEl = document.querySelector('input[name="ytdl-format"]:checked');
    const format = formatEl ? formatEl.value : 'mp3';

    const btn = document.getElementById('btn-ytdl');
    const originalHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span>⏳ Baixando ${format.toUpperCase()}...</span>`;

    try {
        const r = await fetch(`${xttsApi}/youtube/raw`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url: url, format: format })
        });

        if (!r.ok) {
            let detail = "Erro no download";
            try { detail = (await r.json()).detail || detail; } catch(_) {}
            throw new Error(detail);
        }

        let filename = `youtube.${format}`;
        const disp = r.headers.get('Content-Disposition') || '';
        const m = disp.match(/filename="?([^"]+)"?/);
        if (m) filename = m[1];

        const blob = await r.blob();
        const downloadUrl = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = downloadUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(downloadUrl);
        showToast(`✅ ${filename} baixado!`);
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalHtml;
    }
}

async function generateCreativeSample() {
    const input = document.getElementById('creative-file');
    const file = input.files[0];
    if (!file) return showToast("Selecione um arquivo de áudio!");

    const name = document.getElementById('creative-name').value.trim();
    const saveLib = document.getElementById('creative-save-lib').checked;
    const pollutionLevel = document.getElementById('creative-pollution-level').value || 'none';
    const removeVocals = document.getElementById('creative-remove-vocals').checked;
    const mixFile = document.getElementById('creative-mix-file').files[0];
    const mixAmount = parseInt(document.getElementById('creative-mix-amount').value, 10) / 100;
    const remixEffect = document.getElementById('creative-remix-effect').value || 'none';

    const formData = new FormData();
    formData.append('file', file);
    if (name) formData.append('custom_name', name);
    if (saveLib) formData.append('save_to_library', 'true');
    formData.append('pollution_level', pollutionLevel);
    if (removeVocals) formData.append('remove_vocals', 'true');
    if (mixFile && mixAmount > 0) {
        formData.append('mix_file', mixFile);
        formData.append('mix_amount', String(mixAmount));
    }
    if (remixEffect && remixEffect !== 'none') {
        formData.append('remix_effect', remixEffect);
    }

    const btn = document.getElementById('btn-creative');
    const originalHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = "<span>⏳ Processando pipeline (time/pitch/EQ/loop/reverb)...</span>";

    const t0 = Date.now();
    try {
        const r = await fetch(`${xttsApi}/creative/sample`, { method: 'POST', body: formData });
        if (!r.ok) {
            let detail = "Erro no pipeline";
            try { detail = (await r.json()).detail || detail; } catch(_) {}
            throw new Error(detail);
        }

        let meta = null;
        let blob;

        if (saveLib) {
            const data = await r.json();
            meta = data;
            // Recarrega o áudio salvo pra preview
            const playRes = await fetch(`${xttsApi}/voices/play/wav/${encodeURIComponent(data.name)}`);
            if (playRes.ok) blob = await playRes.blob();
            showToast(`✅ Sample salvo na biblioteca: ${data.name}`);
            loadData();
        } else {
            const metaHeader = r.headers.get('X-Sample-Meta');
            if (metaHeader) {
                try { meta = JSON.parse(metaHeader); } catch(_) {}
            }
            blob = await r.blob();

            // Trigger download automático
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = name ? `${name}.wav` : `creative_sample_${Date.now()}.wav`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast("✅ Sample baixado!");
        }

        if (blob) {
            const previewUrl = URL.createObjectURL(blob);
            const player = document.getElementById('creative-audio');
            player.src = previewUrl;
            document.getElementById('creative-result').style.display = 'block';
            document.getElementById('creative-time').innerText = `${Date.now() - t0}ms`;
        }

        if (meta) {
            let pollutionLine = '';
            if (meta.pollution_mode && meta.pollution_mode.enabled) {
                const p = meta.pollution_mode;
                const level = p.level || 'extreme';
                const icon = level === 'ultra' ? '💀' : '☢️';
                const color = level === 'ultra' ? '#ef4444' : '#f59e0b';
                const label = level === 'ultra' ? 'Ultra Poluído' : 'Poluição';
                let extra = '';
                if (p.wow_flutter) {
                    extra += `<br><b style="color: ${color};">↳ Wow/Flutter:</b> wow ${p.wow_flutter.wow_hz}Hz / flutter ${p.wow_flutter.flutter_hz}Hz`;
                }
                if (p.tape_dropouts) {
                    extra += `<br><b style="color: ${color};">↳ Dropouts:</b> ${p.tape_dropouts.rate_per_sec}/s, atten ${p.tape_dropouts.attenuation}`;
                }
                pollutionLine = `<br><b style="color: ${color};">${icon} ${label}:</b> bitcrush ${p.bitcrush_target_sr_hz}Hz/${p.bitcrush_bits}-bit + chorus fb ${p.phase_smearing.feedback}${extra}`;
            }
            const vocalsLine = meta.vocals_removed
                ? `<b style="color: var(--pink);">🎤❌ Voz removida</b> (instrumental isolada) &nbsp;|&nbsp; `
                : '';
            const mixLine = (meta.mix_layer && meta.mix_layer.enabled)
                ? `<br><b style="color: #22d3ee;">🎚️ Mix layer:</b> ${(meta.mix_layer.amount*100).toFixed(0)}% do 2º áudio`
                : '';
            let remixLine = '';
            if (meta.remix_effect && meta.remix_effect.effect && meta.remix_effect.effect !== 'none') {
                const labels = {
                    sped_up: '⏩ Sped Up', nightcore: '🌙 Nightcore', slowed: '🐢 Slowed',
                    slowed_reverb: '🌊 Slowed+Reverb', chipmunk: '🐿️ Chipmunk',
                    demonic: '👹 Demonic', '8d': '🎧 8D Audio', reverse: '◀️ Reverse',
                    phonk: '💜 Phonk Drift'
                };
                const lbl = labels[meta.remix_effect.effect] || meta.remix_effect.effect;
                remixLine = `<br><b style="color: #a78bfa;">🔄 Remix:</b> ${lbl}`;
            }
            document.getElementById('creative-meta').innerHTML = `
                ${vocalsLine}<b style="color: var(--cyan);">Tempo:</b> ${meta.tempo_change_pct}% &nbsp;|&nbsp;
                <b style="color: var(--pink);">Pitch:</b> ${meta.pitch_semitones > 0 ? '+' : ''}${meta.pitch_semitones} semitom<br>
                <b style="color: #a78bfa;">EQ:</b> HPF ${meta.highpass_hz}Hz / LPF ${meta.lowpass_hz}Hz<br>
                <b style="color: var(--cyan);">Loop:</b> ${meta.loop_seconds}s (a partir de ${meta.loop_start_seconds}s)<br>
                <b style="color: var(--pink);">Texturização:</b> drive ${meta.saturation_drive}× / reverb ${(meta.reverb_wet*100).toFixed(0)}% wet<br>
                <b style="color: #fbbf24;">Noise:</b> ${meta.noise_type} ${(meta.noise_mix*100).toFixed(0)}%${pollutionLine}${remixLine}${mixLine}<br>
                <b style="color: var(--muted);">Sample rate:</b> ${meta.sample_rate}Hz
            `;
        }
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalHtml;
    }
}

// Seletor de Efeito de Remix (Sped Up, Nightcore, etc.)
function setRemixEffect(effect) {
    document.getElementById('creative-remix-effect').value = effect;
    const baseColor = effect === 'none' ? 'var(--cyan)' : '#a78bfa';
    const baseBg = effect === 'none' ? 'rgba(34,211,238,0.12)' : 'rgba(167,139,250,0.14)';
    const baseGlow = effect === 'none' ? 'none' : '0 0 16px rgba(167,139,250,0.40)';
    document.querySelectorAll('.remix-pill').forEach(btn => {
        if (btn.dataset.remix === effect) {
            btn.style.borderColor = baseColor;
            btn.style.background = baseBg;
            btn.style.color = baseColor;
            btn.style.boxShadow = baseGlow;
        } else {
            btn.style.borderColor = 'var(--border)';
            btn.style.background = 'rgba(255,255,255,0.03)';
            btn.style.color = 'var(--muted)';
            btn.style.boxShadow = 'none';
        }
    });
}

// Sliders ao vivo (mix amount + restore)
document.addEventListener('input', (e) => {
    if (!e.target) return;
    if (e.target.id === 'creative-mix-amount') {
        const val = document.getElementById('creative-mix-amount-val');
        if (val) val.innerText = `${e.target.value}%`;
    } else if (e.target.id === 'restore-denoise') {
        const val = document.getElementById('restore-denoise-val');
        if (val) val.innerText = `${e.target.value}%`;
    } else if (e.target.id === 'restore-pitch') {
        const val = document.getElementById('restore-pitch-val');
        const v = parseInt(e.target.value, 10);
        if (val) val.innerText = `${v > 0 ? '+' : ''}${v} semitons`;
    } else if (e.target.id === 'restore-time') {
        const val = document.getElementById('restore-time-val');
        if (val) val.innerText = `${(parseInt(e.target.value, 10) / 100).toFixed(2)}×`;
    }
});

async function restoreAudio() {
    const input = document.getElementById('restore-file');
    const file = input.files[0];
    if (!file) return showToast("Selecione um arquivo de áudio!");

    const name = document.getElementById('restore-name').value.trim();
    const saveLib = document.getElementById('restore-save-lib').checked;
    const denoise = parseInt(document.getElementById('restore-denoise').value, 10) / 100;
    const eqExpand = document.getElementById('restore-eq-expand').checked;
    const pitch = parseInt(document.getElementById('restore-pitch').value, 10);
    const timeRate = parseInt(document.getElementById('restore-time').value, 10) / 100;
    const linearMode = document.getElementById('restore-linear').checked;
    const startSec = parseFloat(document.getElementById('restore-start').value) || 0;
    const endSec = parseFloat(document.getElementById('restore-end').value) || 0;

    const formData = new FormData();
    formData.append('file', file);
    if (name) formData.append('custom_name', name);
    if (saveLib) formData.append('save_to_library', 'true');
    formData.append('denoise_strength', String(denoise));
    formData.append('eq_expand', eqExpand ? 'true' : 'false');
    formData.append('pitch_correction', String(pitch));
    formData.append('time_correction', String(timeRate));
    formData.append('start_seconds', String(startSec));
    formData.append('end_seconds', String(endSec));
    formData.append('linear_mode', linearMode ? 'true' : 'false');

    const btn = document.getElementById('btn-restore');
    const originalHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = "<span>⏳ Restaurando (denoise + EQ + correções)...</span>";

    const t0 = Date.now();
    try {
        const r = await fetch(`${xttsApi}/creative/restore`, { method: 'POST', body: formData });
        if (!r.ok) {
            let detail = "Erro na restauração";
            try { detail = (await r.json()).detail || detail; } catch(_) {}
            throw new Error(detail);
        }

        let meta = null;
        let blob;

        if (saveLib) {
            const data = await r.json();
            meta = data;
            const playRes = await fetch(`${xttsApi}/voices/play/wav/${encodeURIComponent(data.name)}`);
            if (playRes.ok) blob = await playRes.blob();
            showToast(`✅ Restaurado e salvo: ${data.name}`);
            loadData();
        } else {
            const metaHeader = r.headers.get('X-Restore-Meta');
            if (metaHeader) { try { meta = JSON.parse(metaHeader); } catch(_) {} }
            blob = await r.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = name ? `${name}_restored.wav` : `restored_${Date.now()}.wav`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast("✅ Áudio restaurado e baixado!");
        }

        if (blob) {
            const previewUrl = URL.createObjectURL(blob);
            const player = document.getElementById('restore-audio');
            player.src = previewUrl;
            document.getElementById('restore-result').style.display = 'block';
            document.getElementById('restore-time-meta').innerText = `${Date.now() - t0}ms`;
        }

        if (meta) {
            const lines = [];
            if (meta.linear_mode)
                lines.push(`<b style="color: var(--cyan);">✂️ Modo Linear:</b> só recorte, sem processamento`);
            if (meta.trim_start_seconds !== undefined || meta.trim_end_seconds !== undefined)
                lines.push(`<b style="color: #22d3ee;">Trecho:</b> ${meta.trim_start_seconds ?? 0}s → ${meta.trim_end_seconds ?? meta.input_seconds}s`);
            if (!meta.linear_mode) {
                if (meta.denoise_strength !== undefined)
                    lines.push(`<b style="color: var(--cyan);">Denoise:</b> ${(meta.denoise_strength*100).toFixed(0)}%`);
                if (meta.eq_expand)
                    lines.push(`<b style="color: var(--pink);">EQ Expansion:</b> graves +6dB / agudos +6dB`);
                if (meta.pitch_correction_semitones)
                    lines.push(`<b style="color: #a78bfa;">Pitch:</b> ${meta.pitch_correction_semitones > 0 ? '+' : ''}${meta.pitch_correction_semitones} semitons`);
                if (meta.time_correction_rate)
                    lines.push(`<b style="color: #fbbf24;">Tempo:</b> ${meta.time_correction_rate}×`);
            }
            lines.push(`<b style="color: var(--muted);">Duração:</b> ${meta.input_seconds}s → ${meta.output_seconds}s`);
            document.getElementById('restore-meta').innerHTML = lines.join(' &nbsp;|&nbsp; ');
        }
    } catch(e) {
        showToast("Erro: " + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalHtml;
    }
}

// Seletor de Nível de Poluição (Limpo / Poluição / Ultra)
function setPollutionLevel(level) {
    document.getElementById('creative-pollution-level').value = level;
    const styles = {
        none:    { color: 'var(--cyan)',   bg: 'rgba(34,211,238,0.12)',  glow: 'none' },
        extreme: { color: '#f59e0b',       bg: 'rgba(245,158,11,0.12)',  glow: '0 0 18px rgba(245,158,11,0.35)' },
        heavy:   { color: '#fb923c',       bg: 'rgba(251,146,60,0.14)',  glow: '0 0 20px rgba(251,146,60,0.40)' },
        savage:  { color: '#f43f5e',       bg: 'rgba(244,63,94,0.14)',   glow: '0 0 21px rgba(244,63,94,0.42)' },
        ultra:   { color: '#ef4444',       bg: 'rgba(239,68,68,0.15)',   glow: '0 0 22px rgba(239,68,68,0.45)' },
    };
    document.querySelectorAll('.pollution-pill').forEach(btn => {
        const isActive = btn.dataset.level === level;
        const s = styles[btn.dataset.level];
        if (isActive) {
            btn.style.borderColor = s.color;
            btn.style.background = s.bg;
            btn.style.color = s.color;
            btn.style.boxShadow = s.glow;
        } else {
            btn.style.borderColor = 'var(--border)';
            btn.style.background = 'rgba(255,255,255,0.03)';
            btn.style.color = 'var(--muted)';
            btn.style.boxShadow = 'none';
        }
    });
}

// Animação do toggle "Modo Linear"
document.addEventListener('change', (e) => {
    if (e.target && e.target.id === 'restore-linear') {
        const card = document.getElementById('restore-linear-card');
        const slider = document.getElementById('restore-linear-slider');
        const knob = document.getElementById('restore-linear-knob');
        const procIds = ['restore-denoise', 'restore-eq-expand', 'restore-pitch', 'restore-time'];
        if (e.target.checked) {
            card.style.borderColor = 'var(--cyan)';
            card.style.background = 'rgba(34,211,238,0.10)';
            card.style.boxShadow = '0 0 18px rgba(34,211,238,0.30)';
            slider.style.background = 'rgba(34,211,238,0.4)';
            slider.style.borderColor = 'var(--cyan)';
            knob.style.background = 'var(--cyan)';
            knob.style.left = '25px';
            knob.style.boxShadow = '0 0 10px var(--cyan)';
            procIds.forEach(id => { const el = document.getElementById(id); if (el) el.disabled = true; });
        } else {
            card.style.borderColor = 'var(--border)';
            card.style.background = 'rgba(255,255,255,0.02)';
            card.style.boxShadow = 'none';
            slider.style.background = 'rgba(255,255,255,0.08)';
            slider.style.borderColor = 'var(--border)';
            knob.style.background = 'var(--muted)';
            knob.style.left = '3px';
            knob.style.boxShadow = 'none';
            procIds.forEach(id => { const el = document.getElementById(id); if (el) el.disabled = false; });
        }
    }
});

// Destaque visual dos cards de formato MP3/MP4
document.addEventListener('change', (e) => {
    if (e.target && e.target.name === 'ytdl-format') {
        const mp3Card = document.getElementById('ytdl-fmt-mp3-card');
        const mp4Card = document.getElementById('ytdl-fmt-mp4-card');
        if (e.target.value === 'mp3') {
            mp3Card.style.borderColor = 'var(--cyan)';
            mp3Card.style.background = 'rgba(34,211,238,0.1)';
            mp4Card.style.borderColor = 'var(--border)';
            mp4Card.style.background = 'rgba(255,255,255,0.03)';
        } else {
            mp4Card.style.borderColor = 'var(--pink)';
            mp4Card.style.background = 'rgba(232,121,249,0.1)';
            mp3Card.style.borderColor = 'var(--border)';
            mp3Card.style.background = 'rgba(255,255,255,0.03)';
        }
    }
});
