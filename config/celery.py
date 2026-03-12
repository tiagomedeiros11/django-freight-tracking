import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('freight_tracking')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

app.conf.beat_schedule = {
    'poll-all-carriers': {
        'task': 'tracking.tasks.polling.poll_all_carriers',
        'schedule': 300.0,  # every 5 minutes
    },
}
