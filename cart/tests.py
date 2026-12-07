from django.test import TestCase
from django.urls import reverse

from listings.models import Listing
from listings.tests import make_listing, make_user

from .models import CartItem


class CartTests(TestCase):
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
        self.assertTrue(CartItem.objects.filter(user=self.buyer, listing=self.listing).exists())

        self.client.post(reverse('cart:remove', args=[self.listing.pk]))
        self.assertFalse(CartItem.objects.exists())

    def test_adding_twice_keeps_one_item(self):
        self.add(self.listing)
        self.add(self.listing)
        self.assertEqual(CartItem.objects.count(), 1)

    def test_cannot_add_own_or_unavailable_listing(self):
        own = make_listing(self.buyer, title='My lamp')
        reserved = make_listing(self.seller, title='Kettle', status=Listing.Status.RESERVED)
        sold = make_listing(self.seller, title='Chair', status=Listing.Status.SOLD)
        for listing in [own, reserved, sold]:
            self.add(listing)
        self.assertFalse(CartItem.objects.exists())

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
        # Visitors who aren't logged in never see the tag.
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('listings:index')), 'In your cart')

    def test_navbar_shows_cart_count(self):
        self.add(self.listing)
        self.add(make_listing(self.seller, title='Desk lamp'))
        response = self.client.get(reverse('listings:index'))
        self.assertEqual(response.context['cart_count'], 2)
        self.assertContains(response, 'nav-cart-badge">2<')

    def test_cart_page_groups_by_seller_and_totals_available_items(self):
        lamp = make_listing(self.seller, title='Desk lamp', price=300)
        other_seller = make_user('kamila', whatsapp='+996555000333')
        mug = make_listing(other_seller, title='Mug', price=100)
        for listing in [self.listing, lamp, mug]:
            self.add(listing)
        # Sold after the buyer saved it: shown, but left out of the total and the WhatsApp message.
        lamp.status = Listing.Status.SOLD
        lamp.save()

        response = self.client.get(reverse('cart:detail'))
        groups = response.context['groups']
        self.assertEqual([g['seller'].username for g in groups], ['kamila', 'seller'])
        self.assertEqual(response.context['totals'], [('KGS', 600)])
        self.assertContains(response, 'No longer available')
        self.assertContains(response, 'Remove unavailable items')

        seller_group = groups[1]
        self.assertIn('wa.me/996555000111', seller_group['whatsapp_url'])
        self.assertIn('Calculus%20textbook', seller_group['whatsapp_url'])
        self.assertNotIn('Desk%20lamp', seller_group['whatsapp_url'])

    def test_remove_unavailable_items(self):
        kettle = make_listing(self.seller, title='Kettle')
        self.add(self.listing)
        self.add(kettle)
        kettle.status = Listing.Status.RESERVED
        kettle.save()
        self.client.post(reverse('cart:remove_unavailable'))
        self.assertEqual(list(CartItem.objects.values_list('listing__title', flat=True)), ['Calculus textbook'])

    def test_deleting_listing_removes_it_from_carts(self):
        self.add(self.listing)
        self.listing.delete()
        self.assertFalse(CartItem.objects.exists())

    def test_empty_cart(self):
        self.assertContains(self.client.get(reverse('cart:detail')), 'Your cart is empty')
