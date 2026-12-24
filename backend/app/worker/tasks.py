"""Тяжёлые задачи. Требования к каждой задаче:

- аргументы и результат сериализуются в JSON (никаких ORM-объектов, только id);
- задача идемпотентна: из-за acks_late она может выполниться повторно;
- к базе ходить через app.db.sync_session(), не через асинхронные сессии.
"""

from app.worker.celery_app import celery_app


@celery_app.task(name="demo.heavy")
def demo_heavy(n: int) -> dict[str, int]:
    """Пример нагрузки на процессор. Заменить настоящими задачами."""
    total = 0
    for i in range(n):
        total += i * i
    return {"n": n, "sum_of_squares": total}
