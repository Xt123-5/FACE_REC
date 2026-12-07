"""初始化账号、考生档案与考试场次。

运行：
    python scripts/init_data.py            # 幂等补齐，不动已有数据
    python scripts/init_data.py --fresh    # 清空业务数据后重建（演示前重置用）
"""

import os
import sys
from datetime import datetime, timedelta

import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "simpleface.settings")
django.setup()

from django.contrib.auth.models import User          # noqa: E402

from faceapp.models import (                         # noqa: E402
    ExamCandidate,
    ExamSession,
    FaceFeature,
    MonitorLog,
    Person,
    RecognizeLog,
)

# 考生档案：准考证号、姓名、驾校/报名点
PEOPLE = [
    ("P001", "张三", "市中驾校"),
    ("P002", "李四", "市中驾校"),
    ("P003", "王五", "东兴驾校"),
]

# 每个考生一个登录账号：用户名 = 准考证号
CANDIDATE_PASSWORD = "1"

# 管理员账号
ADMIN_USERNAME = "a"
ADMIN_PASSWORD = "a"

# 场次：名称、科目、考场、开考时间偏移（小时，相对今天 09:00）、是否把考生排进来
SESSIONS = [
    ("12月7日上午科目一场次", ExamSession.SUBJECT_1, "理论考场 A 区", 0, True),
    ("12月7日下午科目四场次", ExamSession.SUBJECT_4, "理论考场 B 区", 6, False),
]


def wipe():
    """清空业务数据与抓拍文件，保留管理员账号 admin。"""
    for log in MonitorLog.objects.all():
        if log.image:
            log.image.delete(save=False)
    MonitorLog.objects.all().delete()

    for log in RecognizeLog.objects.all():
        if log.image:
            log.image.delete(save=False)
    RecognizeLog.objects.all().delete()

    for feature in FaceFeature.objects.all():
        if feature.image:
            feature.image.delete(save=False)

    ExamCandidate.objects.all().delete()
    ExamSession.objects.all().delete()
    Person.objects.all().delete()

    codes = [code for code, _, _ in PEOPLE]
    User.objects.filter(username__in=codes).delete()
    print("已清空考生、场次、记录与抓拍文件")


def main():
    fresh = "--fresh" in sys.argv
    if fresh:
        wipe()

    admin = User.objects.filter(username=ADMIN_USERNAME).first()
    if admin is None:
        # 兼容旧库：把原来的 admin 改名并重置密码，保留其超级用户与权限
        legacy = User.objects.filter(username="admin").first()
        if legacy is not None:
            legacy.username = ADMIN_USERNAME
            legacy.set_password(ADMIN_PASSWORD)
            legacy.save()
            print(f"已把管理员 admin 改名为 {ADMIN_USERNAME}，密码设为 {ADMIN_PASSWORD}")
        else:
            User.objects.create_superuser(ADMIN_USERNAME, "", ADMIN_PASSWORD)
            print(f"已创建管理员：{ADMIN_USERNAME} / {ADMIN_PASSWORD}")

    # 清理不在名单里的旧考生与场次，保证演示数据只有 3 人 2 场
    keep_codes = [code for code, _, _ in PEOPLE]
    Person.objects.exclude(code__in=keep_codes).delete()
    keep_names = [name for name, _, _, _, _ in SESSIONS]
    ExamSession.objects.exclude(name__in=keep_names).delete()

    for code, name, department in PEOPLE:
        person, _ = Person.objects.update_or_create(
            code=code, defaults={"name": name, "department": department}
        )
        user = User.objects.filter(username=code).first()
        if user is None:
            user = User.objects.create_user(code, "", CANDIDATE_PASSWORD)
        elif not user.check_password(CANDIDATE_PASSWORD):
            user.set_password(CANDIDATE_PASSWORD)
            user.save(update_fields=["password"])
            print(f"已把考生 {code} 的密码重置为 {CANDIDATE_PASSWORD}")
        if person.user_id != user.id:
            person.user = user
            person.save(update_fields=["user"])

    print(f"考生档案 {Person.objects.count()} 人，考生账号密码统一为 {CANDIDATE_PASSWORD}")

    base = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    for name, subject, room, offset, enroll in SESSIONS:
        session, _ = ExamSession.objects.update_or_create(
            name=name,
            defaults={
                "subject": subject,
                "room": room,
                "start_time": base + timedelta(hours=offset),
                "status": ExamSession.STATUS_ONGOING,
            },
        )
        if enroll:
            for person in Person.objects.all():
                ExamCandidate.objects.get_or_create(session=session, person=person)
        print(f"场次「{session.name}」名单人数：{session.candidates.count()}")

    print("\n登录说明：")
    print(f"  管理端：{ADMIN_USERNAME} / {ADMIN_PASSWORD} → 统计看板")
    print("  考生端：" + "、".join(keep_codes) + f" / {CANDIDATE_PASSWORD} → 我的考试")


if __name__ == "__main__":
    main()
