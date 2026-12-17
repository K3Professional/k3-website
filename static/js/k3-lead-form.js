/* K3 lead forms on the Hire a VA pages.
   Any <form data-k3-lead data-source="..."> posts to resumaire.com/api/hire/requests
   (the same inbox as the main Hire a VA form: Admin -> Hire a VA requests).
   A page may set window.k3LeadExtra = function () { return { tasks: '...' } } to add
   details (the calculator does). On success, the element named in data-done is shown. */
(function () {
  var API = 'https://resumaire.com/api/hire/requests';
  var FIELDS = ['tasks', 'plan', 'timeZone', 'tools', 'startDate', 'name', 'email', 'company', 'phone', 'website'];
  document.querySelectorAll('form[data-k3-lead]').forEach(function (form) {
    var started = Date.now();
    var msg = form.querySelector('[data-msg]');
    var btn = form.querySelector('button[type=submit]');
    var label = btn ? btn.textContent : '';
    function fail(text, name) {
      if (msg) { msg.className = 'lead-msg err'; msg.textContent = text; }
      var el = name && form.elements[name];
      if (el && el.focus) el.focus();
    }
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (msg) { msg.className = 'lead-msg'; msg.textContent = ''; }
      if (!form.checkValidity()) {
        var bad = form.querySelector(':invalid');
        fail('Please fill in the required fields.', bad && bad.name);
        return;
      }
      var data = {};
      FIELDS.forEach(function (n) { if (form.elements[n]) data[n] = form.elements[n].value; });
      if (typeof window.k3LeadExtra === 'function') {
        var extra = window.k3LeadExtra(form) || {};
        Object.keys(extra).forEach(function (k) { data[k] = extra[k]; });
      }
      if (!data.tasks || data.tasks.length < 10) data.tasks = (form.getAttribute('data-default-tasks') || 'Asked about a K3 virtual assistant.') + (data.tasks ? ' ' + data.tasks : '');
      data.source = form.getAttribute('data-source') || 'k3professionalservices.com';
      data.startedAt = started;
      if (btn) { btn.disabled = true; btn.textContent = 'Sending…'; }
      fetch(API, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) })
        .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (res.ok && res.j.ok) {
            form.style.display = 'none';
            var done = document.getElementById(form.getAttribute('data-done'));
            if (done) { done.hidden = false; done.focus(); }
          } else {
            fail(res.j.error || 'Something went wrong. Please try again, or email general@k3professionalservices.com.', res.j.field);
          }
        })
        .catch(function () { fail('We could not reach our server. Please try again, or email general@k3professionalservices.com.'); })
        .then(function () { if (btn) { btn.disabled = false; btn.textContent = label; } });
    });
  });
})();
