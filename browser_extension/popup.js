document.addEventListener('DOMContentLoaded', async () => {
  const cfg = await chrome.storage.local.get(['apiBase', 'apiToken']);
  if (cfg.apiBase) document.getElementById('apiBase').value = cfg.apiBase;
  if (cfg.apiToken) document.getElementById('apiToken').value = cfg.apiToken;
});

function setStatus(msg) {
  document.getElementById('statusOut').textContent = msg;
}

async function getConfig() {
  const apiBase = (document.getElementById('apiBase').value || 'https://careerlense.xyz').replace(/\/$/, '');
  const apiToken = document.getElementById('apiToken').value.trim();
  return { apiBase, apiToken };
}

document.getElementById('saveCfgBtn').addEventListener('click', async () => {
  const cfg = await getConfig();
  await chrome.storage.local.set(cfg);
  setStatus('Connection settings saved.');
});

document.getElementById('extractBtn').addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.id) return;
  const results = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: () => {
      const h1 = document.querySelector('h1');
      const title = (h1 ? h1.innerText : document.title || '').trim().slice(0, 160);
      const text = (document.body ? document.body.innerText : '').replace(/\s+/g, ' ').trim().slice(0, 6000);
      return { title, text, url: window.location.href };
    },
  });
  const res = results && results[0] && results[0].result;
  if (res) {
    document.getElementById('jobTitle').value = res.title;
    document.getElementById('jobDesc').value = res.text;
    setStatus(`Extracted from ${res.url}`);
  }
});

document.getElementById('matchBtn').addEventListener('click', async () => {
  const { apiBase, apiToken } = await getConfig();
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const job_title = document.getElementById('jobTitle').value.trim();
  const job_description = document.getElementById('jobDesc').value.trim();
  if (job_description.length < 30) { setStatus('Extract or paste at least 30 chars of JD.'); return; }

  const resp = await fetch(`${apiBase}/api/applications/prepare`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(apiToken ? { Authorization: `Bearer ${apiToken}` } : {}),
    },
    body: JSON.stringify({ job_title, job_description, job_url: tab?.url || '', mode: 'smart' }),
  });
  const data = await resp.json();
  if (data.duplicate) {
    setStatus('Duplicate warning: Application already tracked in CareerLense.');
  } else if (data.success) {
    setStatus(`Prepared! Compatibility: ${data.application?.compatibility_score ?? '—'}%`);
  } else {
    setStatus(data.error || 'Sign in or add pairing token in Integrations.');
  }
});

document.getElementById('coverBtn').addEventListener('click', async () => {
  const { apiBase, apiToken } = await getConfig();
  const res = await fetch(`${apiBase}/api/ai/cover-letter`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(apiToken ? { Authorization: `Bearer ${apiToken}` } : {}),
    },
    body: JSON.stringify({
      tool_type: 'cover_letter',
      job_title: document.getElementById('jobTitle').value.trim(),
      job_description: document.getElementById('jobDesc').value.trim(),
    }),
  });
  const d = await res.json();
  setStatus(d.success ? d.content.slice(0, 350) + '...' : (d.error || 'Error'));
});

document.getElementById('autofillBtn').addEventListener('click', async () => {
  const { apiBase, apiToken } = await getConfig();
  const pRes = await fetch(`${apiBase}/api/profile`, {
    headers: apiToken ? { Authorization: `Bearer ${apiToken}` } : {},
  });
  if (!pRes.ok) { setStatus('Connect pairing token first to autofill.'); return; }
  const prof = await pRes.json();
  const p = prof.profile || {};
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    args: [{ name: p.full_name || '', email: prof.user?.email || '', phone: p.phone || '', linkedin: p.linkedin_url || '', github: p.github_url || '' }],
    func: (fields) => {
      const inputs = document.querySelectorAll('input:not([type="hidden"]):not([type="password"])');
      inputs.forEach(inp => {
        const key = `${inp.name} ${inp.id} ${inp.placeholder}`.toLowerCase();
        if (!inp.value) {
          if (key.includes('name') && fields.name) inp.value = fields.name;
          else if (key.includes('email') && fields.email) inp.value = fields.email;
          else if (key.includes('phone') && fields.phone) inp.value = fields.phone;
          else if (key.includes('linkedin') && fields.linkedin) inp.value = fields.linkedin;
          else if (key.includes('github') && fields.github) inp.value = fields.github;
        }
      });
    },
  });
  setStatus('Autofilled supported empty fields. Review before submitting manually.');
});
