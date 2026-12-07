from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from ..models import ExamCandidate, ExamSession
from ..utils.access import candidate_of, staff_required


@login_required
def index(request):
    """按角色分流：管理端进看板，考生进核验页。"""
    if request.user.is_staff:
        return redirect("dashboard_page")
    return redirect("verify_page")


@login_required
def verify_page(request):
    """考生端：只看得到自己的考试与核验。"""
    if request.user.is_staff:
        return redirect("dashboard_page")

    person = candidate_of(request.user)
    if person is None:
        # 普通账号但没绑考生档案，没有可参加的考试
        return render(request, "verify.html", {
            "candidate": None,
            "session": None,
            "no_profile": True,
            "monitor_interval": settings.EXAM_MONITOR_INTERVAL,
            "absent_limit": settings.EXAM_ABSENT_LIMIT_SECONDS,
            "warn_seconds": settings.EXAM_WARN_SECONDS,
            "roi_margin": settings.EXAM_ROI_MARGIN,
        })

    candidate = (
        ExamCandidate.objects.select_related("session", "person")
        .filter(person=person)
        .order_by("session__start_time", "id")
        .first()
    )
    return render(request, "verify.html", {
        "candidate": candidate,
        "session": candidate.session if candidate else None,
        "no_profile": False,
        "monitor_interval": settings.EXAM_MONITOR_INTERVAL,
        "absent_limit": settings.EXAM_ABSENT_LIMIT_SECONDS,
        "warn_seconds": settings.EXAM_WARN_SECONDS,
        "roi_margin": settings.EXAM_ROI_MARGIN,
    })


@staff_required
def person_page(request):
    return render(request, "persons.html")


@staff_required
def session_page(request):
    context = {"sessions": ExamSession.objects.all()}
    return render(request, "sessions.html", context)


@staff_required
def record_page(request):
    return render(request, "records.html", {"sessions": ExamSession.objects.all()})


@staff_required
def dashboard_page(request):
    return render(request, "dashboard.html")
