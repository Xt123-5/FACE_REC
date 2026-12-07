let currentSessionId = null;
let sessionModal = null;
let assignModal = null;
let sessionCache = [];

const STATUS_BADGE = {
  pending: 'bg-secondary',
  ongoing: 'bg-primary',
  finished: 'bg-dark'
};

const CANDIDATE_BADGE = {
  pending: 'bg-secondary',
  verified: 'bg-success',
  terminated: 'bg-danger'
};

document.addEventListener('DOMContentLoaded', function () {
  sessionModal = new bootstrap.Modal(document.getElementById('session-modal'));
  assignModal = new bootstrap.Modal(document.getElementById('assign-modal'));
  loadSessions();
});

async function loadSessions() {
  const resp = await fetch('/api/sessions/');
  const json = await resp.json();
  if (!json.status) {
    toast(json.error || '加载失败', 'error');
    return;
  }
  sessionCache = json.data.list;
  const box = document.getElementById('session-list');
  if (!sessionCache.length) {
    box.innerHTML = '<div class="list-group-item text-muted small">还没有场次，点击右上角新建</div>';
    return;
  }

  box.innerHTML = sessionCache.map(function (session) {
    const active = session.id === currentSessionId ? ' active' : '';
    const badge = STATUS_BADGE[session.status] || 'bg-secondary';
    return '<button type="button" class="list-group-item list-group-item-action' + active +
      '" onclick="selectSession(' + session.id + ')">' +
      '<div class="d-flex justify-content-between align-items-start">' +
        '<div class="me-2">' +
          '<div class="fw-semibold">' + escapeHtml(session.name) + '</div>' +
          '<div class="text-muted small">' + escapeHtml(session.subject_text) + ' · ' +
            escapeHtml(session.room) + ' · ' + escapeHtml(session.start_time) + '</div>' +
          '<div class="text-muted small">名单 ' + session.total + ' 人 · 已核验 ' +
            session.verified + ' · 已终止 ' + session.terminated + '</div>' +
        '</div>' +
        '<span class="badge ' + badge + '">' + escapeHtml(session.status_text) + '</span>' +
      '</div>' +
    '</button>';
  }).join('');
}

function selectSession(id) {
  currentSessionId = id;
  const session = sessionCache.find(function (item) { return item.id === id; });
  document.getElementById('candidate-title').textContent =
    session ? session.name + ' · ' + session.subject_text + ' 考生名单' : '考生名单';
  document.getElementById('btn-assign').disabled = false;
  document.getElementById('btn-reset-all').disabled = false;
  loadSessions();
  loadCandidates();
}

async function loadCandidates() {
  if (!currentSessionId) return;
  const resp = await fetch('/api/sessions/' + currentSessionId + '/candidates/');
  const json = await resp.json();
  if (!json.status) {
    toast(json.error || '加载失败', 'error');
    return;
  }

  const rows = json.data.list;
  const body = document.getElementById('candidate-body');
  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="7" class="text-center text-muted py-3">' +
      '本场还没有考生，点击右上角“添加考生”</td></tr>';
    return;
  }

  body.innerHTML = rows.map(function (row) {
    const badge = CANDIDATE_BADGE[row.status] || 'bg-secondary';
    const faceTip = row.has_face ? '' :
      ' <span class="badge bg-warning text-dark">无底库</span>';
    const resetButton = row.status === 'pending' ? '' :
      '<button class="btn btn-sm btn-outline-secondary" onclick="resetCandidate(' +
        row.id + ')">重置</button> ';
    return '<tr>' +
      '<td>' + escapeHtml(row.code) + '</td>' +
      '<td>' + escapeHtml(row.name) + faceTip + '</td>' +
      '<td>' + escapeHtml(row.department) + '</td>' +
      '<td><span class="badge ' + badge + '">' + escapeHtml(row.status_text) + '</span>' +
        (row.terminate_reason ? '<div class="text-danger small mt-1">' +
          escapeHtml(row.terminate_reason) + '</div>' : '') + '</td>' +
      '<td>' + row.absent_seconds + ' 秒</td>' +
      '<td>' + row.violation_count + ' 次</td>' +
      '<td>' + resetButton +
        '<button class="btn btn-sm btn-outline-danger" onclick="removeCandidate(' +
          row.id + ')">移出</button></td>' +
    '</tr>';
  }).join('');
}

