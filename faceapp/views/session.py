from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods

from ..models import ExamCandidate, ExamSession, Person
from ..utils.access import staff_required
from ..utils.response import fail, ok


def _session_payload(session):
    return {
        "id": session.id,
        "name": session.name,
        "subject": session.subject,
        "subject_text": session.get_subject_display(),
        "room": session.room,
        "start_time": session.start_time.strftime("%Y-%m-%d %H:%M"),
        "status": session.status,
        "status_text": session.get_status_display(),
        "total": session.total_count,
        "verified": session.verified_count,
        "terminated": session.terminated_count,
    }


@staff_required
def session_list(request):
    sessions = ExamSession.objects.all()
    return ok({"list": [_session_payload(item) for item in sessions]})


@staff_required
@require_http_methods(["POST"])
def session_save(request):
    import json

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return fail("请求格式错误")
    if not isinstance(payload, dict):
        return fail("请求格式错误")

    name = (payload.get("name") or "").strip()
    subject = payload.get("subject") or ExamSession.SUBJECT_1
    room = (payload.get("room") or "").strip()
    start_text = (payload.get("start_time") or "").strip()

    if not name or not room or not start_text:
        return fail("场次名称、考场、开考时间不能为空")
    if subject not in dict(ExamSession.SUBJECT_CHOICES):
        return fail("考试科目只能是科目一或科目四")

    try:
        start_time = datetime.strptime(start_text, "%Y-%m-%dT%H:%M")
    except ValueError:
        try:
            start_time = datetime.strptime(start_text, "%Y-%m-%d %H:%M")
        except ValueError:
            return fail("开考时间格式应为 2026-12-07T09:00")

    session_id = payload.get("id")
    if session_id:
        session = ExamSession.objects.filter(pk=session_id).first()
        if session is None:
            return fail("场次不存在")
    else:
        session = ExamSession()

    session.name = name
    session.subject = subject
    session.room = room
    session.start_time = start_time
    status = payload.get("status") or ExamSession.STATUS_ONGOING
    if status not in dict(ExamSession.STATUS_CHOICES):
        return fail("场次状态不合法")
    session.status = status
    session.save()
    return ok({"id": session.id})


@staff_required
@require_http_methods(["POST"])
def session_delete(request, session_id):
    deleted, _ = ExamSession.objects.filter(pk=session_id).delete()
    if not deleted:
        return fail("场次不存在")
    return ok()


@staff_required
def session_candidates(request, session_id):
    session = ExamSession.objects.filter(pk=session_id).first()
    if session is None:
        return fail("场次不存在")

    rows = [
        {
            "id": item.id,
            "person_id": item.person_id,
            "code": item.person.code,
            "name": item.person.name,
            "department": item.person.department,
            "status": item.status,
            "status_text": item.get_status_display(),
            "absent_seconds": item.absent_seconds,
            "violation_count": item.violation_count,
            "terminate_reason": item.terminate_reason,
            "has_face": item.person.faces.exists(),
        }
        for item in session.candidates.select_related("person").all()
    ]
    return ok({"session": _session_payload(session), "list": rows})


@staff_required
@require_http_methods(["POST"])
def session_assign(request, session_id):
    """把考生加入本场名单。body 支持 person_ids 列表，或 all_active=true。"""
    import json

    session = ExamSession.objects.filter(pk=session_id).first()
    if session is None:
        return fail("场次不存在")

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return fail("请求格式错误")

    if payload.get("all_active"):
        persons = Person.objects.filter(status=Person.STATUS_ACTIVE)
    else:
        ids = payload.get("person_ids") or []
        if not ids:
            return fail("请选择要加入的考生")
        persons = Person.objects.filter(id__in=ids, status=Person.STATUS_ACTIVE)

    created = 0
    for person in persons:
        _, is_new = ExamCandidate.objects.get_or_create(session=session, person=person)
        if is_new:
            created += 1

    return ok({"created": created, "total": session.candidates.count()})


@staff_required
@require_http_methods(["POST"])
def candidate_remove(request, candidate_id):
    ExamCandidate.objects.filter(pk=candidate_id).delete()
    return ok()


@staff_required
def person_options(request):
    """可加入场次的在册考生（排除已在名单里的）。"""
    session_id = request.GET.get("session_id")
    queryset = Person.objects.filter(status=Person.STATUS_ACTIVE)
    if session_id:
        queryset = queryset.exclude(exam_candidates__session_id=session_id)
    rows = [
        {
            "id": person.id,
            "code": person.code,
            "name": person.name,
            "department": person.department,
            "has_face": person.faces.exists(),
        }
        for person in queryset.order_by("code")
    ]
    return ok({"list": rows})
