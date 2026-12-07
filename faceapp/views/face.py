import io

from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from ..models import ExamCandidate, ExamSession, FaceFeature, Person, RecognizeLog
from ..utils.access import candidate_of
from ..utils.exam import apply_monitor, judge_state, write_log
from ..utils.face import RESULT_MESSAGES, analyze, match, validate_upload
from ..utils.response import fail, ok


def _person_payload(person):
    if person is None:
        return None
    return {
        "id": person.id,
        "code": person.code,
        "name": person.name,
        "department": person.department,
    }


def _candidate_payload(candidate):
    if candidate is None:
        return None
    return {
        "id": candidate.id,
        "person_id": candidate.person_id,
        "name": candidate.person.name,
        "code": candidate.person.code,
        "department": candidate.person.department,
        "status": candidate.status,
        "status_text": candidate.get_status_display(),
        "absent_seconds": candidate.absent_seconds,
        "violation_count": candidate.violation_count,
        "terminate_reason": candidate.terminate_reason,
    }


@login_required
@require_http_methods(["POST"])
def face_register(request):
    if not request.user.is_staff:
        return fail("仅管理端可维护人脸底库")

    person = Person.objects.filter(pk=request.POST.get("person_id")).first()
    if person is None:
        return fail("考生不存在")

    uploaded = request.FILES.get("image")
    error = validate_upload(uploaded)
    if error:
        return fail(error)

    raw = uploaded.read()
    try:
        analysis = analyze(io.BytesIO(raw))
    except Exception:
        return fail("图片无法解析，请更换 JPG / PNG 图片")
    if analysis["result"] != "ok":
        return ok({"result": analysis["result"], "message": analysis["message"]})

    # 重新录入时覆盖旧特征，保证一人一份最新底库
    FaceFeature.objects.filter(person=person).delete()
    feature = FaceFeature(person=person, embedding=analysis["embedding"])
    feature.image.save(uploaded.name, ContentFile(raw), save=True)

    return ok({
        "result": "ok",
        "message": f"{person.name} 的人脸录入成功",
        "face_id": feature.id,
    })


@login_required
@require_http_methods(["POST"])
def face_delete(request, person_id):
    if not request.user.is_staff:
        return fail("仅管理端可维护人脸底库")
    deleted, _ = FaceFeature.objects.filter(person_id=person_id).delete()
    if not deleted:
        return fail("该考生还没有录入人脸")
    return ok({"message": "已删除该考生的人脸特征"})


