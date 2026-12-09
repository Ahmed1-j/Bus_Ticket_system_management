from datetime import date, time

from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory
from django.test import TestCase
from django.urls import reverse

from .admin import BookingAdmin
from .models import Booking, Bus, Passenger, Payment, Route, Trip


class BookingWorkflowTests(TestCase):
	def setUp(self):
		self.bus = Bus.objects.create(
			bus_name='Campus Express',
			bus_number='BUS-101',
			plate_number='ABC-101',
			capacity=3,
			bus_type='Standard',
		)
		self.route = Route.objects.create(origin='North City', destination='Central City')
		self.trip = Trip.objects.create(
			bus=self.bus,
			route=self.route,
			departure_date=date(2027, 1, 15),
			departure_time=time(9, 0),
			arrival_time=time(12, 0),
			available_seats=3,
		)
		self.passenger = Passenger.objects.create(
			full_name='Avery Student',
			email='avery@example.com',
			phone='555-0101',
		)

	def test_booking_and_cancellation_update_available_seats(self):
		response = self.client.post(reverse('buses:trip_detail', args=[self.trip.pk]), {
			'passenger': self.passenger.pk,
			'seat_number': 2,
		})

		booking = Booking.objects.get(trip=self.trip, seat_number=2)
		self.assertRedirects(response, reverse('buses:ticket_detail', args=[booking.pk]))
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 2)

		response = self.client.post(reverse('buses:booking_cancel', args=[booking.pk]))

		self.assertRedirects(response, reverse('buses:booking_list'))
		self.trip.refresh_from_db()
		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.CANCELLED)
		self.assertEqual(self.trip.available_seats, 3)

	def test_duplicate_active_seat_is_rejected(self):
		Booking.objects.create(trip=self.trip, passenger=self.passenger, seat_number=1)
		another_passenger = Passenger.objects.create(full_name='Jordan Student', phone='555-0102')

		response = self.client.post(reverse('buses:trip_detail', args=[self.trip.pk]), {
			'passenger': another_passenger.pk,
			'seat_number': 1,
		})

		self.assertEqual(response.status_code, 200)
		self.assertEqual(Booking.objects.filter(trip=self.trip, seat_number=1).count(), 1)
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 3)

	def test_core_pages_and_trip_search_load(self):
		for url in [
			reverse('buses:dashboard'),
			reverse('buses:bus_list'),
			reverse('buses:bus_detail', args=[self.bus.pk]),
			reverse('buses:route_list'),
			reverse('buses:route_detail', args=[self.route.pk]),
			reverse('buses:trip_list'),
			reverse('buses:passenger_list'),
			reverse('buses:passenger_detail', args=[self.passenger.pk]),
			reverse('buses:booking_list'),
			reverse('buses:ticket_list'),
			reverse('buses:payment_list'),
			reverse('buses:payment_create'),
			reverse('buses:reports'),
			reverse('buses:notifications'),
			reverse('buses:settings'),
			reverse('buses:trip_search'),
		]:
			with self.subTest(url=url):
				self.assertEqual(self.client.get(url).status_code, 200)

		booking = Booking.objects.create(
			trip=self.trip, passenger=self.passenger, seat_number=1, ticket_price='12.50'
		)
		self.assertEqual(
			self.client.get(reverse('buses:ticket_detail', args=[booking.pk])).status_code,
			200,
		)

		response = self.client.get(reverse('buses:trip_search'), {
			'origin': 'North',
			'destination': 'Central',
			'departure_date': '2027-01-15',
		})
		self.assertContains(response, 'Campus Express')

	def test_bus_can_be_created_and_searched(self):
		response = self.client.post(reverse('buses:bus_create'), {
			'bus_name': 'Coastal Coach',
			'bus_number': 'BUS-202',
			'plate_number': 'XYZ-202',
			'capacity': 40,
			'bus_type': 'Coach',
			'status': 'Available',
		})

		self.assertRedirects(response, reverse('buses:bus_list'))
		response = self.client.get(reverse('buses:bus_list'), {'q': 'XYZ-202'})
		self.assertContains(response, 'Coastal Coach')
		bus = Bus.objects.get(bus_number='BUS-202')
		self.client.post(reverse('buses:bus_edit', args=[bus.pk]), {
			'bus_name': 'Coastal Coach Updated',
			'bus_number': 'BUS-202',
			'plate_number': 'XYZ-202',
			'capacity': 42,
			'bus_type': 'Coach',
			'status': 'Available',
		})
		bus.refresh_from_db()
		self.assertEqual(bus.bus_name, 'Coastal Coach Updated')
		self.assertRedirects(
			self.client.post(reverse('buses:bus_delete', args=[bus.pk])),
			reverse('buses:bus_list'),
		)
		self.assertFalse(Bus.objects.filter(pk=bus.pk).exists())

	def test_route_rejects_identical_origin_and_destination(self):
		response = self.client.post(reverse('buses:route_create'), {
			'origin': 'North Campus',
			'destination': 'north campus',
			'distance_km': 5,
			'estimated_duration_minutes': 10,
		})

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Origin and destination must be different.')
		self.assertFalse(Route.objects.filter(origin__iexact='North Campus').exists())

	def test_route_trip_and_passenger_crud(self):
		route_response = self.client.post(reverse('buses:route_create'), {
			'origin': 'East Campus',
			'destination': 'West Campus',
			'distance_km': 12,
		})
		self.assertRedirects(route_response, reverse('buses:route_list'))
		route = Route.objects.get(origin='East Campus')
		self.client.post(reverse('buses:route_edit', args=[route.pk]), {
			'origin': 'East Station',
			'destination': 'West Campus',
			'distance_km': 14,
		})
		route.refresh_from_db()
		self.assertEqual(route.origin, 'East Station')

		trip_response = self.client.post(reverse('buses:trip_create'), {
			'bus': self.bus.pk,
			'route': route.pk,
			'departure_date': '2027-02-01',
			'departure_time': '10:00',
			'arrival_time': '11:00',
			'ticket_price': '12.50',
			'status': Trip.SCHEDULED,
		})
		self.assertRedirects(trip_response, reverse('buses:trip_list'))
		trip = Trip.objects.get(route=route)
		self.assertEqual(trip.available_seats, self.bus.capacity)
		self.client.post(reverse('buses:trip_edit', args=[trip.pk]), {
			'bus': self.bus.pk,
			'route': route.pk,
			'departure_date': '2027-02-02',
			'departure_time': '10:30',
			'arrival_time': '11:30',
			'ticket_price': '12.50',
			'status': Trip.SCHEDULED,
		})
		trip.refresh_from_db()
		self.assertEqual(trip.departure_date, date(2027, 2, 2))

		passenger_response = self.client.post(reverse('buses:passenger_create'), {
			'full_name': 'Taylor Rider',
			'email': 'taylor@example.com',
			'phone': '555-0199',
		})
		self.assertRedirects(passenger_response, reverse('buses:passenger_list'))
		passenger = Passenger.objects.get(full_name='Taylor Rider')
		self.client.post(reverse('buses:passenger_edit', args=[passenger.pk]), {
			'full_name': 'Taylor Rider Updated',
			'email': 'taylor@example.com',
			'phone': '555-0198',
		})
		passenger.refresh_from_db()
		self.assertEqual(passenger.full_name, 'Taylor Rider Updated')
		self.assertRedirects(
			self.client.post(reverse('buses:passenger_delete', args=[passenger.pk])),
			reverse('buses:passenger_list'),
		)
		self.assertFalse(Passenger.objects.filter(pk=passenger.pk).exists())

		self.assertRedirects(
			self.client.post(reverse('buses:trip_delete', args=[trip.pk])),
			reverse('buses:trip_list'),
		)
		self.assertRedirects(
			self.client.post(reverse('buses:route_delete', args=[route.pk])),
			reverse('buses:route_list'),
		)

	def test_recorded_payment_drives_revenue_and_csv_report(self):
		booking = Booking.objects.create(
			trip=self.trip,
			passenger=self.passenger,
			seat_number=1,
			ticket_price='42.50',
		)
		response = self.client.post(reverse('buses:payment_create'), {
			'booking': booking.pk,
			'amount': '42.50',
			'method': 'cash',
			'status': Payment.RECORDED,
			'reference': 'RCPT-42',
		})
		self.assertRedirects(response, reverse('buses:payment_list'))
		self.assertEqual(Payment.objects.get(booking=booking).amount, 42.50)

		dashboard_response = self.client.get(reverse('buses:dashboard'))
		self.assertEqual(str(dashboard_response.context['revenue']), '42.5')
		self.assertEqual(sum(dashboard_response.context['chart_data']['dailyBookings']), 1)
		self.assertEqual(sum(dashboard_response.context['chart_data']['dailyRevenue']), 42.5)
		report_response = self.client.get(reverse('buses:reports'), {'period': 'day'})
		self.assertContains(report_response, '42.50')
		csv_response = self.client.get(reverse('buses:reports'), {
			'period': 'day', 'export': 'csv',
		})
		self.assertEqual(csv_response['Content-Type'], 'text/csv')
		self.assertIn(booking.reference.encode(), csv_response.content)

		payment = Payment.objects.get(booking=booking)
		payment.status = Payment.REFUNDED
		payment.save(update_fields=['status'])
		self.assertEqual(self.client.get(reverse('buses:dashboard')).context['revenue'], 0)

	def test_scheduled_trip_cannot_be_created_in_the_past(self):
		response = self.client.post(reverse('buses:trip_create'), {
			'bus': self.bus.pk,
			'route': self.route.pk,
			'departure_date': '2020-01-01',
			'departure_time': '10:00',
			'arrival_time': '11:00',
			'ticket_price': '10.00',
			'status': Trip.SCHEDULED,
		})
		self.assertEqual(response.status_code, 200)
		self.assertFalse(Trip.objects.filter(departure_date=date(2020, 1, 1)).exists())

	def test_capacity_edits_keep_existing_bookings_valid(self):
		self.client.post(reverse('buses:trip_detail', args=[self.trip.pk]), {
			'passenger': self.passenger.pk,
			'seat_number': 2,
		})
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 2)

		too_small = self.client.post(reverse('buses:bus_edit', args=[self.bus.pk]), {
			'bus_name': self.bus.bus_name,
			'bus_number': self.bus.bus_number,
			'plate_number': self.bus.plate_number,
			'capacity': 1,
			'bus_type': self.bus.bus_type,
			'status': self.bus.status,
		})
		self.assertEqual(too_small.status_code, 200)
		self.bus.refresh_from_db()
		self.assertEqual(self.bus.capacity, 3)

		larger = self.client.post(reverse('buses:bus_edit', args=[self.bus.pk]), {
			'bus_name': self.bus.bus_name,
			'bus_number': self.bus.bus_number,
			'plate_number': self.bus.plate_number,
			'capacity': 5,
			'bus_type': self.bus.bus_type,
			'status': self.bus.status,
		})
		self.assertRedirects(larger, reverse('buses:bus_list'))
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 4)

	def test_related_records_cannot_be_deleted(self):
		booking = Booking.objects.create(trip=self.trip, passenger=self.passenger, seat_number=1)
		delete_requests = [
			('buses:bus_delete', self.bus.pk, 'buses:bus_list'),
			('buses:route_delete', self.route.pk, 'buses:route_list'),
			('buses:trip_delete', self.trip.pk, 'buses:trip_list'),
			('buses:passenger_delete', self.passenger.pk, 'buses:passenger_list'),
		]
		for view_name, object_pk, redirect_name in delete_requests:
			with self.subTest(view=view_name):
				response = self.client.post(reverse(view_name, args=[object_pk]))
				self.assertRedirects(response, reverse(redirect_name))
		self.assertTrue(Bus.objects.filter(pk=self.bus.pk).exists())
		self.assertTrue(Route.objects.filter(pk=self.route.pk).exists())
		self.assertTrue(Trip.objects.filter(pk=self.trip.pk).exists())
		self.assertTrue(Passenger.objects.filter(pk=self.passenger.pk).exists())
		self.assertTrue(Booking.objects.filter(pk=booking.pk).exists())

	def test_admin_booking_updates_and_releases_seat(self):
		booking_admin = BookingAdmin(Booking, AdminSite())
		request = RequestFactory().post('/admin/buses/booking/add/')
		booking = Booking(trip=self.trip, passenger=self.passenger, seat_number=1)
		booking_admin.save_model(request, booking, form=None, change=False)
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 2)
		self.assertEqual(booking.ticket_price, self.trip.ticket_price)

		booking.status = Booking.CANCELLED
		booking_admin.save_model(request, booking, form=None, change=True)
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 3)

	def test_trip_bus_reassignment_preserves_booked_seat_count(self):
		self.client.post(reverse('buses:trip_detail', args=[self.trip.pk]), {
			'passenger': self.passenger.pk,
			'seat_number': 2,
		})
		replacement_bus = Bus.objects.create(
			bus_name='Replacement Coach',
			bus_number='BUS-303',
			plate_number='XYZ-303',
			capacity=5,
			bus_type='Coach',
		)
		response = self.client.post(reverse('buses:trip_edit', args=[self.trip.pk]), {
			'bus': replacement_bus.pk,
			'route': self.route.pk,
			'departure_date': '2027-01-15',
			'departure_time': '09:00',
			'arrival_time': '12:00',
			'ticket_price': '0.00',
			'status': Trip.SCHEDULED,
		})
		self.assertRedirects(response, reverse('buses:trip_list'))
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.bus, replacement_bus)
		self.assertEqual(self.trip.available_seats, 4)
		self.assertEqual(Booking.objects.get(trip=self.trip).seat_number, 2)

	def test_bus_list_filters_by_status_and_type(self):
		Bus.objects.create(
			bus_name='Out of Service Coach',
			bus_number='BUS-404',
			plate_number='XYZ-404',
			capacity=20,
			bus_type='Coach',
			status='Maintenance',
		)
		response = self.client.get(reverse('buses:bus_list'), {
			'status': 'Available',
			'bus_type': 'Standard',
		})
		self.assertContains(response, 'Campus Express')
		self.assertNotContains(response, 'Out of Service Coach')

	def test_passenger_search_matches_name_email_and_phone(self):
		for search_term in ['Avery', 'avery@example.com', '555-0101']:
			with self.subTest(search_term=search_term):
				response = self.client.get(reverse('buses:passenger_list'), {'q': search_term})
				self.assertContains(response, 'Avery Student')
				self.assertEqual(response.context['page_obj'].paginator.count, 1)

	def test_route_search_with_no_results_shows_empty_state(self):
		response = self.client.get(reverse('buses:trip_search'), {
			'origin': 'No Such Terminal',
			'destination': 'Nowhere',
		})
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'No departure found.')
		self.assertNotContains(response, 'Campus Express')

	def test_trip_schedule_rejects_arrival_before_departure(self):
		response = self.client.post(reverse('buses:trip_create'), {
			'bus': self.bus.pk,
			'route': self.route.pk,
			'departure_date': '2027-02-01',
			'departure_time': '10:00',
			'arrival_time': '09:59',
			'ticket_price': '12.50',
			'status': Trip.SCHEDULED,
		})
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Arrival must be later than departure.')
		self.assertFalse(Trip.objects.filter(departure_date=date(2027, 2, 1)).exists())

	def test_trip_list_is_ordered_by_departure_date(self):
		earlier_trip = Trip.objects.create(
			bus=self.bus,
			route=self.route,
			departure_date=date(2027, 1, 14),
			departure_time=time(10, 0),
			arrival_time=time(11, 0),
			available_seats=self.bus.capacity,
		)
		response = self.client.get(reverse('buses:trip_list'))
		self.assertEqual(response.context['records'][0].pk, earlier_trip.pk)

	def test_booking_list_searches_and_filters_status(self):
		active_booking = Booking.objects.create(
			trip=self.trip, passenger=self.passenger, seat_number=1,
		)
		cancelled_booking = Booking.objects.create(
			trip=self.trip, passenger=self.passenger, seat_number=2,
			status=Booking.CANCELLED,
		)
		response = self.client.get(reverse('buses:booking_list'), {
			'q': 'Avery', 'status': Booking.BOOKED,
		})
		self.assertContains(response, active_booking.reference)
		self.assertNotContains(response, cancelled_booking.reference)
		self.assertEqual(response.context['booking_count'], 1)

	def test_repeated_booking_cancellation_does_not_release_extra_seats(self):
		booking = Booking.objects.create(
			trip=self.trip, passenger=self.passenger, seat_number=1,
		)
		self.trip.available_seats = 2
		self.trip.save(update_fields=['available_seats'])
		cancel_url = reverse('buses:booking_cancel', args=[booking.pk])

		first_response = self.client.post(cancel_url)
		self.assertRedirects(first_response, reverse('buses:booking_list'))
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, 3)

		second_response = self.client.post(cancel_url)
		self.assertRedirects(second_response, reverse('buses:booking_list'))
		self.trip.refresh_from_db()
		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.CANCELLED)
		self.assertEqual(self.trip.available_seats, 3)

	def test_booking_rejects_seat_beyond_bus_capacity(self):
		response = self.client.post(reverse('buses:trip_detail', args=[self.trip.pk]), {
			'passenger': self.passenger.pk,
			'seat_number': 4,
		})
		self.assertEqual(response.status_code, 200)
		self.assertFalse(Booking.objects.filter(trip=self.trip, seat_number=4).exists())
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, self.bus.capacity)

	def test_search_booking_ticket_cancel_and_seat_release_flow(self):
		search_url = reverse('buses:trip_search')
		search_params = {
			'origin': self.route.origin,
			'destination': self.route.destination,
			'departure_date': self.trip.departure_date.isoformat(),
		}
		search_response = self.client.get(search_url, search_params)
		self.assertContains(search_response, 'Campus Express')

		booking_response = self.client.post(reverse('buses:trip_detail', args=[self.trip.pk]), {
			'passenger': self.passenger.pk,
			'seat_number': 3,
		})
		booking = Booking.objects.get(trip=self.trip, seat_number=3)
		self.assertRedirects(booking_response, reverse('buses:ticket_detail', args=[booking.pk]))
		ticket_response = self.client.get(reverse('buses:ticket_detail', args=[booking.pk]))
		self.assertContains(ticket_response, booking.reference)
		self.assertContains(ticket_response, 'Booked')

		self.client.post(reverse('buses:booking_cancel', args=[booking.pk]))
		self.trip.refresh_from_db()
		self.assertEqual(self.trip.available_seats, self.bus.capacity)
		search_response = self.client.get(search_url, search_params)
		self.assertContains(search_response, '3 seats open')
		trip_response = self.client.get(reverse('buses:trip_detail', args=[self.trip.pk]))
		self.assertContains(trip_response, 'data-seat-number="3"')
		self.assertContains(trip_response, 'aria-label="Seat 3 available"')
