const checkButton = document.querySelector('#update-check');
const installButton = document.querySelector('#update-install');
const updateStatus = document.querySelector('#update-status');
const updateLinks = document.querySelector('#update-links');
const build = document.querySelector('#build');

const updateCopy = {
    de: {
        checking: 'Prüfe GitHub …',
        current: 'Du verwendest die aktuelle Version.',
        ready: version => `Version ${version} ist geprüft und zum Neustart bereit.`,
        available: version => `Version ${version} ist verfügbar.`,
        installing: 'Update wird heruntergeladen und geprüft. NutaStack startet danach neu …',
        restarting: 'NutaStack startet neu …',
        checkError: 'Update-Prüfung fehlgeschlagen. Prüfe die Verbindung zu GitHub und versuche es erneut.',
        installError: 'Das Update konnte nicht vorbereitet werden. Du kannst es erneut versuchen.',
        noPackage: 'Ein neuer Release ist verfügbar. Das passende ZIP wurde nicht gefunden.',
        download: 'Update herunterladen',
        checksum: 'SHA-256-Prüfsumme',
        release: 'Release auf GitHub öffnen',
        install: 'Update installieren und neu starten',
        restart: 'Neu starten und Update anwenden',
    },
    en: {
        checking: 'Checking GitHub …',
        current: 'You are using the latest version.',
        ready: version => `Version ${version} has been verified and is ready to apply.`,
        available: version => `Version ${version} is available.`,
        installing: 'Downloading and verifying the update. NutaStack will then restart …',
        restarting: 'Restarting NutaStack …',
        checkError: 'Could not check for updates. Check your connection to GitHub and try again.',
        installError: 'Could not prepare the update. You can try again.',
        noPackage: 'A new release is available. The matching ZIP was not found.',
        download: 'Download update',
        checksum: 'SHA-256 checksum',
        release: 'Open release on GitHub',
        install: 'Install update and restart',
        restart: 'Restart and apply update',
    },
};
let result = null;
let phase = 'idle';

function copy() {
    return Object.fromEntries(Object.entries(updateCopy.en).map(([key, en]) => {
        const de = updateCopy.de[key];
        if (typeof en === 'function') {
            const template = window.suiteText(de('{0}'), en('{0}'));
            return [key, version => template.replace('{0}', () => version)];
        }
        return [key, window.suiteText(de, en)];
    }));
}

function updateLink(label, url) {
    const link = document.createElement('a');
    link.textContent = label;
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return link;
}

function renderUpdate() {
    const text = copy();
    const busy = ['checking', 'installing', 'restarting'].includes(phase);
    checkButton.disabled = busy;
    installButton.disabled = busy;
    installButton.hidden = !result?.can_install;
    installButton.textContent = result?.status === 'ready' ? text.restart : text.install;
    updateLinks.replaceChildren();
    if (updateCopy.de[phase] && typeof text[phase] === 'string') {
        updateStatus.textContent = text[phase];
    } else if (result) {
        build.textContent = 'NutaStack ' + result.current.slice(1);
        const version = result.latest.slice(1);
        switch (result.status) {
            case 'current':
                updateStatus.textContent = text.current;
                break;
            case 'ready':
                updateStatus.textContent = text.ready(version);
                break;
            case 'available':
                updateStatus.textContent = text.available(version);
                if (!result.can_install) {
                    updateLinks.append(updateLink(text.download, result.download_url), ' · ',
                        updateLink(text.checksum, result.checksum_url));
                }
                break;
            default:
                updateStatus.textContent = text.noPackage;
                updateLinks.append(updateLink(text.release, result.release_url));
        }
    }
}

checkButton.addEventListener('click', async () => {
    phase = 'checking';
    result = null;
    renderUpdate();
    try {
        const response = await fetch('/api/desktop/updates', { cache: 'no-store' });
        if (!response.ok) throw new Error();
        result = await response.json();
        phase = 'idle';
    } catch {
        phase = 'checkError';
    }
    renderUpdate();
});

installButton.addEventListener('click', async () => {
    phase = result?.status === 'ready' ? 'restarting' : 'installing';
    renderUpdate();
    try {
        const response = await fetch('/api/desktop/updates/install', { method: 'POST' });
        if (!response.ok) throw new Error();
        phase = 'restarting';
    } catch {
        phase = 'installError';
    }
    renderUpdate();
});

window.addEventListener('nutastack-language-change', renderUpdate);