@login_required
@require_http_methods(["POST"])
def verify(request):
    """考生本人核验：识别身份 + 校验是否在本场名单。

    考生端只能核验自己；管理端不参与核验，避免"管理员代考"。
    """
    if request.user.is_staff:
        return fail("管理端不参与考生核验，请使用考生账号登录")

    person_self = candidate_of(request.user)
    if person_self is None:
        return fail("当前账号没有绑定考生档案")

    candidate = (
        ExamCandidate.objects.select_related("session", "person")
        .filter(person=person_self)
        .order_by("session__start_time", "id")
        .first()
    )

    uploaded = request.FILES.get("image")
    error = validate_upload(uploaded)
    if error:
        return fail(error)

    raw = uploaded.read()
    try:
        analysis = analyze(io.BytesIO(raw))
    except Exception:
        return fail("图片无法解析，请更换 JPG / PNG 图片")

    def _save(result, person=None, distance=None, message=None, candidate_obj=None):
        log = RecognizeLog(
            session=candidate.session if candidate else None,
            result=result,
            person=person if result == RecognizeLog.RESULT_SUCCESS else None,
            distance=distance,
            operator=request.user,
        )
        log.image.save("capture.jpg", ContentFile(raw), save=True)
        return ok({
            "result": result,
            "message": message or RESULT_MESSAGES.get(result, ""),
            "person": _person_payload(person) if result == "success" else None,
            "candidate": _candidate_payload(candidate_obj),
            "distance": round(distance, 4) if distance is not None else None,
            "similarity": round(max(0.0, 1 - distance) * 100, 1) if distance is not None else None,
            "log_id": log.id,
            "capture_url": log.image.url,
        })

    # 感知失败：无脸 / 多人 / 过小
    if analysis["result"] != "ok":
        return _save(analysis["result"], message=analysis["message"])

    matched = match(analysis["embedding"])
    distance = matched["distance"]

    # low / unmatched：不放行
    if matched["result"] != "success":
        return _save(matched["result"], distance=distance)

    person = matched["person"]
    if person.id != person_self.id:
        return _save(
            "not_in_session", distance=distance,
            message="检测到的人脸与当前登录考生不一致，仅限本人核验",
        )

    if candidate is None:
        return _save("not_in_session", distance=distance, message="您没有被安排考试场次")

    if candidate.status == ExamCandidate.STATUS_TERMINATED:
        return _save(
            "not_in_session", distance=distance,
            message=f"本场考试已终止：{candidate.terminate_reason}",
        )

    already = candidate.status == ExamCandidate.STATUS_VERIFIED
    candidate.status = ExamCandidate.STATUS_VERIFIED
    candidate.verified_at = candidate.verified_at or timezone.now()
    candidate.save(update_fields=["status", "verified_at"])

    return _save(
        "success", person=person, distance=distance, candidate_obj=candidate,
        message="身份核验已通过，可以开始考试" if not already
        else "您已完成核验，可直接开始监测",
    )


@login_required
@require_http_methods(["POST"])
def monitor(request):
    """考试中每 EXAM_MONITOR_INTERVAL 秒一次的在座监测。"""
    if request.user.is_staff:
        return fail("管理端不参与在座监测")

    person_self = candidate_of(request.user)
    if person_self is None:
        return fail("当前账号没有绑定考生档案")

    candidate = (
        ExamCandidate.objects.select_related("person", "session")
        .filter(person=person_self)
        .order_by("session__start_time", "id")
        .first()
    )
    if candidate is None:
        return fail("您没有被安排考试场次")

    posted_id = request.POST.get("candidate_id")
    if posted_id and str(candidate.id) != str(posted_id):
        return fail("只能监测本人的考试状态")

    uploaded = request.FILES.get("image")
    error = validate_upload(uploaded)
    if error:
        return fail(error)

    raw = uploaded.read()
    try:
        analysis = analyze(io.BytesIO(raw))
    except Exception:
        return fail("图片无法解析，请检查摄像头")

    state = judge_state(analysis)
    distance = None

    # 只有"在框内"才做身份比对，用来抓中途换人
    if analysis["result"] == "ok":
        matched = match(analysis["embedding"])
        distance = matched["distance"]
        if state == "normal":
            detected = matched["person"]
            if detected is None or detected.id != candidate.person_id:
                state = "identity_mismatch"

    result = apply_monitor(candidate, state)
    log = write_log(
        candidate, result["state"], result["violation"], raw, distance,
        result["absent_seconds"],
    )

    result.update({
        "candidate": _candidate_payload(candidate),
        "distance": round(distance, 4) if distance is not None else None,
        "log_id": log.id,
        "capture_url": log.image.url,
        "session_id": candidate.session_id,
    })
    return ok(result)


@login_required
@require_http_methods(["POST"])
def candidate_reset(request, candidate_id):
    """管理端重置考生的核验状态与累计离座时长。"""
    if not request.user.is_staff:
        return fail("仅管理端可重置考生状态")
    candidate = ExamCandidate.objects.filter(pk=candidate_id).first()
    if candidate is None:
        return fail("考生不存在")
    candidate.status = ExamCandidate.STATUS_PENDING
    candidate.verified_at = None
    candidate.absent_seconds = 0
    candidate.violation_count = 0
    candidate.terminate_reason = ""
    candidate.save()
    return ok({"message": f"{candidate.person.name} 的状态已重置"})
