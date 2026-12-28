from django.conf import settings

NAV = [
    ("news", "Новости"),
    ("about", "О проекте"),
    ("maps", "Банк карт"),
    ("rules", "Правила"),
    ("records", "Результаты"),
    ("contacts", "Контакты"),
]


def site(request):
    return {
        "NAV": NAV,
        "SITE": {
            "name": "Юные картографы",
            "phone": "+7 921 791 4463",
            "tel": "+79217914463",
            "email": "svetlanov.konstantin@yandex.ru",
        },
        # на локальной машине счётчик выключен
        "YANDEX_METRIKA_ID": ""
        if settings.DEBUG or not settings.YANDEX_METRIKA_ID.isdecimal()
        else settings.YANDEX_METRIKA_ID,
    }
