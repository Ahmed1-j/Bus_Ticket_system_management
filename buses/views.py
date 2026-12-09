import csv
from datetime import date, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.deletion import ProtectedError
from django.db.models.functions import TruncDate, TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
	BookingForm, BusForm, PassengerForm, PaymentForm, ReportFilterForm,
	RouteForm, TripForm, TripSearchForm,
)
from .models import Booking, Bus, Passenger, Payment, Route, Trip


def dashboard(request):
	today = timezone.localdate()
	week_ago = today - timedelta(days=6)
	month_start = today.replace(day=1)
	month_starts = []
	for offset in range(5, -1, -1):
		month = month_start.month - offset
		year = month_start.year
		while month <= 0:
			month += 12
			year -= 1
		month_starts.append(date(year, month, 1))
	month_end = date(today.year + (today.month == 12), today.month % 12 + 1, 1)

	scheduled_trips = Trip.objects.filter(status=Trip.SCHEDULED, departure_date__gte=today)
	seat_rows = list(scheduled_trips.values_list('bus__capacity', 'available_seats'))
	total_seats = sum(capacity for capacity, _ in seat_rows)
	available_seats = sum(available for _, available in seat_rows)
	occupied_seats = max(total_seats - available_seats, 0)
	payment_totals = Payment.objects.aggregate(
		received=Sum('amount', filter=Q(status=Payment.RECORDED)),
		refunded=Sum('amount', filter=Q(status=Payment.REFUNDED)),
	)
	revenue = payment_totals['received'] or 0

	daily_labels = [week_ago + timedelta(days=index) for index in range(7)]
	daily_booking_rows = Booking.objects.filter(booked_at__date__range=(week_ago, today)).annotate(
		day=TruncDate('booked_at')
	).values('day').annotate(total=Count('id'))
	daily_bookings = {row['day']: row['total'] for row in daily_booking_rows}
	daily_paid_rows = Payment.objects.filter(
		recorded_at__date__range=(week_ago, today), status=Payment.RECORDED,
	).annotate(day=TruncDate('recorded_at')).values('day').annotate(total=Sum('amount'))
	daily_revenue = {row['day']: row['total'] for row in daily_paid_rows}

	monthly_booking_rows = Booking.objects.filter(
		booked_at__date__gte=month_starts[0], booked_at__date__lt=month_end,
	).annotate(month=TruncMonth('booked_at')).values('month').annotate(total=Count('id'))
	monthly_bookings = {row['month'].date().replace(day=1): row['total'] for row in monthly_booking_rows}
	monthly_payment_rows = Payment.objects.filter(
		recorded_at__date__gte=month_starts[0], recorded_at__date__lt=month_end,
		status=Payment.RECORDED,
	).annotate(month=TruncMonth('recorded_at')).values('month').annotate(total=Sum('amount'))
	monthly_revenue = {
		row['month'].date().replace(day=1): row['total'] for row in monthly_payment_rows
	}

	route_rows = Booking.objects.filter(status=Booking.BOOKED).values(
		'trip__route__origin', 'trip__route__destination'
	).annotate(total=Count('id')).order_by('-total')[:5]
	status_rows = Booking.objects.values('status').annotate(total=Count('id'))
	bus_rows = scheduled_trips.values('bus__bus_name').annotate(
		capacity=Sum('bus__capacity'), available=Sum('available_seats'),
	).order_by('bus__bus_name')
	chart_data = {
		'dailyLabels': [day.strftime('%a') for day in daily_labels],
		'dailyBookings': [daily_bookings.get(day, 0) for day in daily_labels],
		'dailyRevenue': [float(daily_revenue.get(day, 0)) for day in daily_labels],
		'monthLabels': [day.strftime('%b %Y') for day in month_starts],
		'monthBookings': [monthly_bookings.get(day, 0) for day in month_starts],
		'monthRevenue': [float(monthly_revenue.get(day, 0)) for day in month_starts],
		'routeLabels': [f"{row['trip__route__origin']} to {row['trip__route__destination']}" for row in route_rows],
		'routeBookings': [row['total'] for row in route_rows],
		'statusLabels': [row['status'].title() for row in status_rows],
		'statusCounts': [row['total'] for row in status_rows],
		'busLabels': [row['bus__bus_name'] for row in bus_rows],
		'busOccupancy': [
			round((row['capacity'] - row['available']) * 100 / row['capacity']) if row['capacity'] else 0
			for row in bus_rows
		],
	}
	context = {
		'bus_count': Bus.objects.count(),
		'route_count': Route.objects.count(),
		'trip_count': Trip.objects.count(),
		'passenger_count': Passenger.objects.count(),
		'booking_count': Booking.objects.count(),
		'available_seats': available_seats,
		'occupied_seats': occupied_seats,
		'total_seats': total_seats,
		'revenue': revenue,
		'upcoming_trips': scheduled_trips.select_related('bus', 'route').order_by(
			'departure_date', 'departure_time'
		)[:5],
		'has_analytics': Booking.objects.exists() or Payment.objects.exists(),
		'chart_data': chart_data,
	}
	return render(request, 'buses/dashboard.html', context)


