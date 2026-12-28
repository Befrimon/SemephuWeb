"""Isolated local demonstration. Never point this settings module at production."""
from .settings import *

DEBUG = True
DATABASES['default']['NAME'] = 'semephu_demo_385'
MEDIA_ROOT = BASE_DIR / 'media-demo'
YANDEX_METRIKA_ID = ''
SESSION_COOKIE_NAME = 'demo385_session'
CSRF_COOKIE_NAME = 'demo385_csrf'
