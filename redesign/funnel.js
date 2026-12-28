// Where a visitor came from, what they did, and where their email goes.
(() => {
  const cfg = window.TYTIS || {};
  const q = new URLSearchParams(location.search);
  const clean = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9._-]/g, '').slice(0, 40);
  let from = clean(q.get('utm_source'));
  if (!from && document.referrer) {
    try { const h = new URL(document.referrer).hostname.replace(/^(www|l|lm|m)\./, ''); if (h !== location.hostname) from = clean(h); } catch (e) {}
  }
  const source = [from || 'direct', clean(q.get('utm_campaign'))].filter(Boolean).join(' / ');

  // PostHog loads only with a key. No cookies, no screen recordings, no automatic capture of typing.
  // array.js is loaded with async, so capture waits for init's loaded callback. Auto $pageview is off:
  // it fires on a later tick and would miss `source`. Lead events skip the batch queue so they leave
  // before the tab closes. send_instantly and transport are capture() options, not init() options.
  const waiting = [];
  let ready = false;
  const track = (name, props, options) => {
    if (!cfg.posthogKey) return;
    ready ? window.posthog.capture(name, props, options) : waiting.push([name, props, options]);
  };
  if (cfg.posthogKey) {
    const s = document.createElement('script');
    s.src = cfg.posthogHost.replace('.i.', '-assets.i.') + '/static/array.js';
    s.async = true;
    s.onload = () => {
      window.posthog.init(cfg.posthogKey, {
        api_host: cfg.posthogHost,
        persistence: 'memory',
        autocapture: false,
        disable_session_recording: true,
        capture_pageview: false,
        capture_pageleave: true,
        request_batching: false,
        loaded: (ph) => {
          ph.register({ source });
          ph.capture('$pageview', { source }, { send_instantly: true });
          ready = true;
          waiting.splice(0).forEach(([n, p, o]) => track(n, p, o));
        },
      });
    };
    document.head.append(s);
  }

  // The steps worth counting. Emails, names, store names, and phone numbers are never sent to PostHog.
  const once = new Set();
  const first = (name, props) => { if (!once.has(name)) { once.add(name); track(name, { source, ...props }); } };
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a, button');
    if (!a) return;
    if (a.dataset.social) track('social_clicked', { source, network: a.dataset.social });
    else if (a.getAttribute('href') === '#talk') first('talk_clicked');
    else if ((a.dataset.on || '').startsWith('click:')) first('example_alert_used');
  });
  document.addEventListener('input', (e) => {
    if (e.target.type === 'range') first('calculator_used');
    else if (e.target.form) first('form_started');
  });

  // Every lead is saved in Netlify Forms ("pilot"). With a form ID it also goes to Loops, which sends the emails.
  const post = (url, fields) => fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams(fields),
  });
  const toNetlify = async (email, name, store, phone) => {
    const r = await post('/', { 'form-name': 'pilot', 'bot-field': '', email, name, store, phone, message: 'Came from: ' + source });
    // If Netlify hands back this page instead of a receipt, the form was not saved.
    return r.ok && !(await r.text()).includes('id="talk"') ? 'sent' : 'failed';
  };
  const toLoops = async (email, name, store, phone) => {
    const fields = { email, firstName: name, source, userGroup: 'Website lead' };
    if (store) fields.storeName = store;
    if (phone) fields.phone = phone;
    const r = await post('https://app.loops.so/api/newsletter-form/' + encodeURIComponent(cfg.loopsFormId), fields);
    return r.ok && (await r.json()).success ? 'sent' : 'failed';
  };

  // Returns 'sent', 'preview' (on your own computer, nothing sent) or 'failed'.
  window.sendLead = async (form) => {
    if (form.elements['bot-field'].value) return 'sent'; // a hidden box only bots fill in
    if (/^(localhost|127\.|192\.168\.|10\.)/.test(location.hostname)) return 'preview';
    const email = form.elements.email.value.trim(), name = form.elements.name.value.trim();
    const store = form.elements.store.value.trim(), phone = form.elements.phone.value.trim();
    const safe = (p) => p.catch(() => 'failed');
    const [saved, loops] = await Promise.all([safe(toNetlify(email, name, store, phone)), cfg.loopsFormId ? safe(toLoops(email, name, store, phone)) : 'off']);
    const ok = saved === 'sent' || loops === 'sent';
    track(ok ? 'lead_sent' : 'lead_failed', { source, netlify: saved, loops }, { send_instantly: true, transport: 'sendBeacon' });
    return ok ? 'sent' : 'failed';
  };
})();