def _record_form(request, form_class, title, redirect_name, instance=None):
	form = form_class(request.POST or None, instance=instance)
	if request.method == 'POST' and form.is_valid():
		form.save()
		messages.success(request, f'{title} saved successfully.')
		return redirect(redirect_name)
	return render(request, 'buses/form.html', {'form': form, 'title': title})


def _record_delete(request, instance, title, redirect_name):
	if request.method == 'POST':
		try:
			instance.delete()
			messages.success(request, f'{title} deleted successfully.')
		except (IntegrityError, ProtectedError):
			messages.error(request, f'This {title.lower()} cannot be deleted while it is in use.')
		return redirect(redirect_name)
	return render(request, 'buses/confirm_delete.html', {'object': instance, 'title': title})


def bus_list(request):
	query = request.GET.get('q', '').strip()
	status_filter = request.GET.get('status', '').strip()
	bus_type_filter = request.GET.get('bus_type', '').strip()
	buses = Bus.objects.annotate(
		active_trip_count=Count('trips', filter=Q(trips__status=Trip.SCHEDULED), distinct=True),
		occupied_seats=Count(
			'trips__bookings',
			filter=Q(trips__status=Trip.SCHEDULED, trips__bookings__status=Booking.BOOKED),
			distinct=True,
		),
	).order_by('bus_name')
	if query:
		buses = buses.filter(
			Q(bus_name__icontains=query) | Q(bus_number__icontains=query)
			| Q(plate_number__icontains=query) | Q(bus_type__icontains=query)
		)
	if status_filter:
		buses = buses.filter(status__iexact=status_filter)
	if bus_type_filter:
		buses = buses.filter(bus_type__iexact=bus_type_filter)
	page_obj = Paginator(buses, 10).get_page(request.GET.get('page'))
	for bus in page_obj:
		seat_capacity = bus.capacity * bus.active_trip_count
		bus.occupancy_percent = round(bus.occupied_seats * 100 / seat_capacity) if seat_capacity else 0
	return render(request, 'buses/record_list.html', {
		'title': 'Buses', 'kind': 'bus', 'records': page_obj, 'page_obj': page_obj, 'query': query,
		'status_filter': status_filter, 'bus_type_filter': bus_type_filter,
		'bus_status_choices': Bus.objects.exclude(status='').order_by('status').values_list(
			'status', flat=True
		).distinct(),
		'bus_type_choices': Bus.objects.exclude(bus_type='').order_by('bus_type').values_list(
			'bus_type', flat=True
		).distinct(),
		'create_url': 'buses:bus_create',
	})


def bus_create(request):
	return _record_form(request, BusForm, 'Add bus', 'buses:bus_list')


