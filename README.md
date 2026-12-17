# MarketPlace

A campus marketplace for University of Central Asia students. Students list things they want to sell or give away (textbooks, electronics, dorm furniture, clothes and more), other students browse and message the seller in the built-in chat or on WhatsApp, and they meet on campus to make the deal. There is no online payment.

Only people with a `@gmail.com` email address can sign up.

## Features

- **Verified Gmail accounts.** Registration accepts only `@gmail.com` emails. The account is only created after the student opens the verification link sent to that address. Forgotten passwords can be reset by email.
- **Listings.** Title, description, category, condition, price (0 = free), campus and up to three photos.
- **Status.** Each listing is *available*, *reserved* or *sold*. Only the seller can change it.
- **Browse and search.** Search by keyword and filter by category, campus or free items. Sold items are hidden unless you ask for them. Results are paginated. Your own listings are left out while you are logged in; they are on your profile page.
- **Wishlist.** Save listings for later, see their total price, and send the seller an "I want to buy" message for one item or several at once.
- **Chat.** Buyers and sellers can message each other on the site.
- **Contact by WhatsApp.** Every student adds a WhatsApp number. Logged-in students can also contact the seller on WhatsApp with a ready-made message.
- **Ownership.** Only the seller can edit, delete or change the status of a listing.
- **Profile page.** Edit campus, WhatsApp number and photo, and see your listings, the items you bought and your buying and selling statistics.
- **Open browsing.** Anyone can browse and open listings. Posting, the wishlist, chat, the profile page and sellers' WhatsApp contacts need an account.
- **Two languages.** The site is available in English and Russian.

## Project structure

```text
mysite/          # settings, root URLs, shared form helpers
listings/        # the Listing model, browse/detail/create/edit/delete views
cart/            # the wishlist and purchase requests
chat/            # conversations and messages between students
users/           # registration, email activation, profiles, statistics
templates/       # base layout and shared form template
static/          # site styles (css/) and scripts (js/)
locale/          # Russian translations
```

## Getting started

```bash
git clone https://github.com/Asilj0n/MarketPlace.git
cd MarketPlace
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
copy .env.example .env           # Windows (macOS / Linux: cp .env.example .env)
python manage.py migrate
python manage.py createsuperuser # optional, for /admin/
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

### Activating accounts in development

In development, emails are **printed in the terminal** running `runserver` instead of being sent. After signing up, copy the activation link from the terminal and open it in your browser.

Open the link, then press the button on the page: the account is only created after that.

To send real emails through Gmail, copy `.env.example` to `.env` and fill in `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` (a Gmail app password). The steps are explained in `.env.example`. Never commit `.env`.

## Main URLs

| URL | Description |
|-----|-------------|
| `/` | Browse listings |
| `/new/` | Post a listing |
| `/<id>/` | Listing details |
| `/<id>/edit/` | Edit your listing |
| `/<id>/delete/` | Delete your listing |
| `/register/` | Sign up with a Gmail address |
| `/activate/<token>/` | Activation link from the email |
| `/login/`, `/logout/` | Log in / log out |
| `/password-reset/` | Reset a forgotten password |
| `/wishlist/` | Your saved listings |
| `/chat/` | Your conversations |
| `/profile/` | Your profile and your listings |
| `/admin/` | Django admin |

## Settings you may want to change

In `mysite/settings.py`:

- `ALLOWED_EMAIL_DOMAIN`: the email domain allowed to register (default `gmail.com`).
- `MAX_UPLOAD_SIZE_MB`: the largest photo upload allowed (default 5).

Campuses and their currencies are defined in `users/models.py` (`Campus`, `CAMPUS_CURRENCY`). Listing categories are defined in `listings/models.py`.

## Translations

Russian texts are in `locale/ru/LC_MESSAGES/django.po`. After editing that file, compile it:

```bash
python locale/compile_messages.py
```

## Running tests

```bash
python manage.py test
```

## History

This project started as the final project of our Django course: a food menu app. It was later rebuilt into a campus marketplace.
