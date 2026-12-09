# Routebook Bus Ticket Booking System

A Django and SQLite application for bus operations: fleet and route management, trip schedules, passenger bookings, seat selection, printable tickets, and manually recorded payments. It does not process payments or connect to a payment gateway.

## Requirements

- Python 3.10 or newer
- Django 5.2 or newer

## Install and run on Windows

Open PowerShell in the folder containing `manage.py` and run:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install "Django>=5.2"
py manage.py makemigrations buses
py manage.py migrate
py manage.py createsuperuser
py manage.py runserver
```

The local SQLite database is intentionally excluded from GitHub. Set `DJANGO_SECRET_KEY` to a private, stable value for deployments; without it, Django generates a temporary development key each time the server starts. Do not use the development settings as-is for a public production deployment.

Open <http://127.0.0.1:8000/> for the booking system. Use <http://127.0.0.1:8000/admin/> for the Django administration site.

## Main workflows

1. Add buses and routes from their management pages.
2. Add a schedule with bus, route, departure/arrival times, fare, and status.
3. Use **Find trips** to search upcoming scheduled trips with seats available.
4. Open a trip, register a passenger if needed, select a seat, and confirm the booking to view its printable ticket.
5. View or cancel bookings from **Bookings**. Cancelling releases that seat; existing ticket and passenger records are protected from accidental deletion.
6. Record payments or refunds manually. Dashboard revenue totals recorded payments less recorded refunds.

## Dashboard and reports

The dashboard and reports use the current SQLite records for booking volume, route popularity, upcoming bus occupancy, and manually recorded payments currently marked recorded. Refunded payment records are excluded from revenue and shown separately. When there is no data, analytics panels show an empty state instead of example statistics. Reports can be filtered by day, week, or month and exported as a bookings CSV.

The interface supports a collapsible responsive sidebar and a light/dark/system appearance preference stored in the current browser. Bootstrap 5, Bootstrap Icons, Chart.js, and the optional DM Sans font are loaded from CDNs.

## Run checks and tests

```powershell
py manage.py check
py manage.py makemigrations --check --dry-run
py manage.py test buses
```