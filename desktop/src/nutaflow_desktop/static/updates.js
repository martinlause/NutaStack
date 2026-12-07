const checkButton = document.querySelector('#update-check');
const updateStatus = document.querySelector('#update-status');
const updateLinks = document.querySelector('#update-links');
const build = document.querySelector('#build');

function updateLink(label, url) {
    const link = document.createElement('a');
    link.textContent = label;
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return link;
}

checkButton.addEventListener('click', async () => {
    checkButton.disabled = true;
    updateLinks.replaceChildren();
    updateStatus.textContent = 'Prüfe GitHub …';
    try {
        const response = await fetch('/api/desktop/updates', {cache: 'no-store'});
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail);
        build.textContent = 'NutaStack ' + result.current.slice(1);
        if (result.status === 'current') {
            updateStatus.textContent = 'Du verwendest die aktuelle Version.';
        } else if (result.status === 'available') {
            updateStatus.textContent = 'Version ' + result.latest.slice(1)
                + ' ist verfügbar. Lade das ZIP herunter, beende NutaStack und ersetze die App durch die entpackte Version.';
            updateLinks.append(updateLink('Update herunterladen', result.download_url), ' · ',
                updateLink('SHA-256-Prüfsumme', result.checksum_url));
        } else {
            updateStatus.textContent = 'Ein neuer Release ist verfügbar. Das passende ZIP wurde nicht gefunden.';
            updateLinks.append(updateLink('Release auf GitHub öffnen', result.release_url));
        }
    } catch (error) {
        updateStatus.textContent = error.message || 'Update-Prüfung fehlgeschlagen.';
    } finally {
        checkButton.disabled = false;
    }
});