def bus_edit(request, pk):
	return _record_form(request, BusForm, 'Edit bus', 'buses:bus_list', get_object_or_404(Bus, pk=pk))


def bus_delete(request, pk):
	return _record_delete(request, get_object_or_404(Bus, pk=pk), 'Bus', 'buses:bus_list')


def bus_detail(request, pk):
	bus = get_object_or_404(Bus.objects.annotate(
		active_trip_count=Count(
			'trips', filter=Q(trips__status=Trip.SCHEDULED, trips__departure_date__gte=timezone.localdate()),
			distinct=True,
		),
		occupied_seats=Count(
			'trips__bookings',
			filter=Q(
				trips__status=Trip.SCHEDULED,
				trips__departure_date__gte=timezone.localdate(),
				trips__bookings__status=Booking.BOOKED,
			),
			distinct=True,
		),
	), pk=pk)
	seat_total = bus.capacity * bus.active_trip_count
	bus.occupancy_percent = round(bus.occupied_seats * 100 / seat_total) if seat_total else 0
	trips = bus.trips.select_related('route').order_by('-departure_date', '-departure_time')[:10]
	return render(request, 'buses/bus_detail.html', {
		'bus': bus, 'trips': trips, 'seat_total': seat_total,
		'available_total': max(seat_total - bus.occupied_seats, 0),
	})


def route_list(request):
	query = request.GET.get('q', '').strip()
	routes = Route.objects.all().order_by('origin', 'destination')
	if query:
		routes = routes.filter(Q(origin__icontains=query) | Q(destination__icontains=query))
	page_obj = Paginator(routes, 10).get_page(request.GET.get('page'))
	return render(request, 'buses/record_list.html', {
		'title': 'Routes', 'kind': 'route', 'records': page_obj, 'page_obj': page_obj, 'query': query,
		'create_url': 'buses:route_create',
	})


def route_create(request):
	return _record_form(request, RouteForm, 'Add route', 'buses:route_list')


def route_edit(request, pk):
	return _record_form(request, RouteForm, 'Edit route', 'buses:route_list', get_object_or_404(Route, pk=pk))


def route_delete(request, pk):
	return _record_delete(request, get_object_or_404(Route, pk=pk), 'Route', 'buses:route_list')


def route_detail(request, pk):
	route = get_object_or_404(Route, pk=pk)
	trips = route.trips.select_related('bus').order_by('-departure_date', '-departure_time')[:10]
	return render(request, 'buses/route_detail.html', {'route': route, 'trips': trips})


def trip_list(request):
	query = request.GET.get('q', '').strip()
	trips = Trip.objects.select_related('bus', 'route').order_by('departure_date', 'departure_time')
	if query:
		trips = trips.filter(
			Q(route__origin__icontains=query) | Q(route__destination__icontains=query)
			| Q(bus__bus_name__icontains=query) | Q(bus__bus_number__icontains=query)
		)
	if request.GET.get('status'):
		trips = trips.filter(status=request.GET['status'])
	if request.GET.get('date'):
		trips = trips.filter(departure_date=request.GET['date'])
	page_obj = Paginator(trips, 10).get_page(request.GET.get('page'))
	return render(request, 'buses/record_list.html', {
		'title': 'Trips', 'kind': 'trip', 'records': page_obj, 'page_obj': page_obj,
		'query': query, 'status_filter': request.GET.get('status', ''),
		'date_filter': request.GET.get('date', ''),
		'trip_status_choices': Trip.STATUS_CHOICES,
		'create_url': 'buses:trip_create',
	})


def trip_create(request):
	return _record_form(request, TripForm, 'Add trip', 'buses:trip_list')


def trip_edit(request, pk):
	return _record_form(request, TripForm, 'Edit trip', 'buses:trip_list', get_object_or_404(Trip, pk=pk))


def trip_delete(request, pk):
	return _record_delete(request, get_object_or_404(Trip, pk=pk), 'Trip', 'buses:trip_list')


