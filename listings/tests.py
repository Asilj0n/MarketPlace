import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Listing

# A valid 1x1 GIF, so ImageField validation passes.
TINY_GIF = (
    b'GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00'
    b',\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;'
)


def make_user(username, whatsapp='+996555000111', campus='naryn'):
    user = User.objects.create_user(username, f'{username}@gmail.com', 'pw')
    user.profile.whatsapp_number = whatsapp
    user.profile.campus = campus
    user.profile.save()
    return user


def make_listing(seller, **overrides):
    fields = {
        'title': 'Calculus textbook',
        'description': 'Stewart, 8th edition',
        'category': Listing.Category.TEXTBOOKS,
        'price': 500,
        'campus': 'naryn',
    }
    fields.update(overrides)
    return Listing.objects.create(seller=seller, **fields)


class AccessTests(TestCase):
    def test_visitors_can_browse_and_view_listings(self):
        listing = make_listing(make_user('seller'))
        self.assertContains(self.client.get(reverse('listings:index')), 'Calculus textbook')
        response = self.client.get(listing.get_absolute_url())
        self.assertContains(response, 'Calculus textbook')
        self.assertContains(response, 'Log in to contact the seller')
        self.assertContains(response, f"{reverse('login')}?next={listing.get_absolute_url()}")
        # The seller's number stays hidden from visitors (the footer's site contact link is fine).
        self.assertNotContains(response, 'wa.me/996555000111')
        self.assertNotContains(response, '996555000111')

    def test_posting_and_managing_require_login(self):
        listing = make_listing(make_user('seller'))
        for url in [reverse('listings:create'), reverse('listings:update', args=[listing.pk]),
                    reverse('listings:delete', args=[listing.pk]), reverse('profile')]:
            response = self.client.get(url)
            self.assertRedirects(response, f"{reverse('login')}?next={url}")
        response = self.client.post(reverse('listings:update_status', args=[listing.pk]), {'status': 'sold'})
        self.assertEqual(response.status_code, 302)
        listing.refresh_from_db()
        self.assertEqual(listing.status, 'available')

    def test_login_returns_to_the_listing(self):
        listing = make_listing(make_user('seller'))
        make_user('buyer')
        response = self.client.post(
            f"{reverse('login')}?next={listing.get_absolute_url()}", {'username': 'buyer', 'password': 'pw'}
        )
        self.assertRedirects(response, listing.get_absolute_url())
        self.assertContains(self.client.get(listing.get_absolute_url()), 'wa.me/996555000111')


class BrowseTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.client.force_login(make_user('buyer'))

    def test_sold_listings_hidden_unless_requested(self):
        make_listing(self.seller, title='Lamp')
        make_listing(self.seller, title='Old chair', status=Listing.Status.SOLD)

        response = self.client.get(reverse('listings:index'))
        self.assertContains(response, 'Lamp')
        self.assertNotContains(response, 'Old chair')

        response = self.client.get(reverse('listings:index'), {'show_sold': '1'})
        self.assertContains(response, 'Old chair')

    def test_filters(self):
        make_listing(self.seller, title='Free jacket', category='clothing', price=0, campus='khorog')
        make_listing(self.seller, title='Laptop', category='electronics', price=30000)

        def titles(**params):
            response = self.client.get(reverse('listings:index'), params)
            return {listing.title for listing in response.context['listings']}

        self.assertEqual(titles(free='1'), {'Free jacket'})
        self.assertEqual(titles(category='electronics'), {'Laptop'})
        self.assertEqual(titles(campus='khorog'), {'Free jacket'})
        self.assertEqual(titles(q='lap'), {'Laptop'})
        self.assertEqual(titles(category='not-a-category'), {'Free jacket', 'Laptop'})

    def test_detail_shows_whatsapp_link_to_buyer(self):
        listing = make_listing(self.seller)
        response = self.client.get(listing.get_absolute_url())
        self.assertContains(response, 'https://wa.me/996555000111?text=')
        self.assertNotContains(response, 'Manage your listing')

    def test_free_listing_shows_free(self):
        listing = make_listing(self.seller, price=0)
        self.assertContains(self.client.get(listing.get_absolute_url()), 'Free')

    def test_own_listings_are_not_in_the_browse_list(self):
        me = User.objects.get(username='buyer')
        make_listing(me, title='My lamp')
        make_listing(me, title='My free mug', category='other', price=0)
        make_listing(self.seller, title='Their desk', category='furniture')

        response = self.client.get(reverse('listings:index'))
        self.assertEqual([listing.title for listing in response.context['listings']], ['Their desk'])
        tiles = {tile['label']: tile['count'] for tile in response.context['category_tiles']}
        self.assertEqual(tiles['Textbooks & study materials'], 0)
        self.assertEqual(tiles['Free stuff'], 0)
        self.assertEqual(tiles['Dorm & furniture'], 1)

        # Visitors who aren't logged in see everything; the seller still opens their own listing.
        self.client.logout()
        self.assertEqual(len(self.client.get(reverse('listings:index')).context['listings']), 3)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class SellTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        from django.conf import settings
        shutil.rmtree(settings.MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def test_create_listing_with_photo(self):
        user = make_user('seller')
        self.client.force_login(user)
        response = self.client.post(reverse('listings:create'), {
            'title': 'Desk lamp',
            'description': 'Works fine',
            'category': 'furniture',
            'condition': 'good',
            'price': 0,
            'campus': 'naryn',
            'image': SimpleUploadedFile('lamp.gif', TINY_GIF, content_type='image/gif'),
        })
        listing = Listing.objects.get()
        self.assertRedirects(response, listing.get_absolute_url())
        self.assertEqual(listing.seller, user)
        self.assertEqual(listing.status, Listing.Status.AVAILABLE)
        self.assertTrue(listing.is_free)
        self.assertTrue(listing.image.name.startswith('listings/'))

    def photo(self, name):
        return SimpleUploadedFile(name, TINY_GIF, content_type='image/gif')

    def test_listing_with_three_photos_has_a_gallery(self):
        self.client.force_login(make_user('seller'))
        self.client.post(reverse('listings:create'), {
            'title': 'Desk lamp', 'description': 'Works fine', 'category': 'furniture',
            'condition': 'good', 'price': 100, 'campus': 'naryn',
            'image': self.photo('a.gif'), 'image_2': self.photo('b.gif'), 'image_3': self.photo('c.gif'),
        })
        listing = Listing.objects.get()
        self.assertEqual(len(listing.photos), 3)

        response = self.client.get(listing.get_absolute_url())
        self.assertContains(response, 'data-gallery-next')
        self.assertContains(response, 'class="gallery-thumb ', count=1)  # the active one
        self.assertContains(response, 'data-index=', count=3)

        self.client.force_login(make_user('buyer'))
        response = self.client.get(reverse('listings:index'))
        self.assertContains(response, 'data-photo-cycle')
        self.assertContains(response, 'listing-photo-extra', count=2)

    def test_extra_photo_moves_up_when_main_photo_is_removed(self):
        user = make_user('seller')
        self.client.force_login(user)
        listing = make_listing(user, image=self.photo('a.gif'), image_2=self.photo('b.gif'))
        second = listing.image_2.name

        self.client.post(reverse('listings:update', args=[listing.pk]), {
            'title': listing.title, 'description': 'x', 'category': listing.category,
            'condition': 'good', 'price': 100, 'campus': 'naryn', 'image-clear': 'on',
        })
        listing.refresh_from_db()
        self.assertEqual(listing.image.name, second)
        self.assertFalse(listing.image_2)

    def test_single_photo_has_no_arrows(self):
        user = make_user('seller')
        listing = make_listing(user, image_3=self.photo('only.gif'))
        self.assertTrue(listing.image)  # the lone photo became the main one
        response = self.client.get(listing.get_absolute_url())
        self.assertNotContains(response, 'data-gallery-next')

    def test_negative_price_rejected(self):
        self.client.force_login(make_user('seller'))
        response = self.client.post(reverse('listings:create'), {
            'title': 'X', 'description': 'Y', 'category': 'other',
            'condition': 'good', 'price': -5, 'campus': 'naryn',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Listing.objects.exists())

    def test_seller_without_whatsapp_is_sent_to_profile(self):
        self.client.force_login(make_user('seller', whatsapp=''))
        self.assertRedirects(self.client.get(reverse('listings:create')), reverse('profile'))


class OwnershipTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.other = make_user('other')
        self.listing = make_listing(self.seller)

    def test_other_users_cannot_edit_delete_or_change_status(self):
        self.client.force_login(self.other)
        pk = self.listing.pk
        self.assertEqual(self.client.get(reverse('listings:update', args=[pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('listings:delete', args=[pk])).status_code, 404)
        response = self.client.post(reverse('listings:update_status', args=[pk]), {'status': 'sold'})
        self.assertEqual(response.status_code, 404)

        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.Status.AVAILABLE)

    def test_seller_can_change_status(self):
        self.client.force_login(self.seller)
        url = reverse('listings:update_status', args=[self.listing.pk])
        self.client.post(url, {'status': 'reserved'})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.Status.RESERVED)

        self.client.post(url, {'status': 'bogus'})
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.Status.RESERVED)

    def test_status_change_requires_post(self):
        self.client.force_login(self.seller)
        response = self.client.get(reverse('listings:update_status', args=[self.listing.pk]))
        self.assertEqual(response.status_code, 405)

    def test_seller_can_edit_and_delete(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.listing.get_absolute_url())
        self.assertContains(response, 'Manage your listing')

        self.client.post(reverse('listings:update', args=[self.listing.pk]), {
            'title': 'Calculus textbook (cheaper!)', 'description': 'Stewart', 'category': 'textbooks',
            'condition': 'good', 'price': 300, 'campus': 'naryn',
        })
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.price, 300)

        response = self.client.post(reverse('listings:delete', args=[self.listing.pk]))
        self.assertRedirects(response, reverse('profile'))
        self.assertFalse(Listing.objects.exists())


