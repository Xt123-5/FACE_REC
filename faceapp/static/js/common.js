function getCookie(name) {
  const match = document.cookie.match(new RegExp('(^|;\\s*)' + name + '=([^;]*)'));
  return match ? decodeURIComponent(match[2]) : '';
}

// 提交 JSON，后端用 request.body 读取
async function postJSON(url, payload) {
  const resp = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': getCookie('csrftoken')
    },
    body: JSON.stringify(payload || {})
  });
  return resp.json();
}

// 提交 FormData（文件上传），后端用 request.FILES 读取
async function postForm(url, formData) {
  const resp = await fetch(url, {
    method: 'POST',
    headers: {'X-CSRFToken': getCookie('csrftoken')},
    body: formData
  });
  return resp.json();
}

let toastTimer = null;
function toast(message, type) {
  const box = document.getElementById('toast');
  box.textContent = message;
  box.className = 'toast-box show ' + (type || 'info');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function () { box.className = 'toast-box'; }, 3000);
}

function escapeHtml(text) {
  const map = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
  return String(text === null || text === undefined ? '' : text)
    .replace(/[&<>"']/g, function (c) { return map[c]; });
}