def passenger_list(request):
	query = request.GET.get('q', '').strip()
	passengers = Passenger.objects.all().order_by('full_name')
	if query:
		passengers = passengers.filter(
			Q(full_name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query)
		)
	page_obj = Paginator(passengers, 10).get_page(request.GET.get('page'))
	return render(request, 'buses/record_list.html', {
		'title': 'Passengers', 'kind': 'passenger', 'records': page_obj, 'page_obj': page_obj,
		'query': query,
		'create_url': 'buses:passenger_create',
	})


def passenger_create(request):
	return _record_form(request, PassengerForm, 'Add passenger', 'buses:passenger_list')


def passenger_edit(request, pk):
	return _record_form(
		request, PassengerForm, 'Edit passenger', 'buses:passenger_list',
		get_object_or_404(Passenger, pk=pk),
	)


def passenger_delete(request, pk):
	return _record_delete(
		request, get_object_or_404(Passenger, pk=pk), 'Passenger', 'buses:passenger_list'
	)


def passenger_detail(request, pk):
	passenger = get_object_or_404(Passenger, pk=pk)
	bookings = passenger.bookings.select_related('trip__bus', 'trip__route').order_by('-booked_at')
	return render(request, 'buses/passenger_detail.html', {
		'passenger': passenger, 'bookings': bookings,
		'active_booking_count': bookings.filter(status=Booking.BOOKED).count(),
	})


def trip_search(request):
	form = TripSearchForm(request.GET or None)
	trips = Trip.objects.filter(
		status=Trip.SCHEDULED, available_seats__gt=0, departure_date__gte=timezone.localdate()
	).select_related('bus', 'route').order_by('departure_date', 'departure_time')
	searched = bool(request.GET)
	if form.is_valid():
		origin = form.cleaned_data['origin']
		destination = form.cleaned_data['destination']
		departure_date = form.cleaned_data['departure_date']
		if origin:
			trips = trips.filter(route__origin__icontains=origin)
		if destination:
			trips = trips.filter(route__destination__icontains=destination)
		if departure_date:
			trips = trips.filter(departure_date=departure_date)
	else:
		trips = Trip.objects.none()
	return render(request, 'buses/trip_search.html', {
		'form': form, 'trips': trips, 'searched': searched,
	})


def trip_detail(request, pk):
	trip = get_object_or_404(Trip.objects.select_related('bus', 'route'), pk=pk)
	booking_form = BookingForm(trip=trip)
	if request.method == 'POST':
		if trip.status != Trip.SCHEDULED or trip.departure_date < timezone.localdate():
			messages.error(request, 'This trip is not open for booking.')
			return redirect('buses:trip_detail', pk=pk)
		try:
			with transaction.atomic():
				trip = get_object_or_404(
					Trip.objects.select_for_update().select_related('bus', 'route'), pk=pk
				)
				booking_form = BookingForm(request.POST, trip=trip)
				if booking_form.is_valid():
					if trip.available_seats < 1:
						messages.error(request, 'There are no available seats on this trip.')
					else:
						booking = booking_form.save(commit=False)
						booking.trip = trip
						booking.ticket_price = trip.ticket_price
						booking.save()
						Trip.objects.filter(pk=trip.pk).update(available_seats=F('available_seats') - 1)
						messages.success(request, f'Booking {booking.reference} confirmed.')
						return redirect('buses:ticket_detail', pk=booking.pk)
		except IntegrityError:
			booking_form.add_error('seat_number', 'This seat has just been booked. Choose another seat.')
	trip.refresh_from_db()
	booked_seats = set(trip.bookings.filter(status=Booking.BOOKED).values_list('seat_number', flat=True))
	seats = [
		{'number': seat_number, 'booked': seat_number in booked_seats}
		for seat_number in range(1, trip.bus.capacity + 1)
	]
	return render(request, 'buses/trip_detail.html', {
		'trip': trip, 'seats': seats, 'booking_form': booking_form,
		'can_book': trip.status == Trip.SCHEDULED and trip.departure_date >= timezone.localdate(),
	})


