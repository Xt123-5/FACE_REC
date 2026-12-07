let facePersonId = null;

function pickFace(personId) {
  facePersonId = personId;
  const input = document.getElementById('face-file');
  input.value = '';       // 允许重复选择同一张文件
  input.click();
}

async function uploadFace(event) {
  const file = event.target.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append('person_id', facePersonId);
  formData.append('image', file);

  toast('正在检测人脸，请稍候…');
  try {
    const res = await postForm('/api/face/register/', formData);
    if (!res.status) {
      toast(res.error || '录入失败', 'error');
      return;
    }
    if (res.data.result !== 'ok') {
      toast(res.data.message, 'error');
      return;
    }
    toast(res.data.message, 'success');
    loadList(currentPage);
  } catch (error) {
    toast('网络异常，请检查服务是否启动', 'error');
  }
}

async function deleteFace(personId) {
  if (!confirm('删除后该人员无法被识别，确定继续？')) return;
  const res = await postForm('/api/face/' + personId + '/delete/', new FormData());
  if (!res.status) {
    toast(res.error || '删除失败', 'error');
    return;
  }
  toast('已删除人脸特征', 'success');
  loadList(currentPage);
}

document.addEventListener('DOMContentLoaded', function () {
  document.getElementById('face-file').addEventListener('change', uploadFace);
});
