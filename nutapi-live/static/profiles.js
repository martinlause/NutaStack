(async () => {
    const select = document.getElementById('stack-profile');
    const hosts = document.getElementById('stack-host');
    const target = document.getElementById('target');
    const url = document.getElementById('url');
    const username = document.getElementById('username');
    const verify = document.getElementById('verify');
    const password = document.getElementById('password');
    const hostRow = document.getElementById('stack-host-row');
    const response = await fetch('/api/desktop/prism/profiles');
    if (!response.ok) return;
    const profiles = await response.json();
    for (const profile of profiles) select.add(new Option(profile.name, profile.id));

    const showHost = () => {
        if (!hosts.value) return;
        const address = new URL(hosts.value.includes('://') ? hosts.value : 'https://' + hosts.value);
        if (!address.port) address.port = '9440';
        url.value = address.origin;
        url.dispatchEvent(new Event('input'));
    };
    hosts.addEventListener('change', showHost);
    select.addEventListener('change', () => {
        const profile = profiles.find(candidate => candidate.id === select.value);
        hosts.replaceChildren();
        hostRow.hidden = !profile;
        for (const field of [target, url, username, verify]) field.disabled = Boolean(profile);
        password.value = '';
        if (!profile) return;
        for (const host of profile.hosts) hosts.add(new Option(host, host));
        target.value = 'Prism Central';
        target.dispatchEvent(new Event('change'));
        username.value = profile.username;
        verify.checked = profile.verify_tls;
        showHost();
    });
})().catch(() => {
    document.getElementById('status').textContent = 'Gemeinsame Prism-Profile konnten nicht geladen werden.';
});