def ticket_list(request):
	bookings = Booking.objects.select_related(
		'trip__bus', 'trip__route', 'passenger'
	).order_by('-booked_at')
	return render(request, 'buses/ticket_list.html', {'bookings': bookings})


def ticket_detail(request, pk):
	booking = get_object_or_404(
		Booking.objects.select_related('trip__bus', 'trip__route', 'passenger'), pk=pk
	)
	return render(request, 'buses/ticket_detail.html', {'booking': booking})


def booking_list(request):
	query = request.GET.get('q', '').strip()
	status_filter = request.GET.get('status', '').strip()
	bookings = Booking.objects.select_related(
		'trip__bus', 'trip__route', 'passenger'
	).order_by('-booked_at')
	if query:
		booking_filter = (
			Q(passenger__full_name__icontains=query)
			| Q(passenger__email__icontains=query)
			| Q(passenger__phone__icontains=query)
			| Q(trip__route__origin__icontains=query)
			| Q(trip__route__destination__icontains=query)
			| Q(trip__bus__bus_name__icontains=query)
		)
		if query.isdigit():
			booking_filter |= Q(seat_number=int(query))
		bookings = bookings.filter(booking_filter)
	if status_filter in dict(Booking.STATUS_CHOICES):
		bookings = bookings.filter(status=status_filter)
	page_obj = Paginator(bookings, 15).get_page(request.GET.get('page'))
	return render(request, 'buses/booking_list.html', {
		'bookings': page_obj,
		'page_obj': page_obj,
		'booking_count': page_obj.paginator.count,
		'query': query,
		'status_filter': status_filter,
		'booking_status_choices': Booking.STATUS_CHOICES,
	})


def payment_list(request):
	payments = Payment.objects.select_related(
		'booking__passenger', 'booking__trip__route'
	).order_by('-recorded_at')
	return render(request, 'buses/payment_list.html', {'payments': payments})


def payment_create(request):
	return _record_form(request, PaymentForm, 'Record payment', 'buses:payment_list')


def payment_edit(request, pk):
	return _record_form(
		request, PaymentForm, 'Edit payment record', 'buses:payment_list',
		get_object_or_404(Payment, pk=pk),
	)


def payment_delete(request, pk):
	return _record_delete(
		request, get_object_or_404(Payment, pk=pk), 'Payment record', 'buses:payment_list'
	)


def _report_start(period, today):
	if period == 'day':
		return today
	if period == 'week':
		return today - timedelta(days=6)
	return today.replace(day=1)


