from .models import Notification


def notifications(request):
    if request.user.is_authenticated:
        qs = Notification.objects.filter(user=request.user)
        return {
            "unread_notification_count": qs.filter(is_read=False).count(),
            "recent_notifications": list(qs[:5]),
        }
    return {"unread_notification_count": 0, "recent_notifications": []}
