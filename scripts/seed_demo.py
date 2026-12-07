"""给演示准备一批克制的初始记录，避免截图时记录页空着。

做三件事：
1. 清掉旧的核验/监测记录与抓拍图；
2. 让 P002 连续离座到 30 秒，自动终止（演示“累计终止”）；
3. 让 P003 分别用陌生脸和无人脸核验失败（演示七种结果里的两种）。

运行：python scripts/seed_demo.py
"""

import os
import sys

import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "simpleface.settings")
django.setup()

from django.conf import settings                       # noqa: E402
from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import Client                         # noqa: E402

from faceapp.models import (                           # noqa: E402
    ExamCandidate,
    ExamSession,
    MonitorLog,
    Person,
    RecognizeLog,
)

PHOTOS = os.path.join(BASE_DIR, "photos")


def photo(name):
    with open(os.path.join(PHOTOS, name), "rb") as file_obj:
        return SimpleUploadedFile(name, file_obj.read(), content_type="image/jpeg")


def clear_logs():
    for log in MonitorLog.objects.all():
        if log.image:
            log.image.delete(save=False)
    MonitorLog.objects.all().delete()
    for log in RecognizeLog.objects.all():
        if log.image:
            log.image.delete(save=False)
    RecognizeLog.objects.all().delete()


def reset_all():
    for candidate in ExamCandidate.objects.all():
        candidate.status = ExamCandidate.STATUS_PENDING
        candidate.verified_at = None
        candidate.absent_seconds = 0
        candidate.violation_count = 0
        candidate.terminate_reason = ""
        candidate.save()


def main():
    clear_logs()
    reset_all()

    session = ExamSession.objects.filter(subject=ExamSession.SUBJECT_1).first()
    if session is None:
        print("没有科目一场次，请先运行 scripts/init_data.py")
        return

    # P002：连续离座到上限，触发自动终止
    p002 = Person.objects.filter(code="P002").first()
    client2 = Client()
    client2.login(username="P002", password="1")
    limit = settings.EXAM_ABSENT_LIMIT_SECONDS
    interval = settings.EXAM_MONITOR_INTERVAL
    rounds = max(1, limit // interval)
    for _ in range(rounds):
        client2.post("/api/monitor/", {"image": photo("no_face.jpg")})
    candidate = ExamCandidate.objects.get(session=session, person=p002)
    print(f"P002 累计离座 {candidate.absent_seconds} 秒，状态：{candidate.get_status_display()}")

    # P003：陌生脸 + 无人脸，各留一条失败记录
    p003 = Person.objects.filter(code="P003").first()
    client3 = Client()
    client3.login(username="P003", password="1")
    for name in ("stranger.jpg", "no_face.jpg"):
        data = client3.post("/api/verify/", {"image": photo(name)}).json()
        print(f"P003 用 {name} 核验：{data['data']['result']}")

    print(f"\n核验记录 {RecognizeLog.objects.count()} 条，监测记录 {MonitorLog.objects.count()} 条")


if __name__ == "__main__":
    main()