def reports(request):
	form = ReportFilterForm(request.GET or None)
	period = form.cleaned_data['period'] if form.is_bound and form.is_valid() else 'month'
	today = timezone.localdate()
	start_date = _report_start(period, today)
	bookings = Booking.objects.filter(booked_at__date__range=(start_date, today))
	payments = Payment.objects.filter(recorded_at__date__range=(start_date, today))
	received = payments.filter(status=Payment.RECORDED).aggregate(total=Sum('amount'))['total'] or 0
	refunded = payments.filter(status=Payment.REFUNDED).aggregate(total=Sum('amount'))['total'] or 0
	booking_stats = bookings.aggregate(
		total=Count('id'),
		active=Count('id', filter=Q(status=Booking.BOOKED)),
		cancelled=Count('id', filter=Q(status=Booking.CANCELLED)),
		passengers=Count('passenger', distinct=True),
	)
	route_rows = bookings.values('trip__route__origin', 'trip__route__destination').annotate(
		bookings=Count('id'),
		revenue=Sum('ticket_price', filter=Q(status=Booking.BOOKED)),
	).order_by('-bookings')[:10]
	day_count = (today - start_date).days + 1
	days = [start_date + timedelta(days=index) for index in range(day_count)]
	booking_rows = bookings.annotate(day=TruncDate('booked_at')).values('day').annotate(total=Count('id'))
	booking_by_day = {row['day']: row['total'] for row in booking_rows}
	payment_rows = payments.filter(status=Payment.RECORDED).annotate(
		day=TruncDate('recorded_at')
	).values('day').annotate(total=Sum('amount'))
	revenue_by_day = {row['day']: row['total'] for row in payment_rows}
	future_trips = Trip.objects.filter(status=Trip.SCHEDULED, departure_date__gte=today)
	bus_rows = future_trips.values('bus__bus_name').annotate(
		capacity=Sum('bus__capacity'), available=Sum('available_seats'),
	).order_by('bus__bus_name')
	chart_data = {
		'labels': [day.strftime('%b %d') for day in days],
		'bookings': [booking_by_day.get(day, 0) for day in days],
		'revenue': [float(revenue_by_day.get(day, 0)) for day in days],
		'busLabels': [row['bus__bus_name'] for row in bus_rows],
		'busOccupancy': [
			round((row['capacity'] - row['available']) * 100 / row['capacity']) if row['capacity'] else 0
			for row in bus_rows
		],
	}
	if request.GET.get('export') == 'csv':
		response = HttpResponse(content_type='text/csv')
		response['Content-Disposition'] = f'attachment; filename="bus-reports-{period}.csv"'
		writer = csv.writer(response)
		writer.writerow(['Booking reference', 'Passenger', 'Route', 'Travel date', 'Seat', 'Status', 'Fare'])
		for booking in bookings.select_related('passenger', 'trip__route', 'trip__bus'):
			writer.writerow([
				booking.reference, booking.passenger.full_name,
				f'{booking.trip.route.origin} to {booking.trip.route.destination}',
				booking.trip.departure_date, booking.seat_number,
				booking.get_status_display(), booking.ticket_price,
			])
		return response
	return render(request, 'buses/reports.html', {
		'form': form,
		'period': period,
		'start_date': start_date,
		'booking_stats': booking_stats,
		'received': received,
		'refunded': refunded,
		'net_revenue': received,
		'route_rows': route_rows,
		'bus_rows': bus_rows,
		'chart_data': chart_data,
		'has_data': bookings.exists() or payments.exists(),
	})


def notifications(request):
	items = []
	for booking in Booking.objects.select_related('passenger', 'trip__route').order_by('-booked_at')[:10]:
		items.append({
			'timestamp': booking.booked_at,
			'title': f'Booking {booking.reference}',
			'detail': f'{booking.passenger.full_name} · {booking.trip.route}',
			'url': 'buses:ticket_detail',
			'pk': booking.pk,
		})
	for payment in Payment.objects.select_related('booking').order_by('-recorded_at')[:10]:
		items.append({
			'timestamp': payment.recorded_at,
			'title': f'Payment {payment.get_status_display().lower()}',
			'detail': f'{payment.booking.reference} · {payment.amount}',
			'url': 'buses:payment_list',
			'pk': None,
		})
	items.sort(key=lambda item: item['timestamp'], reverse=True)
	return render(request, 'buses/notifications.html', {'items': items[:15]})


def settings_page(request):
	return render(request, 'buses/settings.html')


@require_POST
def booking_cancel(request, pk):
	with transaction.atomic():
		booking = get_object_or_404(
			Booking.objects.select_for_update().select_related('trip'), pk=pk
		)
		if booking.status == Booking.BOOKED:
			booking.status = Booking.CANCELLED
			booking.save(update_fields=['status'])
			Trip.objects.filter(pk=booking.trip_id).update(
				available_seats=F('available_seats') + 1
			)
			messages.success(request, f'Booking {booking.pk} cancelled and its seat released.')
		else:
			messages.info(request, 'This booking was already cancelled.')
	return redirect('buses:booking_list')
