from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from chat.models import Message
from listings.models import Listing
from listings.tests import make_listing, make_user

from .models import CartItem


class CartTests(TestCase):
    """Saving to and removing from the cart (a wishlist)."""

    def setUp(self):
        self.seller = make_user('seller', whatsapp='+996555000111')
        self.buyer = make_user('buyer', whatsapp='+996555000222')
        self.listing = make_listing(self.seller)
        self.client.force_login(self.buyer)

    def add(self, listing, **data):
        return self.client.post(reverse('cart:add', args=[listing.pk]), data)

    def test_cart_requires_login(self):
        self.client.logout()
        url = reverse('cart:detail')
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")
        self.add(self.listing)
        self.assertFalse(CartItem.objects.exists())

    def test_add_and_remove_only_by_post(self):
        self.client.get(reverse('cart:add', args=[self.listing.pk]))
        self.assertFalse(CartItem.objects.exists())

        response = self.add(self.listing)
        self.assertRedirects(response, self.listing.get_absolute_url())
        item = CartItem.objects.get(user=self.buyer, listing=self.listing)
        self.assertEqual(item.price_when_added, 500)

        self.client.post(reverse('cart:remove', args=[self.listing.pk]))
        self.assertFalse(CartItem.objects.exists())

    def test_saving_does_not_message_the_seller(self):
        self.add(self.listing)
        self.assertFalse(Message.objects.exists())

    def test_adding_twice_keeps_one_item(self):
        self.add(self.listing)
        self.add(self.listing)
        self.assertEqual(CartItem.objects.count(), 1)

    def test_reserved_can_be_saved_but_not_own_or_sold(self):
        own = make_listing(self.buyer, title='My lamp')
        sold = make_listing(self.seller, title='Chair', status=Listing.Status.SOLD)
        reserved = make_listing(self.seller, title='Kettle', status=Listing.Status.RESERVED)
        for listing in [own, sold, reserved]:
            self.add(listing)
        self.assertEqual(list(CartItem.objects.values_list('listing__title', flat=True)), ['Kettle'])

    def test_cannot_remove_someone_elses_item(self):
        other = make_user('other')
        CartItem.objects.create(user=other, listing=self.listing)
        self.client.post(reverse('cart:remove', args=[self.listing.pk]))
        self.assertTrue(CartItem.objects.filter(user=other).exists())

    def test_next_must_be_on_this_site(self):
        response = self.add(self.listing, next='https://evil.example.com/')
        self.assertRedirects(response, self.listing.get_absolute_url(), fetch_redirect_response=False)
        CartItem.objects.all().delete()
        response = self.add(self.listing, next=reverse('cart:detail'))
        self.assertRedirects(response, reverse('cart:detail'))

    def test_listing_page_shows_cart_button(self):
        url = self.listing.get_absolute_url()
        self.assertContains(self.client.get(url), 'Add to cart')
        self.add(self.listing)
        response = self.client.get(url)
        self.assertContains(response, 'In your cart')
        self.assertNotContains(response, 'Add to cart')

        # Not on your own listing, and not for visitors who aren't logged in.
        self.client.force_login(self.seller)
        self.assertNotContains(self.client.get(url), 'Add to cart')
        self.client.logout()
        self.assertNotContains(self.client.get(url), 'Add to cart')

    def test_browse_page_marks_items_in_cart(self):
        make_listing(self.seller, title='Desk lamp')
        self.add(self.listing)
        response = self.client.get(reverse('listings:index'))
        self.assertContains(response, 'In your cart', count=1)
        self.assertContains(response, 'is-in-cart', count=1)
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('listings:index')), 'In your cart')

    def test_navbar_shows_cart_count(self):
        self.add(self.listing)
        self.add(make_listing(self.seller, title='Desk lamp'))
        response = self.client.get(reverse('listings:index'))
        self.assertEqual(response.context['cart_count'], 2)
        self.assertContains(response, 'nav-cart-badge">2<')

    def test_deleting_listing_removes_it_from_carts(self):
        self.add(self.listing)
        self.listing.delete()
        self.assertFalse(CartItem.objects.exists())

    def test_empty_cart(self):
        self.assertContains(self.client.get(reverse('cart:detail')), 'Your cart is empty')


