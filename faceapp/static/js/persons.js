var currentPage = 1;
var personCache = {};
var personModal = null;

document.addEventListener('DOMContentLoaded', function () {
  personModal = new bootstrap.Modal(document.getElementById('person-modal'));
  loadList(1);

  document.getElementById('keyword').addEventListener('keyup', function (event) {
    if (event.key === 'Enter') loadList(1);
  });
});

async function loadList(page) {
  currentPage = page;
  const keyword = document.getElementById('keyword').value.trim();
  const url = '/api/persons/?page=' + page + '&keyword=' + encodeURIComponent(keyword);
  const resp = await fetch(url);
  const json = await resp.json();

  if (!json.status) {
    toast(json.error || '加载失败', 'error');
    return;
  }

  const data = json.data;
  personCache = {};
  const tbody = document.getElementById('tbody');

  if (!data.list.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted py-3">暂无数据</td></tr>';
  } else {
    tbody.innerHTML = data.list.map(function (person) {
      personCache[person.id] = person;
      const statusClass = person.status === 'active' ? 'bg-success' : 'bg-secondary';
      const faceBadge = person.face_count > 0
        ? '<span class="badge bg-info text-dark">已录入</span>'
        : '<span class="badge bg-light text-dark">未录入</span>';
      const faceButtons = person.face_count > 0
        ? '<button class="btn btn-sm btn-outline-warning" onclick="deleteFace(' + person.id + ')">删除人脸</button> '
        : '';
      return '<tr>' +
        '<td>' + escapeHtml(person.code) + '</td>' +
        '<td>' + escapeHtml(person.name) + '</td>' +
        '<td>' + escapeHtml(person.department) + '</td>' +
        '<td><span class="badge ' + statusClass + '">' + escapeHtml(person.status_text) + '</span></td>' +
        '<td>' + faceBadge + '</td>' +
        '<td>' +
          '<button class="btn btn-sm btn-outline-primary" onclick="editPerson(' + person.id + ')">编辑</button> ' +
          '<button class="btn btn-sm btn-outline-success" onclick="pickFace(' + person.id + ')">录入人脸</button> ' +
          faceButtons +
          '<button class="btn btn-sm btn-outline-danger" onclick="deletePerson(' + person.id + ')">删除</button>' +
        '</td>' +
      '</tr>';
    }).join('');
  }

  renderPager(data.page, data.pages);
}

function openForm() {
  document.getElementById('f-id').value = '';
  document.getElementById('f-code').value = '';
  document.getElementById('f-name').value = '';
  document.getElementById('f-department').value = '';
  document.getElementById('f-remark').value = '';
  document.getElementById('f-status').value = 'active';
  document.getElementById('person-modal-title').textContent = '新增考生';
  personModal.show();
}

function editPerson(id) {
  const person = personCache[id];
  if (!person) return;
  document.getElementById('f-id').value = person.id;
  document.getElementById('f-code').value = person.code;
  document.getElementById('f-name').value = person.name;
  document.getElementById('f-department').value = person.department;
  document.getElementById('f-remark').value = person.remark || '';
  document.getElementById('f-status').value = person.status;
  document.getElementById('person-modal-title').textContent = '编辑考生';
  personModal.show();
}

async function savePerson() {
  const payload = {
    id: document.getElementById('f-id').value || null,
    code: document.getElementById('f-code').value.trim(),
    name: document.getElementById('f-name').value.trim(),
    department: document.getElementById('f-department').value.trim(),
    status: document.getElementById('f-status').value,
    remark: document.getElementById('f-remark').value.trim()
  };

  if (!payload.code || !payload.name || !payload.department) {
    toast('准考证号、姓名、驾校不能为空', 'error');
    return;
  }

  const res = await postJSON('/api/persons/save/', payload);
  if (!res.status) {
    toast(res.error || '保存失败', 'error');
    return;
  }

  personModal.hide();
  toast('保存成功', 'success');
  loadList(currentPage);
}

async function deletePerson(id) {
  if (!confirm('删除后该考生的人脸特征与名单关联会一并删除，确定继续？')) return;
  const res = await postForm('/api/persons/' + id + '/delete/', new FormData());
  if (!res.status) {
    toast(res.error || '删除失败', 'error');
    return;
  }
  toast('已删除', 'success');
  loadList(currentPage);
}

function renderPager(page, pages) {
  const pager = document.getElementById('pager');
  let html = '';
  for (let i = 1; i <= pages; i += 1) {
    html += '<li class="page-item ' + (i === page ? 'active' : '') + '">' +
      '<a class="page-link" href="#" onclick="loadList(' + i + '); return false;">' + i + '</a></li>';
  }
  pager.innerHTML = html;
}
