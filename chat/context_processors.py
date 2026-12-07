from .models import unread_messages


def chat_unread(request):
    """How many unread messages the user has, for the badge on the navbar's Chat link."""
    if request.user.is_authenticated:
        return {'chat_unread_count': unread_messages(request.user).count()}
    return {'chat_unread_count': 0}
