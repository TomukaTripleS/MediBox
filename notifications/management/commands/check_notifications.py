from django.core.management.base import BaseCommand

from notifications.services import run_checks


class Command(BaseCommand):
    help = "Створити сповіщення про терміни придатності та малий залишок без дублів."

    def handle(self, *args, **options):
        count = run_checks()
        self.stdout.write(f"Створено сповіщень: {count}")
