from time import sleep

from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections
from django.utils import timezone

from notifications.services import run_checks


class Command(BaseCommand):
    help = "Щодня перевіряти сповіщення в окремому процесі (за замовчуванням о 09:00)."

    def add_arguments(self, parser):
        parser.add_argument("--hour", type=int, choices=range(24), default=9)
        parser.add_argument("--minute", type=int, choices=range(60), default=0)

    def handle(self, *args, **options):
        scheduled_time = (options["hour"], options["minute"])
        last_run = None
        self.stdout.write(
            f"Планувальник запущено: {scheduled_time[0]:02d}:{scheduled_time[1]:02d}, "
            f"{timezone.get_current_timezone_name()}. Для зупинки натисніть Ctrl+C."
        )
        self.stdout.flush()
        try:
            while True:
                now = timezone.localtime()
                if (now.hour, now.minute) >= scheduled_time and last_run != now.date():
                    close_old_connections()
                    try:
                        count = run_checks(today=now.date())
                    except DatabaseError as error:
                        self.stderr.write(f"Помилка БД, повтор через хвилину: {error}")
                        self.stderr.flush()
                    else:
                        last_run = now.date()
                        self.stdout.write(f"{last_run}: створено сповіщень: {count}")
                        self.stdout.flush()
                sleep(60)
        except KeyboardInterrupt:
            self.stdout.write("Планувальник зупинено.")
