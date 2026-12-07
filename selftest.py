"""驾考理论考场系统 全流程自测（管理端 + 考生端）。

覆盖：角色分流、考生范围隔离、七种核验结果、六种监测状态、
累计离座终止、换人终止、导出与统计。

运行：python selftest.py
"""

import io
import os
import sys

import django

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "simpleface.settings")
django.setup()

from django.conf import settings                       # noqa: E402
from django.contrib.auth.models import User            # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import Client, override_settings      # noqa: E402
from openpyxl import load_workbook                     # noqa: E402

from faceapp.models import (                           # noqa: E402
    ExamCandidate,
    ExamSession,
    FaceFeature,
    MonitorLog,
    Person,
    RecognizeLog,
)
from faceapp.utils.exam import judge_state             # noqa: E402

PHOTOS = os.path.join(BASE_DIR, "photos")
PASSED = []
FAILED = []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"  OK  {name} {detail}")
    else:
        FAILED.append(name)
        print(f"  BAD {name} {detail}")


def file_bytes(name):
    with open(os.path.join(PHOTOS, name), "rb") as file_obj:
        return file_obj.read()


def upload(name):
    return SimpleUploadedFile(name, file_bytes(name), content_type="image/jpeg")


def post_image(client, url, name, extra=None):
    data = {"image": upload(name)}
    if extra:
        data.update(extra)
    return client.post(url, data)


def login(username, password):
    client = Client()
    ok_login = client.login(username=username, password=password)
    return client, ok_login


def reset_candidate(candidate):
    candidate.status = ExamCandidate.STATUS_PENDING
    candidate.verified_at = None
    candidate.absent_seconds = 0
    candidate.violation_count = 0
    candidate.terminate_reason = ""
    candidate.save()