class CategoryTileTests(TestCase):
    def setUp(self):
        seller = make_user('seller')
        make_listing(seller)  # textbook
        make_listing(seller, title='Lamp', category=Listing.Category.FURNITURE, price=0)
        make_listing(seller, title='Old chair', category=Listing.Category.FURNITURE, status=Listing.Status.SOLD)

    def tiles(self, **params):
        response = self.client.get(reverse('listings:index'), params)
        return response, {tile['label']: tile for tile in response.context['category_tiles']}

    def test_tiles_count_items_on_sale(self):
        response, tiles = self.tiles()
        self.assertEqual(len(tiles), 7)
        self.assertEqual(tiles['Textbooks & study materials']['count'], 1)
        self.assertEqual(tiles['Dorm & furniture']['count'], 1)  # the sold chair isn't counted
        self.assertEqual(tiles['Free stuff']['count'], 1)
        self.assertContains(response, 'class="category-tile ', count=7)

    def test_tile_links_keep_search_and_toggle(self):
        _, tiles = self.tiles(q='lamp', campus='naryn', page='1')
        url = tiles['Dorm & furniture']['url']
        self.assertIn('category=furniture', url)
        self.assertIn('q=lamp', url)
        self.assertIn('campus=naryn', url)
        self.assertNotIn('page=', url)

        # The active tile turns the filter off again.
        response, tiles = self.tiles(category='furniture', q='lamp')
        self.assertTrue(tiles['Dorm & furniture']['active'])
        self.assertNotIn('category=', tiles['Dorm & furniture']['url'])
        # The heading names the chosen category (checked via the context, not the exact HTML,
        # so restyling the page doesn't break the test).
        self.assertEqual(response.context['current_category'], 'Dorm & furniture')
        self.assertContains(response, 'Dorm &amp; furniture')

    def test_free_tile(self):
        _, tiles = self.tiles()
        self.assertIn('free=1', tiles['Free stuff']['url'])
        response, tiles = self.tiles(free='1')
        self.assertTrue(tiles['Free stuff']['active'])
        self.assertEqual([l.title for l in response.context['listings']], ['Lamp'])


class LanguageTests(TestCase):
    def test_switching_to_russian_and_back(self):
        make_listing(make_user('seller'))
        response = self.client.post(reverse('set_language'), {'language': 'ru', 'next': '/'})
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        page = self.client.get('/')
        self.assertContains(page, 'Каталог')  # "Browse"
        self.assertContains(page, 'Учебники и материалы')  # category name from the model
        self.assertContains(page, '<html lang="ru"')
        self.client.post(reverse('set_language'), {'language': 'en', 'next': '/'})
        self.assertContains(self.client.get('/'), 'Browse')

    def test_navbar_has_theme_and_language_buttons(self):
        page = self.client.get('/')
        self.assertContains(page, 'id="theme-toggle"')
        self.assertContains(page, 'name="language" value="ru"')
