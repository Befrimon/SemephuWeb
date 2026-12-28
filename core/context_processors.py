from django.conf import settings

NAV = [
    ("home", "Главная"),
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
            "name": "Юный картограф",
            "phone": "телефон",
            "email": "e-mail",
        },
        # на локальной машине счётчик выключен
        "YANDEX_METRIKA_ID": "" if settings.DEBUG else settings.YANDEX_METRIKA_ID,
    }