class WantToBuyTests(TestCase):
    """The "I want to buy" button, for one item or all items from one seller."""

    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.book = make_listing(self.seller)
        self.lamp = make_listing(self.seller, title='Desk lamp', price=0)
        self.client.force_login(self.buyer)
        for listing in [self.book, self.lamp]:
            self.client.post(reverse('cart:add', args=[listing.pk]))

    def item(self, listing):
        return CartItem.objects.get(user=self.buyer, listing=listing)

    def test_sends_purchase_request_once(self):
        self.client.post(reverse('cart:request', args=[self.book.pk]))
        message = Message.objects.get()
        self.assertEqual(message.sender, self.buyer)
        self.assertEqual(list(message.listings.all()), [self.book])
        self.assertIsNotNone(self.item(self.book).requested_at)
        self.assertIsNone(self.item(self.lamp).requested_at)

        self.client.post(reverse('cart:request', args=[self.book.pk]))
        self.assertEqual(Message.objects.count(), 1)

        response = self.client.get(reverse('cart:detail'))
        self.assertContains(response, 'Request sent')
        self.assertContains(response, 'Open chat')

    def test_only_for_items_in_your_cart_and_not_sold(self):
        other = make_listing(self.seller, title='Mug')
        self.assertEqual(self.client.post(reverse('cart:request', args=[other.pk])).status_code, 404)
        self.book.status = Listing.Status.SOLD
        self.book.save()
        self.client.post(reverse('cart:request', args=[self.book.pk]))
        self.assertFalse(Message.objects.exists())

    def test_bundle_hint_and_one_message_for_all(self):
        response = self.client.get(reverse('cart:detail'))
        self.assertContains(response, 'You have <strong>2 items from seller</strong>')

        self.client.post(reverse('cart:request_bundle', args=[self.seller.pk]))
        message = Message.objects.get()
        self.assertEqual(set(message.listings.all()), {self.book, self.lamp})
        self.assertIsNotNone(self.item(self.lamp).requested_at)

        # Everything has been asked about now: no hint, and asking again sends nothing.
        self.assertNotContains(self.client.get(reverse('cart:detail')), 'You have <strong>')
        self.client.post(reverse('cart:request_bundle', args=[self.seller.pk]))
        self.assertEqual(Message.objects.count(), 1)

    def test_bundle_skips_items_already_asked_about(self):
        third = make_listing(self.seller, title='Mug')
        self.client.post(reverse('cart:add', args=[third.pk]))
        self.client.post(reverse('cart:request', args=[self.book.pk]))
        self.client.post(reverse('cart:request_bundle', args=[self.seller.pk]))
        bundle = Message.objects.order_by('pk').last()
        self.assertEqual(set(bundle.listings.all()), {self.lamp, third})


class CartPageTests(TestCase):
    """What the cart page tells the student about each saved item."""

    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.listing = make_listing(self.seller, price=500)
        self.client.force_login(self.buyer)
        self.client.post(reverse('cart:add', args=[self.listing.pk]))

    def page(self):
        return self.client.get(reverse('cart:detail'))

    def test_price_drop(self):
        self.listing.price = 350
        self.listing.save()
        response = self.page()
        self.assertContains(response, 'Price dropped by 150 KGS since you saved it')
        self.assertContains(response, 'wish-price-was')
        self.assertEqual(response.context['price_drop_count'], 1)

    def test_no_price_drop_when_price_goes_up(self):
        self.listing.price = 600
        self.listing.save()
        self.assertNotContains(self.page(), 'Price dropped')

    def test_available_again(self):
        self.assertNotContains(self.page(), 'Available again')
        self.client.force_login(self.seller)
        url = reverse('listings:update_status', args=[self.listing.pk])
        self.client.post(url, {'status': 'reserved'})
        self.client.force_login(self.buyer)
        self.assertContains(self.page(), 'Reserved by another buyer')

        self.client.force_login(self.seller)
        self.client.post(url, {'status': 'available'})
        self.client.force_login(self.buyer)
        self.assertContains(self.page(), 'Available again')

    def test_not_available_again_if_saved_after_it_came_back(self):
        self.listing.available_again_at = timezone.now() - timedelta(days=1)
        self.listing.save()
        self.assertNotContains(self.page(), 'Available again')

    def test_popularity(self):
        for name in ['a', 'b']:
            CartItem.objects.create(user=make_user(name), listing=self.listing)
        self.assertContains(self.page(), '2 other students have this in their cart')

    def test_sold_items_move_down_and_can_be_cleared(self):
        self.listing.status = Listing.Status.SOLD
        self.listing.save()
        response = self.page()
        self.assertEqual(response.context['items'], [])
        self.assertContains(response, 'No longer available (1)')
        self.client.post(reverse('cart:clear_sold'))
        self.assertFalse(CartItem.objects.exists())

    def test_totals_per_currency(self):
        tekeli = make_listing(self.seller, title='Mug', price=900, campus='tekeli')
        self.client.post(reverse('cart:add', args=[tekeli.pk]))
        self.assertEqual(self.page().context['totals'], [('KGS', 500), ('KZT', 900)])

    def test_similar_items_and_share_links(self):
        response = self.page()
        self.assertContains(response, '?category=textbooks&amp;campus=naryn')
        self.assertContains(response, f'data-url="http://testserver{self.listing.get_absolute_url()}"')

    def test_suggestions_are_similar_and_not_already_saved(self):
        similar = make_listing(make_user('kamila'), title='Physics textbook')
        other = make_listing(make_user('timur'), title='Kettle', category=Listing.Category.ELECTRONICS)
        make_listing(self.buyer, title='My own book')
        suggestions = self.page().context['suggestions']
        self.assertEqual(suggestions[0], similar)
        self.assertIn(other, suggestions)  # topped up with the newest
        self.assertNotIn(self.listing, suggestions)
        self.assertNotIn('My own book', [listing.title for listing in suggestions])
