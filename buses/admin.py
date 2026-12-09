from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Count, F

from .forms import BusForm, PaymentForm, TripForm
from .models import Booking, Bus, Passenger, Payment, Route, Trip


@admin.register(Bus)
class BusAdmin(admin.ModelAdmin):
	form = BusForm
	list_display = ('bus_name', 'bus_number', 'plate_number', 'capacity', 'bus_type', 'status')
	search_fields = ('bus_name', 'bus_number', 'plate_number')

	def save_model(self, request, obj, form, change):
		previous_capacity = Bus.objects.get(pk=obj.pk).capacity if change else None
		super().save_model(request, obj, form, change)
		if change and previous_capacity != obj.capacity:
			active_booking_counts = dict(
				Booking.objects.filter(trip__bus=obj, status=Booking.BOOKED)
				.values('trip_id').annotate(total=Count('id'))
				.values_list('trip_id', 'total')
			)
			trips = list(obj.trips.all())
			for trip in trips:
				trip.available_seats = obj.capacity - active_booking_counts.get(trip.pk, 0)
			Trip.objects.bulk_update(trips, ['available_seats'])


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
	list_display = ('origin', 'destination', 'distance_km', 'estimated_duration_minutes')
	search_fields = ('origin', 'destination')


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
	form = TripForm
	list_display = ('route', 'bus', 'departure_date', 'departure_time', 'arrival_time', 'ticket_price', 'available_seats', 'status')
	list_filter = ('departure_date', 'route', 'status')


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
	list_display = ('full_name', 'email', 'phone')
	search_fields = ('full_name', 'email', 'phone')


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
	list_display = ('reference', 'passenger', 'trip', 'seat_number', 'ticket_price', 'status', 'booked_at')
	list_filter = ('status',)
	search_fields = ('passenger__full_name', 'trip__route__origin', 'trip__route__destination')

	def get_readonly_fields(self, request, obj=None):
		if obj:
			return ('reference', 'passenger', 'trip', 'seat_number', 'ticket_price', 'booked_at')
		return ('reference', 'booked_at')

	def has_delete_permission(self, request, obj=None):
		return False

	def save_model(self, request, obj, form, change):
		previous_status = Booking.objects.get(pk=obj.pk).status if change else None
		if not change:
			obj.ticket_price = obj.trip.ticket_price
		if obj.status == Booking.BOOKED and previous_status != Booking.BOOKED:
			if obj.trip.available_seats < 1:
				raise ValidationError('This trip has no available seats.')
		super().save_model(request, obj, form, change)
		if not change and obj.status == Booking.BOOKED:
			Trip.objects.filter(pk=obj.trip_id).update(available_seats=F('available_seats') - 1)
		elif previous_status == Booking.BOOKED and obj.status == Booking.CANCELLED:
			Trip.objects.filter(pk=obj.trip_id).update(available_seats=F('available_seats') + 1)
		elif previous_status == Booking.CANCELLED and obj.status == Booking.BOOKED:
			Trip.objects.filter(pk=obj.trip_id).update(available_seats=F('available_seats') - 1)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
	form = PaymentForm
	list_display = ('booking', 'amount', 'method', 'status', 'reference', 'recorded_at')
	list_filter = ('method', 'status', 'recorded_at')
	search_fields = ('booking__passenger__full_name', 'reference', 'booking__trip__route__origin')
