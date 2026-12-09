from django import forms
from django.db import transaction
from django.db.models import Count, Max, Q
from django.utils import timezone

from .models import Booking, Bus, Passenger, Payment, Route, Trip


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs['class'] = 'form-check-input'
            else:
                field.widget.attrs['class'] = 'form-control'


class BusForm(StyledModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.original_capacity = self.instance.capacity if self.instance.pk else None

    def clean(self):
        cleaned_data = super().clean()
        capacity = cleaned_data.get('capacity')
        if self.instance.pk and capacity is not None:
            highest_booked_seat = Booking.objects.filter(
                trip__bus_id=self.instance.pk,
                status=Booking.BOOKED,
            ).aggregate(highest=Max('seat_number'))['highest']
            if highest_booked_seat and highest_booked_seat > capacity:
                self.add_error('capacity', 'Capacity cannot be lower than an already-booked seat number.')
        return cleaned_data

    def save(self, commit=True):
        bus = super().save(commit=False)
        if commit:
            with transaction.atomic():
                bus.save()
                if self.original_capacity is not None and bus.capacity != self.original_capacity:
                    active_booking_counts = dict(
                        Booking.objects.filter(trip__bus=bus, status=Booking.BOOKED)
                        .values('trip_id').annotate(total=Count('id'))
                        .values_list('trip_id', 'total')
                    )
                    trips = list(bus.trips.all())
                    for trip in trips:
                        trip.available_seats = bus.capacity - active_booking_counts.get(trip.pk, 0)
                    Trip.objects.bulk_update(trips, ['available_seats'])
            self.save_m2m()
        return bus

    class Meta:
        model = Bus
        fields = ['bus_name', 'bus_number', 'plate_number', 'capacity', 'bus_type', 'status']


class RouteForm(StyledModelForm):
    class Meta:
        model = Route
        fields = ['origin', 'destination', 'distance_km', 'estimated_duration_minutes']

    def clean(self):
        cleaned_data = super().clean()
        origin = cleaned_data.get('origin', '').strip()
        destination = cleaned_data.get('destination', '').strip()
        if origin and destination and origin.casefold() == destination.casefold():
            self.add_error('destination', 'Origin and destination must be different.')
        return cleaned_data


class TripForm(StyledModelForm):
    class Meta:
        model = Trip
        fields = [
            'bus', 'route', 'departure_date', 'departure_time', 'arrival_time',
            'ticket_price', 'status',
        ]
        widgets = {
            'departure_date': forms.DateInput(attrs={'type': 'date'}),
            'departure_time': forms.TimeInput(attrs={'type': 'time'}),
            'arrival_time': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        bus = cleaned_data.get('bus')
        departure_date = cleaned_data.get('departure_date')
        status = cleaned_data.get('status')
        if departure_date and status == Trip.SCHEDULED and departure_date < timezone.localdate():
            self.add_error('departure_date', 'A scheduled trip must depart today or in the future.')
        if self.instance.pk and bus and self.instance.bus_id != bus.pk:
            active_bookings = Booking.objects.filter(
                trip_id=self.instance.pk,
                status=Booking.BOOKED,
            )
            highest_booked_seat = active_bookings.aggregate(highest=Max('seat_number'))['highest']
            if highest_booked_seat and highest_booked_seat > bus.capacity:
                self.add_error('bus', 'The selected bus does not have enough seats for existing bookings.')
            else:
                self.instance.available_seats = bus.capacity - active_bookings.count()
        return cleaned_data

    def save(self, commit=True):
        trip = super().save(commit=False)
        if trip._state.adding:
            trip.available_seats = trip.bus.capacity
        if commit:
            trip.save()
            self.save_m2m()
        return trip


class PassengerForm(StyledModelForm):
    class Meta:
        model = Passenger
        fields = ['full_name', 'email', 'phone']


class BookingForm(StyledModelForm):
    seat_number = forms.IntegerField(min_value=1)

    class Meta:
        model = Booking
        fields = ['passenger', 'seat_number']

    def __init__(self, *args, trip=None, **kwargs):
        if 'instance' not in kwargs:
            kwargs['instance'] = Booking(trip=trip)
        super().__init__(*args, **kwargs)
        self.trip = trip or self.instance.trip
        booked = self.trip.bookings.filter(status=Booking.BOOKED).values_list('seat_number', flat=True)
        available = [
            seat for seat in range(1, self.trip.bus.capacity + 1)
            if seat not in booked
        ]
        self.fields['seat_number'].widget = forms.Select(
            choices=[('', 'Choose a seat')] + [(seat, f'Seat {seat}') for seat in available],
            attrs={'class': 'form-select', 'id': 'id_seat_number'},
        )


class TripSearchForm(forms.Form):
    origin = forms.CharField(max_length=100, required=False)
    destination = forms.CharField(max_length=100, required=False)
    departure_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


class PaymentForm(StyledModelForm):
    class Meta:
        model = Payment
        fields = ['booking', 'amount', 'method', 'status', 'reference']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        bookings = Booking.objects.filter(status=Booking.BOOKED).filter(
            Q(payment__isnull=True) | Q(pk=getattr(self.instance, 'booking_id', None))
        )
        self.fields['booking'].queryset = bookings.select_related('passenger', 'trip__route')


class ReportFilterForm(forms.Form):
    PERIOD_CHOICES = [
        ('day', 'Today'),
        ('week', 'This week'),
        ('month', 'This month'),
    ]
    period = forms.ChoiceField(choices=PERIOD_CHOICES, initial='month')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['period'].widget.attrs['class'] = 'form-select'