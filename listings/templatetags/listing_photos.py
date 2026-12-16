from django import template

register = template.Library()

FRAME_RATIO = 4 / 3   # the shape of the photo frame on listing cards (see .listing-frame)
MAX_CROP = 0.15       # how much of a photo the frame may cut off


@register.filter
def needs_whole_view(photo):
    """True for tall, square or very wide photos: cropping them to the card's frame would hide
    too much of the item, so they are shown whole instead (.listing-photo-whole)."""
    try:
        ratio = photo.width / photo.height
    except (OSError, TypeError, ValueError, ZeroDivisionError):
        return False  # missing or unreadable file: the size is unknown
    return 1 - min(ratio / FRAME_RATIO, FRAME_RATIO / ratio) > MAX_CROP
