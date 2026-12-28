"""
Импорт протокола соревнований (xlsx) в БД.

Куда положить:  <ваше_приложение>/management/commands/import_protocol.py
(если папок management/ и management/commands/ ещё нет — создайте их и
положите в каждую пустой __init__.py).

Запуск (сначала пробный, без записи в БД):
    python manage.py import_protocol протокол_результатов.xlsx \
        --name "Название соревнования" --date ГГГГ-ММ-ДД --dry-run
Если сводка выглядит верно — тот же запуск без --dry-run.
"""
from contextlib import closing
from datetime import date, timedelta

import openpyxl
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ...models import Course, Map, Result

# --- parse ---------------------------------------------------------------


def norm_group(g):
    """В протоколе латинская M смешана с кириллической М: приводим к кириллице."""
    g = str(g).strip()
    if g.startswith('M'):
        g = 'М' + g[1:]
    return g


def read_protocol(path):
    with closing(openpyxl.load_workbook(path, read_only=True, data_only=True)) as wb:
        return parse_protocol(wb)


def parse_protocol(wb):

    participants = []  # лист «Участники»: фамилия, имя, группа (без заголовка)
    for row in wb['Участники'].iter_rows(values_only=True):
        if not row or row[0] is None:
            continue
        surname, name, group = (str(c).strip() if c is not None else '' for c in row[:3])
        participants.append({'surname': surname, 'name': name, 'group': norm_group(group)})

    results = []  # лист «Результаты»
    rows = wb['Результаты'].iter_rows(values_only=True)
    idx = {h: i for i, h in enumerate(next(rows))}
    for row in rows:
        if row[idx['Группа']] is None:  # служебная строка без группы
            continue
        place = row[idx['Место']]
        lag = row[idx['Отставание (мс)']]
        status = row[idx['Статус']]
        results.append({
            'surname': str(row[idx['Фамилия']]).strip(),
            'name': str(row[idx['Имя']]).strip(),
            'group': norm_group(row[idx['Группа']]),
            'status': status,
            'place': place if place and place > 0 else None,
            'time_ms': int(row[idx['Результат (мс)']]) if status == 1 else None,
            'lag_ms': None if lag is None else int(lag),
        })
    return participants, results

# --- end parse -----------------------------------------------------------


class Command(BaseCommand):
    help = 'Импорт протокола соревнований из xlsx: пользователи, дистанции (по группам), результаты'

    def add_arguments(self, parser):
        parser.add_argument('path', help='путь к xlsx-протоколу')
        parser.add_argument('--name', required=True, help='название соревнования')
        parser.add_argument('--date', required=True, type=date.fromisoformat,
                            help='дата соревнования, ГГГГ-ММ-ДД')
        parser.add_argument('--map', default='Сад 9 января', help='название карты в БД')
        parser.add_argument('--public', action='store_true',
                            help='сделать дистанции и результаты доступными всем (public=True)')
        parser.add_argument('--dry-run', action='store_true',
                            help='всё посчитать и показать сводку, но ничего не записывать')

    @transaction.atomic
    def handle(self, *args, **opts):
        User = get_user_model()
        participants, results = read_protocol(opts['path'])

        maps = Map.objects.filter(name__iexact=opts['map'])
        if maps.count() != 1:
            raise CommandError(f'Карта «{opts["map"]}»: найдено {maps.count()}, нужна ровно одна')
        map_obj = maps.get()

        # 1. Пользователи: «Фамилия Имя»; создаём только тех, кого ещё нет
        users, new_users = {}, 0
        for p in participants:
            user_name = f"{p['surname']} {p['name']}"
            user = User.objects.filter(user_name=user_name).first()
            if user is None:
                user = User.objects.create_user(user_name=user_name, push_hash='')
                new_users += 1
            users[(p['surname'], p['name'])] = user

        # 2. Дистанции: отдельное соревнование на каждую группу
        groups = sorted({p['group'] for p in participants} | {r['group'] for r in results})
        courses, new_courses = {}, 0
        for g in groups:
            course, created = Course.objects.get_or_create(
                name=opts['name'], map=map_obj, category=g, date=opts['date'],
                defaults={'public': opts['public']},
            )
            courses[g] = course
            new_courses += created

        # 3. Результаты: только финишировавшие (статус 1); остальные пропускаем
        new_results = skipped = 0
        for r in results:
            if r['status'] != 1:
                skipped += 1
                continue
            time = timedelta(milliseconds=r['time_ms'])
            course = courses[r['group']]
            if course.leader_time is None and (r['lag_ms'] is not None or r['place'] == 1):
                course.leader_time = time - timedelta(milliseconds=r['lag_ms'] or 0)
                course.save(update_fields=['leader_time'])
            _, created = Result.objects.get_or_create(
                user=users[(r['surname'], r['name'])],
                course=course, submission_id=None,
                defaults={'time': time, 'place': r['place'],
                          'splits_url': '', 'public': opts['public']},
            )
            new_results += created

        self.stdout.write(
            f'Пользователей создано: {new_users} (в протоколе {len(participants)})\n'
            f'Дистанций создано: {new_courses} (групп {len(groups)})\n'
            f'Результатов создано: {new_results}, пропущено не финишировавших: {skipped}'
        )
        if opts['dry_run']:
            transaction.set_rollback(True)
            self.stdout.write(self.style.WARNING('--dry-run: ничего не записано'))
