document.addEventListener('DOMContentLoaded', function () {
  loadRecords(1);
  document.getElementById('result-filter').addEventListener('change', function () {
    loadRecords(1);
  });
  document.getElementById('record-keyword').addEventListener('keyup', function (event) {
    if (event.key === 'Enter') loadRecords(1);
  });
  document.getElementById('state-filter').addEventListener('change', function () {
    loadMonitor(1);
  });
  document.getElementById('violation-filter').addEventListener('change', function () {
    loadMonitor(1);
  });
  document.getElementById('monitor-keyword').addEventListener('keyup', function (event) {
    if (event.key === 'Enter') loadMonitor(1);
  });
});

function switchTab(name) {
  const isVerify = name === 'verify';
  document.getElementById('tab-verify').classList.toggle('active', isVerify);
  document.getElementById('tab-monitor').classList.toggle('active', !isVerify);
  document.getElementById('panel-verify').classList.toggle('d-none', !isVerify);
  document.getElementById('panel-monitor').classList.toggle('d-none', isVerify);
  document.getElementById('export-link').href = isVerify
    ? '/api/records/export/' : '/api/monitor_logs/export/';
  if (isVerify) loadRecords(1); else loadMonitor(1);
}

function resultClass(result) {
  const classes = {
    success: 'success',
    low: 'warning',
    unmatched: 'danger',
    no_face: 'danger',
    multi_face: 'danger',
    too_small: 'warning',
    not_in_session: 'danger'
  };
  return classes[result] || 'secondary';
}

function stateClass(state) {
  const classes = {
    normal: 'success',
    absent: 'danger',
    multi_face: 'danger',
    too_small: 'warning',
    offset: 'warning',
    identity_mismatch: 'danger'
  };
  return classes[state] || 'secondary';
}

async function loadRecords(page) {
  const result = document.getElementById('result-filter').value;
  const keyword = document.getElementById('record-keyword').value.trim();
  const url = '/api/records/?page=' + page +
    '&result=' + encodeURIComponent(result) +
    '&keyword=' + encodeURIComponent(keyword);

  const resp = await fetch(url);
  const json = await resp.json();
  if (!json.status) {
    toast(json.error || '加载失败', 'error');
    return;
  }

  const data = json.data;
  const tbody = document.getElementById('record-body');

  if (!data.list.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-3">暂无记录</td></tr>';
  } else {
    tbody.innerHTML = data.list.map(function (row) {
      const image = row.image
        ? '<a href="' + row.image + '" target="_blank"><img src="' + row.image + '" class="record-thumb"></a>'
        : '-';
      return '<tr>' +
        '<td>' + image + '</td>' +
        '<td>' + escapeHtml(row.time) + '</td>' +
        '<td>' + escapeHtml(row.session) + '</td>' +
        '<td>' + escapeHtml(row.name) + '</td>' +
        '<td>' + escapeHtml(row.code) + '</td>' +
        '<td>' + (row.distance === null ? '-' : row.distance) + '</td>' +
        '<td><span class="badge bg-' + resultClass(row.result) + '">' +
          escapeHtml(row.result_text) + '</span></td>' +
        '<td>' + escapeHtml(row.operator) + '</td>' +
      '</tr>';
    }).join('');
  }

  renderPager('record-pager', data.page, data.pages, 'loadRecords');
}

async function loadMonitor(page) {
  const state = document.getElementById('state-filter').value;
  const violation = document.getElementById('violation-filter').value;
  const keyword = document.getElementById('monitor-keyword').value.trim();
  const url = '/api/monitor_logs/?page=' + page +
    '&state=' + encodeURIComponent(state) +
    '&violation=' + encodeURIComponent(violation) +
    '&keyword=' + encodeURIComponent(keyword);

  const resp = await fetch(url);
  const json = await resp.json();
  if (!json.status) {
    toast(json.error || '加载失败', 'error');
    return;
  }

  const data = json.data;
  const tbody = document.getElementById('monitor-body');

  if (!data.list.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-3">暂无记录</td></tr>';
  } else {
    tbody.innerHTML = data.list.map(function (row) {
      const image = row.image
        ? '<a href="' + row.image + '" target="_blank"><img src="' + row.image + '" class="record-thumb"></a>'
        : '-';
      return '<tr>' +
        '<td>' + image + '</td>' +
        '<td>' + escapeHtml(row.time) + '</td>' +
        '<td>' + escapeHtml(row.session) + '</td>' +
        '<td>' + escapeHtml(row.name) + '</td>' +
        '<td>' + escapeHtml(row.code) + '</td>' +
        '<td><span class="badge bg-' + stateClass(row.state) + '">' +
          escapeHtml(row.state_text) + '</span></td>' +
        '<td>' + row.absent_seconds + ' 秒</td>' +
        '<td>' + (row.distance === null ? '-' : row.distance) + '</td>' +
      '</tr>';
    }).join('');
  }

  renderPager('monitor-pager', data.page, data.pages, 'loadMonitor');
}

function renderPager(elementId, page, pages, loader) {
  const pager = document.getElementById(elementId);
  let html = '';
  for (let i = 1; i <= pages; i += 1) {
    html += '<li class="page-item ' + (i === page ? 'active' : '') + '">' +
      '<a class="page-link" href="#" onclick="' + loader + '(' + i + '); return false;">' +
      i + '</a></li>';
  }
  pager.innerHTML = html;
}
