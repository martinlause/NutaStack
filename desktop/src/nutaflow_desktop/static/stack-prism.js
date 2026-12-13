const form = document.getElementById('shared-prism');
const fields = form.elements;
const statusLine = document.getElementById('prism-status');
const endpoint = '/api/desktop/prism/shared';

async function prismRequest(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error((await response.json()).detail || 'Prism-Verbindung fehlgeschlagen.');
  return response.status === 204 ? null : response.json();
}

let currentConnection;
window.addEventListener('nutastack-language-change',()=>showStatus(currentConnection));
function showStatus(connection) {
  currentConnection=connection;
  const de=['de','hes'].includes(window.NutaStackLanguage.get());
  const labels = de ? {ready: 'Verbunden. Ergebnisse stehen in den Werkzeugen bereit oder werden noch gesammelt.',
    loading: 'Prism-Daten werden eingelesen …', failed: 'Verbindung fehlgeschlagen.'} :
    {ready:'Connected', loading:'Loading Prism data …', failed:'Connection failed.'};
  statusLine.textContent = labels[connection?.status] || window.suiteText('Nicht verbunden','Disconnected');
  if (connection?.errors?.length) statusLine.textContent += (de?' Fehlgeschlagen: ':' Failed: ') + connection.errors.join(', ');
}

prismRequest('/api/desktop/prism/profiles').then(profiles => {
  for (const profile of profiles) fields.profile.add(new Option(profile.name, profile.id));
  fields.profile.onchange = () => {
    const selected = profiles.find(profile => profile.id === fields.profile.value);
    fields.host.disabled = fields.username.disabled = fields.tls.disabled = Boolean(selected);
    fields.password.value = '';
  };
}).catch(error => { statusLine.textContent = error.message; });
prismRequest(endpoint).then(showStatus).catch(error => { statusLine.textContent = error.message; });

form.onsubmit = async event => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  showStatus({status: 'loading'});
  try {
    const payload = {profile_id: fields.profile.value || null, hosts: fields.host.value.split(','),
      username: fields.username.value, password: fields.password.value, verify_tls: fields.tls.checked};
    const request = prismRequest(endpoint, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)});
    fields.password.value = '';
    showStatus(await request);
  } catch (error) {
    statusLine.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};

document.getElementById('prism-disconnect').onclick = async () => {
  try { showStatus(await prismRequest(endpoint, {method: 'DELETE'})); }
  catch (error) { statusLine.textContent = error.message; }
};
