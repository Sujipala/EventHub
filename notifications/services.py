from .models import Notification


def notify(user, message: str, kind: str = "info", link: str = "") -> Notification:
    return Notification.objects.create(user=user, message=message[:255], kind=kind, link=link)


def notify_many(users, message: str, kind: str = "info", link: str = ""):
    Notification.objects.bulk_create(
        [Notification(user=u, message=message[:255], kind=kind, link=link) for u in users]
    )
