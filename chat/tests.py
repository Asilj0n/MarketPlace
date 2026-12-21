from django.test import TestCase
from django.urls import reverse

from cart.models import CartItem
from listings.tests import make_listing, make_user

from .models import Conversation, Message, send_message, send_purchase_request, unread_messages


class PurchaseRequestTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer', whatsapp='+996555000222')
        self.listing = make_listing(self.seller)
        self.client.force_login(self.buyer)

    def test_card_shows_the_item(self):
        message = send_purchase_request(self.buyer, [self.listing])
        self.assertEqual(message.kind, Message.Kind.PURCHASE_REQUEST)
        self.assertEqual(list(message.listings.all()), [self.listing])
        self.assertIn('"Calculus textbook" (500 som)', message.body)
        # The seller has one unread message; the buyer has none.
        self.assertEqual(unread_messages(self.seller).count(), 1)
        self.assertEqual(unread_messages(self.buyer).count(), 0)
        response = self.client.get(message.conversation.get_absolute_url())
        self.assertContains(response, 'You sent a purchase request')
        self.assertContains(response, 'msg-request-item', count=1)

    def test_one_message_for_several_items(self):
        lamp = make_listing(self.seller, title='Desk lamp', price=0)
        message = send_purchase_request(self.buyer, [self.listing, lamp])
        self.assertEqual(message.listings.count(), 2)
        self.assertIn('"Desk lamp" (free)', message.body)
        response = self.client.get(message.conversation.get_absolute_url())
        self.assertContains(response, 'msg-request-item', count=2)

    def test_request_survives_listing_deletion(self):
        message = send_purchase_request(self.buyer, [self.listing])
        self.listing.delete()
        self.client.force_login(self.seller)
        response = self.client.get(message.conversation.get_absolute_url())
        self.assertContains(response, 'This listing has been deleted.')


class ChatPageTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.listing = make_listing(self.seller)
        self.conversation = Conversation.get_or_create_between(self.buyer, self.seller)

    def test_chat_requires_login(self):
        url = reverse('chat:inbox')
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_strangers_cannot_read_or_post(self):
        send_message(self.conversation, self.buyer, 'secret meeting spot')
        self.client.force_login(make_user('stranger'))
        url = self.conversation.get_absolute_url()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {'body': 'hi'}).status_code, 404)
        self.assertEqual(self.client.get(reverse('chat:new_messages', args=[self.conversation.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('chat:inbox')), 'secret meeting spot')
        self.assertEqual(Message.objects.count(), 1)

    def test_send_and_read(self):
        self.client.force_login(self.buyer)
        url = self.conversation.get_absolute_url()
        self.assertRedirects(self.client.post(url, {'body': 'Is 400 OK?'}), url)
        self.assertEqual(unread_messages(self.seller).count(), 1)

        self.client.force_login(self.seller)
        self.assertContains(self.client.get(reverse('chat:inbox')), 'Is 400 OK?')
        self.assertContains(self.client.get(url), 'Is 400 OK?')
        self.assertEqual(unread_messages(self.seller).count(), 0)  # opening the chat reads it

    def test_empty_message_is_not_sent(self):
        self.client.force_login(self.buyer)
        self.client.post(self.conversation.get_absolute_url(), {'body': '   '})
        self.assertFalse(Message.objects.exists())

    def test_send_with_fetch_returns_json(self):
        self.client.force_login(self.buyer)
        response = self.client.post(
            self.conversation.get_absolute_url(), {'body': 'Hello <b>there</b>'},
            headers={'X-Requested-With': 'fetch'},
        )
        data = response.json()
        self.assertIn('Hello &lt;b&gt;there&lt;/b&gt;', data['html'])  # escaped, never raw HTML
        self.assertEqual(data['last_id'], Message.objects.get().pk)

    def test_new_messages_only_returns_newer_ones(self):
        first = send_message(self.conversation, self.buyer, 'first')
        send_message(self.conversation, self.seller, 'second')
        self.client.force_login(self.buyer)
        url = reverse('chat:new_messages', args=[self.conversation.pk])
        data = self.client.get(url, {'after': first.pk}).json()
        self.assertIn('second', data['html'])
        self.assertNotIn('first', data['html'])
        self.assertEqual(unread_messages(self.buyer).count(), 0)

    def test_message_seller_sends_a_purchase_offer_once(self):
        CartItem.objects.create(user=self.buyer, listing=self.listing)
        self.client.force_login(self.buyer)
        response = self.client.post(reverse('chat:start', args=[self.listing.pk]))
        self.assertRedirects(response, self.conversation.get_absolute_url())
        offer = self.conversation.messages.get()
        self.assertTrue(offer.is_purchase_request)
        self.assertEqual(list(offer.listings.all()), [self.listing])
        self.assertIn('"Calculus textbook" (500 som)', offer.body)
        self.assertIsNotNone(CartItem.objects.get().requested_at)  # the wishlist knows it was asked
        # Pressing it again only opens the chat.
        self.client.post(reverse('chat:start', args=[self.listing.pk]))
        self.assertEqual(self.conversation.messages.count(), 1)
        self.assertContains(self.client.get(self.listing.get_absolute_url()),
                            'You already sent the seller a purchase offer')

    def test_no_offer_for_a_sold_item(self):
        self.listing.set_status('sold')
        self.client.force_login(self.buyer)
        self.client.post(reverse('chat:start', args=[self.listing.pk]))
        self.assertEqual(self.conversation.messages.count(), 0)

    def test_offer_links_the_seller_to_selling_it(self):
        offer = send_purchase_request(self.buyer, [self.listing])
        self.client.force_login(self.seller)
        page = self.client.get(self.conversation.get_absolute_url())
        self.assertContains(page, f'{self.listing.get_absolute_url()}?offer={offer.pk}')
        self.client.force_login(self.buyer)  # the buyer's own copy is a plain link
        self.assertNotContains(self.client.get(self.conversation.get_absolute_url()), '?offer=')

    def test_most_recent_chat_first(self):
        other_seller = make_user('timur')
        older = Conversation.get_or_create_between(self.buyer, other_seller)
        send_message(older, other_seller, 'old news')
        send_message(self.conversation, self.seller, 'hello')
        self.client.force_login(self.buyer)
        chats = list(self.client.get(reverse('chat:inbox')).context['conversations'])
        self.assertEqual(chats, [self.conversation, older])
        send_message(older, other_seller, 'new message')
        chats = list(self.client.get(reverse('chat:inbox')).context['conversations'])
        self.assertEqual(chats, [older, self.conversation])

    def test_empty_chats_hidden_from_the_other_person(self):
        self.client.force_login(self.seller)
        self.assertEqual(list(self.client.get(reverse('chat:inbox')).context['conversations']), [])

    def test_cannot_message_own_listing(self):
        self.client.force_login(self.seller)
        self.client.post(reverse('chat:start', args=[self.listing.pk]))
        self.assertEqual(Conversation.objects.count(), 1)  # only the one from setUp

    def test_navbar_shows_unread_count(self):
        send_message(self.conversation, self.buyer, 'one')
        send_message(self.conversation, self.buyer, 'two')
        self.client.force_login(self.seller)
        response = self.client.get(reverse('listings:index'))
        self.assertEqual(response.context['chat_unread_count'], 2)


class ReviewingCountTests(TestCase):
    def test_counts_students_with_the_item_in_their_cart(self):
        seller = make_user('seller')
        listing = make_listing(seller)
        for name in ['a', 'b', 'c']:
            CartItem.objects.create(user=make_user(name), listing=listing)
        response = self.client.get(listing.get_absolute_url())
        self.assertContains(response, '3 reviewing')
        response = self.client.get(reverse('listings:index'))
        self.assertContains(response, '3 reviewing')

        CartItem.objects.filter(user__username='a').delete()
        self.assertContains(self.client.get(listing.get_absolute_url()), '2 reviewing')

    def test_hidden_when_nobody_is_reviewing(self):
        listing = make_listing(make_user('seller'))
        self.assertNotContains(self.client.get(listing.get_absolute_url()), 'reviewing')
