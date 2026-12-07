let stream = null;
let monitorTimer = null;
let monitored = false;
let monitorBusy = false;

const CFG = window.EXAM_CONFIG || {interval: 2, limit: 30, warn: 10, roiMargin: 0.15};

const video = document.getElementById('video');
const canvas = document.getElementById('canvas');
const roiBox = document.getElementById('roi');
const absentMask = document.getElementById('absent-mask');

const STATE_CLASS = {
  normal: 'success',
  absent: 'danger',
  multi_face: 'danger',
  too_small: 'warning',
  offset: 'warning',
  identity_mismatch: 'danger'
};

const RESULT_CLASS = {
  success: 'success',
  low: 'warning',
  unmatched: 'danger',
  no_face: 'danger',
  multi_face: 'danger',
  too_small: 'warning',
  not_in_session: 'danger'
};

function setButtons(isOpen) {
  document.getElementById('btn-open').disabled = isOpen;
  document.getElementById('btn-close').disabled = !isOpen;
  document.getElementById('btn-verify').disabled = !isOpen;
  document.getElementById('btn-monitor').disabled = !isOpen;
}

async function openCamera() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast('当前浏览器不支持摄像头调用，请使用 Chrome/Edge 并通过 localhost 访问', 'error');
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: {width: {ideal: 640}, height: {ideal: 480}, facingMode: 'user'},
      audio: false
    });
  } catch (error) {
    const tips = {
      NotAllowedError: '摄像头权限被拒绝，请点击地址栏左侧图标允许摄像头',
      NotFoundError: '未检测到摄像头设备',
      NotReadableError: '摄像头被其他程序占用，请关闭后重试'
    };
    toast(tips[error.name] || ('无法打开摄像头：' + error.message), 'error');
    return;
  }
  video.srcObject = stream;
  await video.play();
  setButtons(true);
}

function stopMonitor(silent) {
  if (monitorTimer) {
    clearInterval(monitorTimer);
    monitorTimer = null;
  }
  if (!silent) toast('已停止在座监测');
  const badge = document.getElementById('monitor-badge');
  if (!monitored) {
    badge.className = 'badge bg-secondary';
    badge.textContent = '未开始';
  }
  document.getElementById('btn-monitor').textContent = '开始监测';
  monitored = false;
}

function closeCamera() {
  stopMonitor(true);
  if (stream) {
    stream.getTracks().forEach(function (track) { track.stop(); });
    stream = null;
  }
  video.srcObject = null;
  setButtons(false);
  setRoiState('idle');
}

function capture() {
  canvas.width = video.videoWidth || 640;
  canvas.height = video.videoHeight || 480;
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
  return new Promise(function (resolve) {
    canvas.toBlob(resolve, 'image/jpeg', 0.85);
  });
}

function setRoiState(state) {
  roiBox.className = 'roi-box roi-' + state;
  absentMask.classList.toggle('d-none', state !== 'absent');
}

function renderVerify(data, previewUrl) {
  const level = RESULT_CLASS[data.result] || 'secondary';
  let html = '<img src="' + previewUrl + '" class="result-image mb-3" alt="核验抓拍">';
  html += '<div class="alert alert-' + level + ' py-2 mb-2">' + escapeHtml(data.message) + '</div>';

  if (data.person) {
    html += '<table class="table table-sm mb-2">' +
      '<tr><th style="width: 84px;">姓名</th><td>' + escapeHtml(data.person.name) + '</td></tr>' +
      '<tr><th>准考证号</th><td>' + escapeHtml(data.person.code) + '</td></tr>' +
      '<tr><th>驾校</th><td>' + escapeHtml(data.person.department) + '</td></tr>' +
      '</table>';
  }
  if (data.distance !== null && data.distance !== undefined) {
    html += '<div class="text-muted small">距离：' + data.distance +
      '　相似度：' + data.similarity + '%　记录编号：' + data.log_id + '</div>';
  }
  document.getElementById('result-box').innerHTML = html;
}

async function doVerify() {
  if (!stream) {
    toast('请先打开摄像头', 'error');
    return;
  }
  const button = document.getElementById('btn-verify');
  button.disabled = true;
  button.textContent = '核验中…';
  document.getElementById('result-box').innerHTML = '<p class="text-muted">正在比对，请稍候…</p>';

  const blob = await capture();
  const previewUrl = URL.createObjectURL(blob);
  const formData = new FormData();
  formData.append('image', blob, 'verify.jpg');

  try {
    const res = await postForm('/api/verify/', formData);
    if (!res.status) {
      toast(res.error || '核验失败', 'error');
      document.getElementById('result-box').innerHTML =
        '<p class="text-danger">' + escapeHtml(res.error) + '</p>';
      return;
    }
    renderVerify(res.data, previewUrl);
    if (res.data.result === 'success') {
      document.getElementById('btn-monitor').disabled = false;
      renderMonitor({
        state: 'normal',
        message: '核验通过，点击“开始监测”进入在座监测',
        absent_seconds: res.data.candidate ? res.data.candidate.absent_seconds : 0,
        limit: CFG.limit,
        remaining: CFG.limit,
        terminated: false
      });
      toast('核验通过');
    } else {
      document.getElementById('btn-monitor').disabled = true;
    }
  } catch (error) {
    toast('网络异常，请检查服务是否启动', 'error');
  } finally {
    button.disabled = false;
    button.textContent = '核验身份';
  }
}

