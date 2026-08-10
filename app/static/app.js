/* School Leave Manager — dashboard client behaviour.
 *
 * Only two concerns live here: confirming destructive form submissions and
 * downloading Excel reports. Reports are POST+JSON endpoints (they return a
 * StreamingResponse), so they cannot be plain links — the browser fetches the
 * workbook with the httpOnly session cookie and saves it via a blob.
 */
document.addEventListener('DOMContentLoaded', () => {
  for (const form of document.querySelectorAll('form[data-confirm]')) {
    form.addEventListener('submit', (event) => {
      if (!window.confirm(form.dataset.confirm)) {
        event.preventDefault();
      }
    });
  }

  const reportApiBase = '/api/v1/reports';

  const handlers = {
    monthly: document.getElementById('monthly-report-form'),
    yearly: document.getElementById('yearly-report-form'),
  };

  for (const [kind, form] of Object.entries(handlers)) {
    if (!form) {
      continue;
    }
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const data = new FormData(form);
      const body = kind === 'monthly'
        ? { month: Number(data.get('month')), year: Number(data.get('year')) }
        : { year: Number(data.get('year')) };
      const button = form.querySelector('button[type="submit"]');
      const originalLabel = button.textContent;
      button.disabled = true;
      button.textContent = 'Preparing…';
      try {
        const response = await fetch(`${reportApiBase}/${kind}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          window.alert(payload.detail || 'Could not generate the report.');
          return;
        }
        const blob = await response.blob();
        const disposition = response.headers.get('Content-Disposition') || '';
        const match = disposition.match(/filename="?([^";]+)"?/);
        const filename = match ? match[1] : `${kind}-report.xlsx`;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
      } finally {
        button.disabled = false;
        button.textContent = originalLabel;
      }
    });
  }
});
