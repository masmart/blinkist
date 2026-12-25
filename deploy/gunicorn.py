import os

bind = '0.0.0.0:8000'
workers = int(os.environ.get('WEB_WORKERS', '2'))
threads = 8
# Uploads of long recordings can be slow.
timeout = 120
worker_tmp_dir = '/dev/shm'
accesslog = '-'
# The path without its query, and no referrer: reset links stay out of logs.
access_log_format = '%(h)s "%(m)s %(U)s" %(s)s %(b)s %(M)sms'