function renderMonitor(data) {
  const level = STATE_CLASS[data.state] || 'secondary';
  const badge = document.getElementById('monitor-badge');
  badge.className = 'badge bg-' + level;
  badge.textContent = data.terminated ? '已终止' : (data.state === 'normal' ? '正常' : '异常');

  setRoiState(data.state === 'normal' ? 'normal'
    : (data.state === 'absent' ? 'absent'
      : (data.state === 'identity_mismatch' ? 'danger' : 'warn')));

  const percent = Math.min(100, Math.round(data.absent_seconds / data.limit * 100));
  const barClass = percent >= 100 ? 'bg-danger'
    : (data.absent_seconds >= CFG.warn ? 'bg-warning' : 'bg-success');

  let html = '<div class="alert alert-' + level + ' py-2 mb-2">' + escapeHtml(data.message) + '</div>';
  html += '<div class="d-flex justify-content-between small text-muted mb-1">' +
    '<span>累计离座</span><span>' + data.absent_seconds + ' / ' + data.limit + ' 秒</span></div>';
  html += '<div class="progress mb-2" style="height: 10px;">' +
    '<div class="progress-bar ' + barClass + '" style="width: ' + percent + '%"></div></div>';
  html += '<div class="text-muted small">剩余 ' + data.remaining + ' 秒触发自动终止</div>';

  if (data.terminated) {
    html += '<div class="alert alert-danger mt-2 mb-0 py-2">本场考试已自动终止' +
      (data.terminate_reason ? '：' + escapeHtml(data.terminate_reason) : '') +
      '。请联系考场管理员。</div>';
  }

  document.getElementById('monitor-box').innerHTML = html;

  if (data.terminated) {
    stopMonitor(true);
    monitored = true;
    badge.className = 'badge bg-danger';
    badge.textContent = '已终止';
    const button = document.getElementById('btn-monitor');
    button.textContent = '考试已终止';
    button.disabled = true;
  }
}

async function doMonitor() {
  if (!stream || monitorBusy) return;
  if (video.videoWidth === 0) return;

  monitorBusy = true;
  try {
    const blob = await capture();
    const formData = new FormData();
    formData.append('image', blob, 'monitor.jpg');
    formData.append('candidate_id', CFG.candidateId);
    const res = await postForm('/api/monitor/', formData);
    if (!res.status) {
      toast(res.error || '监测失败', 'error');
      return;
    }
    renderMonitor(res.data);
  } catch (error) {
    // 单次网络抖动不打断监测循环
    console.warn('monitor failed', error);
  } finally {
    monitorBusy = false;
  }
}

function toggleMonitor() {
  const button = document.getElementById('btn-monitor');
  if (monitorTimer) {
    stopMonitor(false);
    return;
  }
  if (!stream) {
    toast('请先打开摄像头', 'error');
    return;
  }
  monitored = true;
  button.textContent = '停止监测';
  toast('在座监测已开启，每 ' + CFG.interval + ' 秒检测一次');
  doMonitor();
  monitorTimer = setInterval(doMonitor, CFG.interval * 1000);
}

document.getElementById('btn-open').addEventListener('click', openCamera);
document.getElementById('btn-close').addEventListener('click', closeCamera);
document.getElementById('btn-verify').addEventListener('click', doVerify);
document.getElementById('btn-monitor').addEventListener('click', toggleMonitor);

// 进入页面时按已有状态提示：已终止不可再考，已核验可直接监测
(function bootstrapState() {
  if (CFG.status === 'terminated') {
    const badge = document.getElementById('monitor-badge');
    badge.className = 'badge bg-danger';
    badge.textContent = '已终止';
    document.getElementById('monitor-box').innerHTML =
      '<div class="alert alert-danger mb-0 py-2">本场考试已终止' +
      (CFG.terminateReason ? '：' + escapeHtml(CFG.terminateReason) : '') +
      '。请联系考场管理员。</div>';
    document.getElementById('btn-monitor').disabled = true;
    document.getElementById('btn-verify').disabled = true;
    return;
  }
  if (CFG.status === 'verified') {
    document.getElementById('monitor-box').innerHTML =
      '<p class="text-muted mb-0">您已完成身份核验，打开摄像头后可直接开始监测。</p>';
  }
})();

window.addEventListener('beforeunload', function () {
  if (monitorTimer) clearInterval(monitorTimer);
  if (stream) stream.getTracks().forEach(function (track) { track.stop(); });
});
