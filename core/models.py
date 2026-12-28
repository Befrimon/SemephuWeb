from datetime import date

from django.conf import settings
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models

from .validators import validate_position


class UserManager(BaseUserManager):
    use_in_migrations = True

    def get_by_natural_key(self, username):
        if "@" in username:
            account = self.filter(email__iexact=username).first()
            if account:
                return account
        return super().get_by_natural_key(username)

    def create_user(self, user_name, password=None, **extra_fields):
        if not user_name:
            raise ValueError("Нужно указать user_name")
        user = self.model(user_name=user_name, **extra_fields)
        user.set_password(password)  # пароль в виде хеша
        user.save(using=self._db)
        return user

    def create_superuser(self, user_name, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(user_name, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField("Электронная почта", blank=True, default="")
    first_name = models.CharField("Имя", max_length=150, blank=True)
    last_name = models.CharField("Фамилия", max_length=150, blank=True)

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip() or self.user_name

    def get_short_name(self):
        return self.first_name or self.user_name

    user_name = models.CharField("Имя пользователя", max_length=150, unique=True)
    push_hash = models.CharField("Push-хеш", max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    objects = UserManager()
    USERNAME_FIELD = "user_name"
    REQUIRED_FIELDS = ["push_hash"]

    class Meta:
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower("email"),
                condition=~models.Q(email=""),
                name="unique_contact_email",
            ),
        ]
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    def __str__(self):
        return self.user_name


class Map(models.Model):
    notes = models.TextField("Описание карты", blank=True)
    updated_at = models.DateTimeField("Обновлена", auto_now=True)
    published = models.BooleanField("Опубликовать карту", default=True)
    name = models.CharField("Название карты", max_length=200)
    description = models.FileField("Файл с описанием", upload_to="maps/descriptions/", blank=True)
    location = models.CharField("Местность", max_length=200)
    # координаты границ карты: список точек, например
    # [{"lat": 55.75, "lon": 37.61}, {"lat": 55.76, "lon": 37.65}, ...]
    coordinates = models.JSONField("Координаты границ", default=list, blank=True)
    file = models.FileField(
        "TIFF-файл карты", upload_to="maps/tiff/", validators=[FileExtensionValidator(["tif", "tiff"])]
    )
    compr_file = models.FileField(
        "JPG для отображения",
        upload_to="maps/jpg/",
        validators=[FileExtensionValidator(["jpg", "jpeg"])],
    )
    author = models.CharField("Автор карты", max_length=150)
    date_added = models.DateField("Дата добавления / год создания", default=date.today)

    class Meta:
        verbose_name = "Карта"
        verbose_name_plural = "Карты"
        ordering = ["-date_added"]

    def __str__(self):
        return self.name


class Course(models.Model):
    name = models.CharField("Название соревнования", max_length=200)
    map = models.ForeignKey(Map, on_delete=models.CASCADE, related_name="courses", verbose_name="Карта")
    route_file = models.FileField(
        "Карта с дистанцией (PNG или TIFF)",
        upload_to="courses/maps/",
        blank=True,
        validators=[FileExtensionValidator(["png", "tif", "tiff"])],
    )
    preview = models.ImageField(
        "Превью дистанции для TIFF",
        upload_to="courses/previews/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png"])],
    )
    ordered = models.BooleanField("КП по порядку номеров", default=True)
    start = models.JSONField("Старт (lat, lon)", blank=True, null=True, validators=[validate_position])
    finish = models.JSONField("Финиш (lat, lon)", blank=True, null=True, validators=[validate_position])
    start_radius = models.PositiveIntegerField(
        "Радиус старта, м", default=15, validators=[MinValueValidator(1)]
    )
    finish_radius = models.PositiveIntegerField(
        "Радиус финиша, м", default=15, validators=[MinValueValidator(1)]
    )
    start_qr = models.CharField("Идентификатор QR старта", max_length=150, blank=True)
    finish_qr = models.CharField("Идентификатор QR финиша", max_length=150, blank=True)

    @property
    def route_image(self):
        if self.route_file and self.route_file.name.lower().endswith(".png"):
            return self.route_file
        return self.preview

    category = models.CharField("Возрастная группа", max_length=50)
    leader_time = models.DurationField("Время лидера", null=True, blank=True)
    date = models.DateField("Дата соревнования", default=date.today)
    public = models.BooleanField("Доступно всем пользователям", default=False)
    # Нужны, чтобы public=False имело смысл («только создателю и приглашённым»).
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_courses",
        verbose_name="Создатель",
    )
    invited_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="invited_courses",
        verbose_name="Приглашённые пользователи",
    )

    class Meta:
        verbose_name = "Дистанция"
        verbose_name_plural = "Дистанции"

    def __str__(self):
        return f"{self.name} ({self.category})"

    def is_available_for(self, user):
        # Может ли пользователь видеть эту дистанцию
        if self.public:
            return True
        if not user.is_authenticated:
            return False
        return self.creator_id == user.id or self.invited_users.filter(pk=user.pk).exists()


