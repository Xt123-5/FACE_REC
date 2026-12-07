from datetime import date, timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate

from ..models import ExamCandidate, ExamSession, MonitorLog, RecognizeLog
from ..utils.access import staff_required
from ..utils.response import ok


@staff_required
def stats(request):
    today = date.today()
    today_verify = RecognizeLog.objects.filter(created_at__date=today)
    today_monitor = MonitorLog.objects.filter(created_at__date=today)

    total = today_verify.count()
    success = today_verify.filter(result=RecognizeLog.RESULT_SUCCESS).count()
    failed = total - success
    rate = round(success / total * 100, 1) if total else 0.0

    violations = today_monitor.filter(violation=True).count()
    terminated = ExamCandidate.objects.filter(
        status=ExamCandidate.STATUS_TERMINATED
    ).count()

    # 今日核验结果分布（六类 + 不在名单，缺的补 0）
    result_map = dict(today_verify.values_list("result").annotate(count=Count("id")))
    distribution = [
        {"result": value, "label": label, "count": result_map.get(value, 0)}
        for value, label in RecognizeLog.RESULT_CHOICES
    ]

    # 今日监测状态分布
    monitor_map = dict(today_monitor.values_list("state").annotate(count=Count("id")))
    monitor_distribution = [
        {"state": value, "label": label, "count": monitor_map.get(value, 0)}
        for value, label in MonitorLog.STATE_CHOICES
    ]

    # 近 7 天核验次数
    start = today - timedelta(days=6)
    week_rows = (
        RecognizeLog.objects.filter(created_at__date__gte=start)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"))
    )
    week_map = {row["day"]: row["count"] for row in week_rows}

    labels, counts = [], []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        labels.append(day.strftime("%m-%d"))
        counts.append(week_map.get(day, 0))

    # 场次概览
    sessions = [
        {
            "id": session.id,
            "name": session.name,
            "subject": session.get_subject_display(),
            "room": session.room,
            "total": session.total_count,
            "verified": session.verified_count,
            "terminated": session.terminated_count,
        }
        for session in ExamSession.objects.all()[:5]
    ]

    return ok(
        {
            "today": {
                "total": total,
                "success": success,
                "failed": failed,
                "rate": rate,
                "violations": violations,
                "terminated": terminated,
            },
            "distribution": distribution,
            "monitor_distribution": monitor_distribution,
            "week": {"labels": labels, "counts": counts},
            "sessions": sessions,
        }
    )
