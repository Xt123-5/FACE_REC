from django.contrib import admin

from .models import (
    ExamCandidate,
    ExamSession,
    FaceFeature,
    MonitorLog,
    Person,
    RecognizeLog,
)


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "status", "created_at")
    search_fields = ("code", "name")
    list_filter = ("status", "department")


@admin.register(FaceFeature)
class FaceFeatureAdmin(admin.ModelAdmin):
    list_display = ("person", "created_at")


class ExamCandidateInline(admin.TabularInline):
    model = ExamCandidate
    extra = 0
    fields = ("person", "status", "absent_seconds", "violation_count", "terminate_reason")


@admin.register(ExamSession)
class ExamSessionAdmin(admin.ModelAdmin):
    list_display = ("name", "subject", "room", "start_time", "status", "total_count")
    list_filter = ("subject", "status")
    search_fields = ("name", "room")
    inlines = [ExamCandidateInline]


@admin.register(ExamCandidate)
class ExamCandidateAdmin(admin.ModelAdmin):
    list_display = ("session", "person", "status", "absent_seconds", "violation_count", "verified_at")
    list_filter = ("status", "session__subject")


@admin.register(RecognizeLog)
class RecognizeLogAdmin(admin.ModelAdmin):
    list_display = ("id", "session", "person", "result", "distance", "created_at")
    list_filter = ("result", "session")


@admin.register(MonitorLog)
class MonitorLogAdmin(admin.ModelAdmin):
    list_display = ("id", "session", "candidate", "state", "violation", "absent_seconds", "created_at")
    list_filter = ("state", "violation")
