from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext as _

from listings.models import Listing

from .forms import MessageForm
from .models import Conversation, Message, send_message


def conversations_for(user, keep_pk=None):
    """The user's chats, newest first, each with its last message and its number of unread messages.

    Chats with no messages yet are hidden, except keep_pk: the one the user has just opened.
    """
    last = Message.objects.filter(conversation=OuterRef('pk')).order_by('-created_at', '-pk')
    unread = ~Q(messages__sender=user) & (
        Q(user1=user) & (Q(user1_read_at__isnull=True) | Q(messages__created_at__gt=F('user1_read_at')))
        | Q(user2=user) & (Q(user2_read_at__isnull=True) | Q(messages__created_at__gt=F('user2_read_at')))
    )
    conversations = (
        Conversation.objects.for_user(user)
        .select_related('user1__profile', 'user2__profile')
        .annotate(
            last_body=Subquery(last.values('body')[:1]),
            last_kind=Subquery(last.values('kind')[:1]),
            last_sender_id=Subquery(last.values('sender_id')[:1]),
            unread_count=Count('messages', filter=unread),
        )
        .filter(Q(last_body__isnull=False) | Q(pk=keep_pk))
    )
    for conversation in conversations:
        conversation.other = conversation.other_user(user)
    return conversations


def member_conversation_or_404(user, pk):
    conversation = get_object_or_404(
        Conversation.objects.select_related('user1__profile', 'user2__profile'), pk=pk
    )
    if not conversation.has_member(user):
        raise Http404  # Someone else's chat: act as if it doesn't exist.
    return conversation


def render_messages(request, chat_messages):
    return render_to_string(
        'chat/_messages.html', {'chat_messages': chat_messages, 'user': request.user}, request=request
    )


def wants_json(request):
    return request.headers.get('X-Requested-With') == 'fetch'


@login_required
def inbox(request):
    return render(request, 'chat/chat.html', {'conversations': conversations_for(request.user)})


@login_required
def conversation_detail(request, pk):
    conversation = member_conversation_or_404(request.user, pk)

    if request.method == 'POST':
        form = MessageForm(request.POST)
        if form.is_valid():
            message = send_message(conversation, request.user, form.cleaned_data['body'])
            if wants_json(request):
                return JsonResponse({'html': render_messages(request, [message]), 'last_id': message.pk})
            return redirect(conversation)
        if wants_json(request):
            return JsonResponse({'errors': form.errors}, status=400)
    else:
        form = MessageForm(initial={'body': prefill_text(request, conversation)})

    conversation.mark_read(request.user)
    chat_messages = list(conversation.messages.select_related('sender').prefetch_related('listings'))
    return render(request, 'chat/chat.html', {
        'conversations': conversations_for(request.user, keep_pk=conversation.pk),
        'active': conversation,
        'other': conversation.other_user(request.user),
        'chat_messages': chat_messages,
        'last_id': chat_messages[-1].pk if chat_messages else 0,
        'form': form,
    })


def prefill_text(request, conversation):
    """Opened from a listing's chat button: a short ready-made message the user can edit or delete.

    Nothing is sent until the user presses Send.
    """
    listing_id = request.GET.get('listing', '')
    if not listing_id.isdigit():
        return ''
    listing = Listing.objects.visible_to(request.user).filter(pk=listing_id).first()
    if listing and conversation.has_member(listing.seller) and listing.seller != request.user:
        price = _('free') if listing.is_free else f'{listing.price} {listing.currency}'
        return _('Hi! I’m interested in “%(title)s” (%(price)s).') % {'title': listing.title, 'price': price}
    return ''


@login_required
@require_GET
def new_messages(request, pk):
    """Messages newer than ?after=<id>, polled every few seconds by the open chat."""
    conversation = member_conversation_or_404(request.user, pk)
    after = request.GET.get('after', '0')
    after = int(after) if after.isdigit() else 0
    chat_messages = list(conversation.messages.filter(pk__gt=after).select_related('sender').prefetch_related('listings'))
    if not chat_messages:
        return JsonResponse({'html': '', 'last_id': after})
    conversation.mark_read(request.user)
    return JsonResponse({'html': render_messages(request, chat_messages), 'last_id': chat_messages[-1].pk})


@login_required
@require_POST
def start_conversation(request, listing_pk):
    """The "Message seller" button on a listing: open (or create) the chat with its seller."""
    listing = get_object_or_404(Listing.objects.visible_to(request.user).select_related('seller'), pk=listing_pk)
    if listing.seller == request.user:
        messages.error(request, _('That’s your own listing.'))
        return redirect(listing)
    conversation = Conversation.get_or_create_between(request.user, listing.seller)
    return redirect(f'{conversation.get_absolute_url()}?listing={listing.pk}')