function openSessionForm() {
  document.getElementById('s-id').value = '';
  document.getElementById('s-name').value = '';
  document.getElementById('s-subject').value = 'subject1';
  document.getElementById('s-room').value = '';
  document.getElementById('s-start').value = '';
  document.getElementById('s-status').value = 'ongoing';
  document.getElementById('session-modal-title').textContent = '新建场次';
  sessionModal.show();
}

async function saveSession() {
  const payload = {
    id: document.getElementById('s-id').value || null,
    name: document.getElementById('s-name').value.trim(),
    subject: document.getElementById('s-subject').value,
    room: document.getElementById('s-room').value.trim(),
    start_time: document.getElementById('s-start').value,
    status: document.getElementById('s-status').value
  };
  if (!payload.name || !payload.room || !payload.start_time) {
    toast('场次名称、考场、开考时间不能为空', 'error');
    return;
  }
  const res = await postJSON('/api/sessions/save/', payload);
  if (!res.status) {
    toast(res.error || '保存失败', 'error');
    return;
  }
  sessionModal.hide();
  toast('保存成功', 'success');
  await loadSessions();
  selectSession(res.data.id);
}

async function openAssign() {
  if (!currentSessionId) return;
  const resp = await fetch('/api/persons/options/?session_id=' + currentSessionId);
  const json = await resp.json();
  if (!json.status) {
    toast(json.error || '加载失败', 'error');
    return;
  }
  const rows = json.data.list;
  const body = document.getElementById('assign-body');
  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="5" class="text-center text-muted py-3">' +
      '没有可加入的考生</td></tr>';
  } else {
    body.innerHTML = rows.map(function (row) {
      const faceTip = row.has_face
        ? '<span class="badge bg-info text-dark">已录入</span>'
        : '<span class="badge bg-light text-dark">未录入</span>';
      return '<tr>' +
        '<td><input type="checkbox" class="form-check-input assign-check" value="' + row.id + '"></td>' +
        '<td>' + escapeHtml(row.code) + '</td>' +
        '<td>' + escapeHtml(row.name) + '</td>' +
        '<td>' + escapeHtml(row.department) + '</td>' +
        '<td>' + faceTip + '</td>' +
      '</tr>';
    }).join('');
  }
  assignModal.show();
}

async function assignSelected() {
  const ids = Array.prototype.slice
    .call(document.querySelectorAll('.assign-check:checked'))
    .map(function (item) { return Number(item.value); });
  if (!ids.length) {
    toast('请勾选要加入的考生', 'error');
    return;
  }
  const res = await postJSON('/api/sessions/' + currentSessionId + '/assign/', {person_ids: ids});
  if (!res.status) {
    toast(res.error || '加入失败', 'error');
    return;
  }
  assignModal.hide();
  toast('已加入 ' + res.data.created + ' 人，本场共 ' + res.data.total + ' 人', 'success');
  await loadSessions();
  loadCandidates();
}

async function assignAll() {
  const res = await postJSON('/api/sessions/' + currentSessionId + '/assign/', {all_active: true});
  if (!res.status) {
    toast(res.error || '加入失败', 'error');
    return;
  }
  assignModal.hide();
  toast('已加入 ' + res.data.created + ' 人，本场共 ' + res.data.total + ' 人', 'success');
  await loadSessions();
  loadCandidates();
}

async function removeCandidate(id) {
  if (!confirm('将该考生移出本场名单？已有的监测记录会一并删除。')) return;
  const res = await postForm('/api/candidates/' + id + '/remove/', new FormData());
  if (!res.status) {
    toast(res.error || '操作失败', 'error');
    return;
  }
  toast('已移出', 'success');
  await loadSessions();
  loadCandidates();
}

async function resetCandidate(id) {
  const res = await postForm('/api/candidates/' + id + '/reset/', new FormData());
  if (!res.status) {
    toast(res.error || '操作失败', 'error');
    return;
  }
  toast(res.data.message, 'success');
  await loadSessions();
  loadCandidates();
}

async function resetAll() {
  if (!currentSessionId) return;
  if (!confirm('重置本场全部考生的核验状态与累计离座时长？')) return;
  const resp = await fetch('/api/sessions/' + currentSessionId + '/candidates/');
  const json = await resp.json();
  if (!json.status) return;
  for (const row of json.data.list) {
    await postForm('/api/candidates/' + row.id + '/reset/', new FormData());
  }
  toast('本场考生状态已全部重置', 'success');
  await loadSessions();
  loadCandidates();
}
