from django.conf import settings
from django.db import models


class Person(models.Model):
    """考生档案，一名考生只保留一份基础信息。"""

    STATUS_ACTIVE = "active"
    STATUS_DISABLED = "disabled"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "在册"),
        (STATUS_DISABLED, "停用"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="candidate_profile",
        verbose_name="登录账号",
    )
    code = models.CharField("准考证号", max_length=20, unique=True)
    name = models.CharField("姓名", max_length=30)
    department = models.CharField("驾校/报名点", max_length=50)
    status = models.CharField(
        "状态", max_length=10, choices=STATUS_CHOICES, default=STATUS_ACTIVE
    )
    remark = models.CharField("备注", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "person"
        verbose_name = "考生"
        verbose_name_plural = "考生"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class FaceFeature(models.Model):
    """人脸特征。一名考生可以录入多张，用于后续扩展平均特征。"""

    person = models.ForeignKey(
        Person, on_delete=models.CASCADE, related_name="faces", verbose_name="考生"
    )
    image = models.ImageField("人脸照片", upload_to="faces/")
    embedding = models.JSONField("特征向量")     # 128 个浮点数
    created_at = models.DateTimeField("录入时间", auto_now_add=True)

    class Meta:
        db_table = "face_feature"
        verbose_name = "人脸特征"
        verbose_name_plural = "人脸特征"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.person.name} 的人脸特征"


class ExamSession(models.Model):
    """考试场次：一个场次对应一间考场、一个科目、一批考生。"""

    SUBJECT_1 = "subject1"
    SUBJECT_4 = "subject4"
    SUBJECT_CHOICES = [
        (SUBJECT_1, "科目一"),
        (SUBJECT_4, "科目四"),
    ]

    STATUS_PENDING = "pending"
    STATUS_ONGOING = "ongoing"
    STATUS_FINISHED = "finished"
    STATUS_CHOICES = [
        (STATUS_PENDING, "未开始"),
        (STATUS_ONGOING, "进行中"),
        (STATUS_FINISHED, "已结束"),
    ]

    name = models.CharField("场次名称", max_length=50)
    subject = models.CharField("考试科目", max_length=20, choices=SUBJECT_CHOICES)
    room = models.CharField("考场", max_length=50)
    start_time = models.DateTimeField("开考时间")
    status = models.CharField(
        "场次状态", max_length=10, choices=STATUS_CHOICES, default=STATUS_ONGOING
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "exam_session"
        verbose_name = "考试场次"
        verbose_name_plural = "考试场次"
        ordering = ["-start_time", "-id"]

    def __str__(self):
        return f"{self.name}（{self.get_subject_display()}）"

    @property
    def total_count(self):
        return self.candidates.count()

    @property
    def verified_count(self):
        return self.candidates.filter(status=ExamCandidate.STATUS_VERIFIED).count()

    @property
    def terminated_count(self):
        return self.candidates.filter(status=ExamCandidate.STATUS_TERMINATED).count()


class ExamCandidate(models.Model):
    """本场考生名单：核验状态 + 累计离座时长。"""

    STATUS_PENDING = "pending"
    STATUS_VERIFIED = "verified"
    STATUS_TERMINATED = "terminated"
    STATUS_CHOICES = [
        (STATUS_PENDING, "待核验"),
        (STATUS_VERIFIED, "已核验"),
        (STATUS_TERMINATED, "已终止"),
    ]

    session = models.ForeignKey(
        ExamSession, on_delete=models.CASCADE,
        related_name="candidates", verbose_name="考试场次",
    )
    person = models.ForeignKey(
        Person, on_delete=models.CASCADE,
        related_name="exam_candidates", verbose_name="考生",
    )
    status = models.CharField(
        "核验状态", max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    verified_at = models.DateTimeField("核验时间", null=True, blank=True)
    absent_seconds = models.IntegerField("累计离座秒数", default=0)
    violation_count = models.IntegerField("违规次数", default=0)
    terminate_reason = models.CharField("终止原因", max_length=100, blank=True, default="")
    created_at = models.DateTimeField("加入时间", auto_now_add=True)

    class Meta:
        db_table = "exam_candidate"
        verbose_name = "本场考生"
        verbose_name_plural = "本场考生"
        ordering = ["person__code"]
        constraints = [
            models.UniqueConstraint(fields=["session", "person"], name="uniq_session_person"),
        ]

    def __str__(self):
        return f"{self.session.name} - {self.person.name}"


class RecognizeLog(models.Model):
    """核验记录：成功、失败都要留痕。"""

    RESULT_SUCCESS = "success"
    RESULT_LOW = "low"
    RESULT_UNMATCHED = "unmatched"
    RESULT_NO_FACE = "no_face"
    RESULT_MULTI_FACE = "multi_face"
    RESULT_TOO_SMALL = "too_small"
    RESULT_NOT_IN_SESSION = "not_in_session"
    RESULT_CHOICES = [
        (RESULT_SUCCESS, "核验通过"),
        (RESULT_LOW, "相似度偏低"),
        (RESULT_UNMATCHED, "底库未查询到"),
        (RESULT_NO_FACE, "未检测到人脸"),
        (RESULT_MULTI_FACE, "检测到多张人脸"),
        (RESULT_TOO_SMALL, "人脸过小"),
        (RESULT_NOT_IN_SESSION, "不在本场名单"),
    ]

    session = models.ForeignKey(
        ExamSession, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="recognize_logs", verbose_name="考试场次",
    )
    person = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="logs", verbose_name="匹配考生",
    )
    image = models.ImageField("抓拍图", upload_to="captures/%Y%m%d/")
    distance = models.FloatField("人脸距离", null=True, blank=True)
    result = models.CharField("结果", max_length=20, choices=RESULT_CHOICES)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, verbose_name="操作账号",
    )
    created_at = models.DateTimeField("核验时间", auto_now_add=True)

    class Meta:
        db_table = "recognize_log"
        verbose_name = "核验记录"
        verbose_name_plural = "核验记录"
        ordering = ["-id"]


class MonitorLog(models.Model):
    """考试过程中的在座监测记录。"""

    STATE_NORMAL = "normal"
    STATE_ABSENT = "absent"
    STATE_MULTI_FACE = "multi_face"
    STATE_TOO_SMALL = "too_small"
    STATE_OFFSET = "offset"
    STATE_IDENTITY_MISMATCH = "identity_mismatch"
    STATE_CHOICES = [
        (STATE_NORMAL, "正常在座"),
        (STATE_ABSENT, "离座/画面无人"),
        (STATE_MULTI_FACE, "多人入镜"),
        (STATE_TOO_SMALL, "距离过远"),
        (STATE_OFFSET, "偏出监控区"),
        (STATE_IDENTITY_MISMATCH, "身份不符"),
    ]

    session = models.ForeignKey(
        ExamSession, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="monitor_logs", verbose_name="考试场次",
    )
    candidate = models.ForeignKey(
        ExamCandidate, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="monitor_logs", verbose_name="本场考生",
    )
    state = models.CharField("监测状态", max_length=20, choices=STATE_CHOICES)
    violation = models.BooleanField("是否违规", default=False)
    distance = models.FloatField("人脸距离", null=True, blank=True)
    absent_seconds = models.IntegerField("当时累计离座秒数", default=0)
    image = models.ImageField("监测抓拍", upload_to="monitor/%Y%m%d/")
    created_at = models.DateTimeField("抓拍时间", auto_now_add=True)

    class Meta:
        db_table = "monitor_log"
        verbose_name = "监测记录"
        verbose_name_plural = "监测记录"
        ordering = ["-id"]
