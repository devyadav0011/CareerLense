import time
from app import create_app
from app.workers import process_pending_jobs


def run_worker_loop(poll_interval: int = 10):
    app = create_app()
    print('CareerLense Background Worker started.')
    while True:
        with app.app_context():
            stats = process_pending_jobs(limit=25)
            if any(stats.values()):
                print(f'[Worker] {stats}')
        time.sleep(poll_interval)


if __name__ == '__main__':
    run_worker_loop()
