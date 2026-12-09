from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.core.validators import MinValueValidator
from decimal import Decimal

class Bus(models.Model):
    bus_name = models.CharField(max_length=100)
    bus_number = models.CharField(max_length=50, unique=True)
    plate_number = models.CharField(max_length=50, unique=True)
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    bus_type = models.CharField(max_length=50)
    status = models.CharField(max_length=20, default='Available')

    def __str__(self):
        return self.bus_name


class Route(models.Model):
    origin = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    distance_km = models.PositiveIntegerField(blank=True, null=True)
    estimated_duration_minutes = models.PositiveIntegerField(blank=True, null=True)

    def __str__(self):
        return f'{self.origin} to {self.destination}'


class Trip(models.Model):
    SCHEDULED = 'scheduled'
    CANCELLED = 'cancelled'
    COMPLETED = 'completed'
    STATUS_CHOICES = [
        (SCHEDULED, 'Scheduled'),
        (CANCELLED, 'Cancelled'),
        (COMPLETED, 'Completed'),
    ]

    bus = models.ForeignKey(Bus, on_delete=models.PROTECT, related_name='trips')
    route = models.ForeignKey(Route, on_delete=models.PROTECT, related_name='trips')
    departure_date = models.DateField()
    departure_time = models.TimeField()
    arrival_time = models.TimeField()
    available_seats = models.PositiveIntegerField()
    ticket_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=SCHEDULED)

    def __str__(self):
        return f'{self.route} on {self.departure_date}'

    def clean(self):
        if self.departure_time and self.arrival_time and self.arrival_time <= self.departure_time:
            raise ValidationError({'arrival_time': 'Arrival must be later than departure.'})
        if self.bus_id and self.available_seats is not None and self.available_seats > self.bus.capacity:
            raise ValidationError({'available_seats': 'Available seats cannot exceed bus capacity.'})


class Passenger(models.Model):
    full_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30)

    def __str__(self):
        return self.full_name


class Booking(models.Model):
    BOOKED = 'booked'
    CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (BOOKED, 'Booked'),
        (CANCELLED, 'Cancelled'),
    ]

    trip = models.ForeignKey(Trip, on_delete=models.PROTECT, related_name='bookings')
    passenger = models.ForeignKey(Passenger, on_delete=models.PROTECT, related_name='bookings')
    seat_number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=BOOKED)
    ticket_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    booked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['trip', 'seat_number'],
                condition=Q(status='booked'),
                name='unique_active_trip_seat',
            ),
        ]
        ordering = ['-booked_at']

    def clean(self):
        if self.seat_number < 1:
            raise ValidationError({'seat_number': 'Seat numbers start at 1.'})
        if self.trip_id and self.seat_number > self.trip.bus.capacity:
            raise ValidationError({'seat_number': 'Seat number exceeds this bus capacity.'})
        if self.trip_id and self.status == self.BOOKED:
            duplicate = Booking.objects.filter(
                trip_id=self.trip_id,
                seat_number=self.seat_number,
                status=self.BOOKED,
            ).exclude(pk=self.pk)
            if duplicate.exists():
                raise ValidationError({'seat_number': 'This seat is already booked.'})

    def __str__(self):
        return f'{self.passenger} - {self.trip} - seat {self.seat_number}'

    @property
    def reference(self):
        return f'RT-{self.pk:08d}' if self.pk else 'Pending'


class Payment(models.Model):
    RECORDED = 'recorded'
    REFUNDED = 'refunded'
    STATUS_CHOICES = [
        (RECORDED, 'Recorded'),
        (REFUNDED, 'Refunded'),
    ]
    METHOD_CHOICES = [
        ('cash', 'Cash'),
        ('card', 'Card (record only)'),
        ('bank', 'Bank transfer'),
        ('other', 'Other'),
    ]

    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name='payment')
    amount = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    method = models.CharField(max_length=12, choices=METHOD_CHOICES, default='cash')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=RECORDED)
    reference = models.CharField(max_length=80, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']

    def __str__(self):
        return f'{self.booking.reference} - {self.amount}'
    