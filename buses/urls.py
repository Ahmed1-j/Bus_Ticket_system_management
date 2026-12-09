from django.urls import path

from . import views

app_name = 'buses'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('buses/', views.bus_list, name='bus_list'),
    path('buses/add/', views.bus_create, name='bus_create'),
    path('buses/<int:pk>/', views.bus_detail, name='bus_detail'),
    path('buses/<int:pk>/edit/', views.bus_edit, name='bus_edit'),
    path('buses/<int:pk>/delete/', views.bus_delete, name='bus_delete'),
    path('routes/', views.route_list, name='route_list'),
    path('routes/add/', views.route_create, name='route_create'),
    path('routes/<int:pk>/', views.route_detail, name='route_detail'),
    path('routes/<int:pk>/edit/', views.route_edit, name='route_edit'),
    path('routes/<int:pk>/delete/', views.route_delete, name='route_delete'),
    path('trips/', views.trip_list, name='trip_list'),
    path('trips/search/', views.trip_search, name='trip_search'),
    path('trips/add/', views.trip_create, name='trip_create'),
    path('trips/<int:pk>/', views.trip_detail, name='trip_detail'),
    path('trips/<int:pk>/edit/', views.trip_edit, name='trip_edit'),
    path('trips/<int:pk>/delete/', views.trip_delete, name='trip_delete'),
    path('passengers/', views.passenger_list, name='passenger_list'),
    path('passengers/add/', views.passenger_create, name='passenger_create'),
    path('passengers/<int:pk>/', views.passenger_detail, name='passenger_detail'),
    path('passengers/<int:pk>/edit/', views.passenger_edit, name='passenger_edit'),
    path('passengers/<int:pk>/delete/', views.passenger_delete, name='passenger_delete'),
    path('bookings/', views.booking_list, name='booking_list'),
    path('bookings/<int:pk>/cancel/', views.booking_cancel, name='booking_cancel'),
    path('tickets/', views.ticket_list, name='ticket_list'),
    path('tickets/<int:pk>/', views.ticket_detail, name='ticket_detail'),
    path('payments/', views.payment_list, name='payment_list'),
    path('payments/add/', views.payment_create, name='payment_create'),
    path('payments/<int:pk>/edit/', views.payment_edit, name='payment_edit'),
    path('payments/<int:pk>/delete/', views.payment_delete, name='payment_delete'),
    path('reports/', views.reports, name='reports'),
    path('notifications/', views.notifications, name='notifications'),
    path('settings/', views.settings_page, name='settings'),
]