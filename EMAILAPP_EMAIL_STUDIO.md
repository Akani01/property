# OppoGlobe Email Studio (inside `emailapp`)

The Email Studio is installed as the `emailapp` Django app. It uses Django REST Framework JSON APIs and does not use Django Forms or ModelForms.

- Dashboard: `/emailapp/` (staff users only)
- API root: `/api/emailapp/`
- Subscribe: `POST /api/emailapp/subscribe/`
- Unsubscribe: `GET|POST /api/emailapp/unsubscribe/<token>/`
- Contacts: `/api/emailapp/subscribers/`
- Campaigns: `/api/emailapp/campaigns/`
- Recipient preview: `POST /api/emailapp/campaigns/preview/` with `{"category":"education"}`
- Send a saved draft: `POST /api/emailapp/campaigns/<id>/send/` with `{"confirm":true}`
- Delivery records: `/api/emailapp/deliveries/`
- Statistics: `/api/emailapp/campaigns/stats/`

Only active contacts with explicit consent for the selected category (or general updates) are campaign recipients. The legacy `Customer` model is retained for compatibility but is deliberately not included in sends automatically. Configure SMTP environment variables before sending real mail.

Run `python manage.py migrate`, then sign in as a Django staff user and open `/emailapp/`.