class CoursePoint(models.Model):
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="points", verbose_name="Дистанция"
    )
    number = models.PositiveSmallIntegerField("Номер КП")
    # координаты КП, например {"lat": 55.75, "lon": 37.61}
    coordinates = models.JSONField("Координаты КП", validators=[validate_position])
    radius = models.PositiveIntegerField("Радиус, м", default=15, validators=[MinValueValidator(1)])
    qr_id = models.CharField("Идентификатор QR", max_length=150, blank=True)
    QR = models.FileField("QR-код для отметки", upload_to="courses/qr/", blank=True)

    class Meta:
        verbose_name = "Контрольный пункт"
        verbose_name_plural = "Контрольные пункты"
        ordering = ["course", "number"]
        constraints = [
            models.UniqueConstraint(fields=["course", "number"], name="unique_point_number_in_course"),
        ]

    def __str__(self):
        return f"{self.course} — КП {self.number}"


class Result(models.Model):
    submission_id = models.UUIDField("ID попытки в приложении", null=True, editable=False)
    finished_at = models.DateTimeField("Время финиша", null=True, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="results",
        verbose_name="Пользователь",
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="results", verbose_name="Дистанция"
    )
    time = models.DurationField("Время прохождения")
    place = models.PositiveIntegerField("Место", null=True, blank=True)
    splits_url = models.URLField("Ссылка на сплиты (внешний сайт)", blank=True)
    # delta_time — ссылка на таблицу с отметками
    public = models.BooleanField("Доступно всем пользователям", default=False)

    class Meta:
        verbose_name = "Результат"
        verbose_name_plural = "Результаты"
        ordering = ["course", "place"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course"],
                condition=models.Q(submission_id=None),
                name="unique_protocol_result",
            ),
            models.UniqueConstraint(fields=["user", "submission_id"], name="unique_mobile_attempt"),
        ]

    def __str__(self):
        return f"{self.user} — {self.course}: {self.time}"

    @property
    def punches(self):
        """Отметки КП этого пользователя на этой дистанции (таблица Punch)."""
        return Punch.objects.filter(user=self.user, course=self.course)


class Punch(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="punches",
        verbose_name="Пользователь",
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="punches", verbose_name="Дистанция"
    )
    point_number = models.PositiveSmallIntegerField("Номер КП")
    time = models.DateTimeField("Время отметки")

    class Meta:
        verbose_name = "Отметка"
        verbose_name_plural = "Отметки"
        ordering = ["time"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course", "point_number"], name="unique_punch_per_user_course_point"
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.course}, КП {self.point_number}"


class Download(models.Model):
    request_id = models.UUIDField(primary_key=True, editable=False)
    created_at = models.DateTimeField("Дата", auto_now_add=True, db_index=True)
    map_id = models.PositiveBigIntegerField("ID карты")
    course_id = models.PositiveBigIntegerField("ID дистанции", null=True)
    kind = models.CharField(
        "Вариант", max_length=8, choices=[("clean", "Чистая"), ("route", "Дистанция")]
    )
    extension = models.CharField("Формат", max_length=4)

    class Meta:
        verbose_name = "Скачивание"
        verbose_name_plural = "Скачивания карт"
        ordering = ["-created_at"]