def main():
    print("\n=== 0. 准备 ===")
    RecognizeLog.objects.all().delete()
    MonitorLog.objects.all().delete()

    check("考生只有 3 人", Person.objects.count() == 3, f"{Person.objects.count()}")
    session = ExamSession.objects.filter(subject=ExamSession.SUBJECT_1).first()
    check("科目一场次存在", session is not None)
    if session is None:
        return 1
    check("科目四场次存在",
          ExamSession.objects.filter(subject=ExamSession.SUBJECT_4).exists())

    for person in Person.objects.all():
        ExamCandidate.objects.get_or_create(session=session, person=person)
    for candidate in session.candidates.all():
        reset_candidate(candidate)

    check("三名考生都已绑定登录账号",
          all(person.user_id for person in Person.objects.all()))

    print("\n=== 1. 角色分流 ===")
    anon = Client()
    response = anon.get("/verify/")
    check("未登录访问核验页会跳转登录", response.status_code == 302,
          f"status={response.status_code}")

    admin, admin_ok = login("a", "a")
    check("管理员登录成功", admin_ok)
    response = admin.get("/")
    check("管理员根路径进看板",
          response.status_code == 302 and response["Location"] == "/dashboard/",
          response.get("Location", ""))

    for url, label in (("/dashboard/", "统计看板"), ("/sessions/", "场次管理"),
                       ("/persons/", "考生管理"), ("/records/", "核验记录")):
        response = admin.get(url)
        check(f"管理员可打开{label}", response.status_code == 200,
              f"status={response.status_code}")

    response = admin.get("/verify/")
    check("管理员访问核验台会跳回看板",
          response.status_code == 302 and response["Location"] == "/dashboard/")
    check("管理端导航不含摄像头", "打开摄像头" not in admin.get("/dashboard/").content.decode("utf-8"))

    candidate1, c1_ok = login("P001", "1")
    check("考生 P001 登录成功", c1_ok)
    response = candidate1.get("/")
    check("考生根路径进核验页",
          response.status_code == 302 and response["Location"] == "/verify/")

    html = candidate1.get("/verify/").content.decode("utf-8")
    check("考生核验页有摄像头", "打开摄像头" in html)
    check("考生核验页显示本人姓名", "张三" in html)
    check("考生核验页没有场次下拉", "session-select" not in html)

    for url, label in (("/sessions/", "场次管理"), ("/persons/", "考生管理"),
                       ("/records/", "核验记录"), ("/dashboard/", "统计看板")):
        response = candidate1.get(url)
        check(f"考生访问{label}被拦回核验页",
              response.status_code == 302 and response["Location"] == "/verify/",
              response.get("Location", ""))

    response = candidate1.get("/api/records/")
    check("考生调用管理接口被拒绝",
          response.status_code == 403 and response.json()["status"] is False,
          f"status={response.status_code}")

    print("\n=== 2. 核验接口（考生本人） ===")
    data = post_image(candidate1, "/api/verify/", "P001.jpg").json()
    check("本人核验通过", data["status"] and data["data"]["result"] == "success",
          data["data"].get("message", ""))
    check("核验返回本人姓名", data["data"]["person"]["name"] == "张三")
    check("核验带出本场考生记录", data["data"]["candidate"]["code"] == "P001")
    candidate_p1 = ExamCandidate.objects.get(session=session, person__code="P001")
    check("核验后状态为已核验", candidate_p1.status == ExamCandidate.STATUS_VERIFIED)

    data = post_image(candidate1, "/api/verify/", "P002.jpg").json()
    check("拿别人的脸核验被拒", data["data"]["result"] == "not_in_session",
          data["data"]["result"])
    check("拒绝时提示不一致", "不一致" in data["data"]["message"], data["data"]["message"])

    data = post_image(candidate1, "/api/verify/", "no_face.jpg").json()
    check("无人脸判定正确", data["data"]["result"] == "no_face")
    data = post_image(candidate1, "/api/verify/", "multi_face.jpg").json()
    check("多人脸判定正确", data["data"]["result"] == "multi_face")
    data = post_image(candidate1, "/api/verify/", "too_small.jpg").json()
    check("人脸过小判定正确", data["data"]["result"] == "too_small")

    data = post_image(admin, "/api/verify/", "P001.jpg").json()
    check("管理端调用核验接口被拒", data["status"] is False and "管理端" in data["error"],
          data.get("error", ""))

    print("\n=== 3. 在座监测（考生本人） ===")
    reset_candidate(candidate_p1)
    data = post_image(candidate1, "/api/monitor/", "P001.jpg",
                      {"candidate_id": candidate_p1.id}).json()
    check("正常在座判定正确", data["data"]["state"] == "normal", data["data"]["state"])
    check("正常在座不累计", data["data"]["absent_seconds"] == 0)

    data = post_image(candidate1, "/api/monitor/", "no_face.jpg").json()
    check("画面无人判定为离座", data["data"]["state"] == "absent")
    check("离座累计一个间隔",
          data["data"]["absent_seconds"] == settings.EXAM_MONITOR_INTERVAL,
          f"{data['data']['absent_seconds']}")

    data = post_image(candidate1, "/api/monitor/", "multi_face.jpg").json()
    check("多人入镜判定正确", data["data"]["state"] == "multi_face")
    data = post_image(candidate1, "/api/monitor/", "too_small.jpg").json()
    check("人脸过小判定正确", data["data"]["state"] == "too_small")

    other = ExamCandidate.objects.get(session=session, person__code="P002")
    data = post_image(candidate1, "/api/monitor/", "P001.jpg",
                      {"candidate_id": other.id}).json()
    check("不能监测别人的考试状态", data["status"] is False, data.get("error", ""))

    # 换人：P001 的账号拍到 P002 的脸
    data = post_image(candidate1, "/api/monitor/", "P002.jpg").json()
    check("中途换人判定为身份不符", data["data"]["state"] == "identity_mismatch",
          data["data"]["state"])
    check("换人立即终止", data["data"]["terminated"] is True)
    candidate_p1.refresh_from_db()
    check("终止原因写入数据库",
          candidate_p1.status == ExamCandidate.STATUS_TERMINATED
          and "替考" in candidate_p1.terminate_reason,
          candidate_p1.terminate_reason)

    data = post_image(candidate1, "/api/verify/", "P001.jpg").json()
    check("已终止后不能再次核验", data["data"]["result"] == "not_in_session")
    check("终止原因回显", "终止" in data["data"]["message"], data["data"]["message"])
    html = candidate1.get("/verify/").content.decode("utf-8")
    check("已终止考生进入页面即提示", "已终止" in html)

    data = admin.post(f"/api/candidates/{candidate_p1.id}/reset/").json()
    check("管理员可重置考生", data["status"] is True)
    candidate_p1.refresh_from_db()
    check("重置后回到待核验",
          candidate_p1.status == ExamCandidate.STATUS_PENDING
          and candidate_p1.absent_seconds == 0)

    print("\n=== 4. 累计离座自动终止 ===")
    candidate2, c2_ok = login("P002", "1")
    check("考生 P002 登录成功", c2_ok)
    candidate_p2 = ExamCandidate.objects.get(session=session, person__code="P002")
    reset_candidate(candidate_p2)

    with override_settings(EXAM_ABSENT_LIMIT_SECONDS=6, EXAM_WARN_SECONDS=2):
        post_image(candidate2, "/api/monitor/", "no_face.jpg")
        data = post_image(candidate2, "/api/monitor/", "no_face.jpg").json()
        check("累计未达上限不终止", data["data"]["terminated"] is False,
              f"absent={data['data']['absent_seconds']}")
        check("到预警值提示倒计时", "剩余" in data["data"]["message"],
              data["data"]["message"])
        data = post_image(candidate2, "/api/monitor/", "no_face.jpg").json()

    check("累计达上限自动终止", data["data"]["terminated"] is True)
    candidate_p2.refresh_from_db()
    check("终止原因含累计离座",
          candidate_p2.status == ExamCandidate.STATUS_TERMINATED
          and "累计离座" in candidate_p2.terminate_reason,
          candidate_p2.terminate_reason)
    check("终止后剩余为 0", data["data"]["remaining"] == 0)

    admin.post(f"/api/candidates/{candidate_p2.id}/reset/")

    print("\n=== 5. 未安排场次的考生 ===")
    candidate_p3 = ExamCandidate.objects.get(session=session, person__code="P003")
    candidate_p3.delete()
    candidate3, c3_ok = login("P003", "1")
    check("考生 P003 登录成功", c3_ok)
    html = candidate3.get("/verify/").content.decode("utf-8")
    check("无场次时页面给出提示", "还没有被安排考试场次" in html)
    data = post_image(candidate3, "/api/verify/", "P003.jpg").json()
    check("无场次核验返回不在名单", data["data"]["result"] == "not_in_session")
    ExamCandidate.objects.get_or_create(session=session, person=candidate_p3.person)

    print("\n=== 6. 监控框判定（纯函数） ===")
    check("居中且完整 -> normal",
          judge_state({"result": "ok", "box": [250, 150, 390, 330],
                       "width": 640, "height": 480}) == "normal")
    check("贴左边缘 -> offset",
          judge_state({"result": "ok", "box": [0, 150, 100, 300],
                       "width": 640, "height": 480}) == "offset")
    check("贴上边缘 -> offset",
          judge_state({"result": "ok", "box": [250, 0, 390, 100],
                       "width": 640, "height": 480}) == "offset")
    check("超出画面 -> offset",
          judge_state({"result": "ok", "box": [-40, 150, 120, 330],
                       "width": 640, "height": 480}) == "offset")
    check("无人脸 -> absent",
          judge_state({"result": "no_face", "width": 640, "height": 480}) == "absent")
    check("多人脸 -> multi_face",
          judge_state({"result": "multi_face", "width": 640, "height": 480}) == "multi_face")
    check("过小 -> too_small",
          judge_state({"result": "too_small", "width": 640, "height": 480}) == "too_small")
    check("缺尺寸按离座处理", judge_state({"result": "ok", "box": [1, 2, 3, 4]}) == "absent")

    print("\n=== 7. 场次、考生与底库（管理端） ===")
    data = admin.get("/api/sessions/").json()
    check("场次列表只有 2 个", len(data["data"]["list"]) == 2,
          f"{len(data['data']['list'])}")
    first = data["data"]["list"][0]
    check("场次字段完整",
          all(key in first for key in ("name", "subject_text", "room", "start_time", "total")))

    data = admin.get("/api/persons/").json()
    check("考生列表只有 3 人", data["data"]["total"] == 3, f"{data['data']['total']}")

    payload = {"code": "P009", "name": "自测考生", "department": "自测驾校",
               "status": "active", "remark": ""}
    data = admin.post("/api/persons/save/", data=payload,
                      content_type="application/json").json()
    check("新增考生成功", data["status"] is True)
    new_id = data["data"]["id"] if data["status"] else None
    check("新增考生自动开通账号",
          User.objects.filter(username="P009").exists())
    check("新账号能登录", Client().login(username="P009", password="1"))

    data = admin.post(f"/api/persons/{new_id}/delete/").json()
    check("删除考生成功", data["status"] is True)
    check("删除考生同时删除账号", not User.objects.filter(username="P009").exists())

    person = Person.objects.get(code="P001")
    data = post_image(admin, "/api/face/register/", "P001_2.jpg",
                      {"person_id": person.id}).json()
    check("管理员可重录人脸", data["status"] and data["data"]["result"] == "ok",
          data["data"].get("message", ""))
    check("重录后仍只有一条特征",
          FaceFeature.objects.filter(person=person).count() == 1)

    print("\n=== 8. 记录、导出与统计 ===")
    data = admin.get("/api/records/?page=1").json()
    check("核验记录接口正常", data["status"] and data["data"]["total"] > 0,
          f"total={data['data']['total']}")
    data = admin.get("/api/records/?result=not_in_session").json()
    check("按结果筛选生效",
          all(item["result"] == "not_in_session" for item in data["data"]["list"])
          and data["data"]["total"] > 0)

    data = admin.get("/api/monitor_logs/?violation=1").json()
    check("监测记录接口正常", data["status"] and data["data"]["total"] > 0)
    check("违规筛选只返回违规",
          all(item["violation"] for item in data["data"]["list"]))

    response = admin.get("/api/records/export/")
    check("核验记录导出 xlsx",
          response.status_code == 200 and "spreadsheet" in response["Content-Type"])
    workbook = load_workbook(io.BytesIO(response.content))
    sheet = workbook.active
    check("导出表头正确", sheet.cell(1, 1).value == "序号" and sheet.cell(1, 5).value == "结果")
    check("导出含数据行", sheet.max_row > 1, f"rows={sheet.max_row}")

    response = admin.get("/api/monitor_logs/export/")
    check("监测记录导出 xlsx",
          response.status_code == 200 and "spreadsheet" in response["Content-Type"])

    data = admin.get("/api/stats/").json()
    check("统计接口正常", data["status"] is True)
    check("统计卡片字段齐全",
          all(key in data["data"]["today"] for key in
              ("total", "success", "failed", "rate", "violations", "terminated")))
    check("结果分布覆盖七种结果",
          len(data["data"]["distribution"]) == len(RecognizeLog.RESULT_CHOICES))
    check("监测分布覆盖六种状态",
          len(data["data"]["monitor_distribution"]) == len(MonitorLog.STATE_CHOICES))
    check("近 7 天有 7 个点", len(data["data"]["week"]["labels"]) == 7)
    check("场次概览只有 2 条", len(data["data"]["sessions"]) == 2)

    print("\n=== 9. 数据完整性 ===")
    check("监测日志已落库", MonitorLog.objects.count() > 0,
          f"count={MonitorLog.objects.count()}")
    check("核验日志已落库", RecognizeLog.objects.count() > 0)
    check("抓拍图文件存在",
          all(log.image and os.path.exists(log.image.path)
              for log in MonitorLog.objects.all()[:5]))
    check("三名考生都有底库",
          all(person.faces.exists() for person in Person.objects.all()))

    print("\n" + "=" * 60)
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：")
        for name in FAILED:
            print("  -", name)
    print("=" * 60)
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
