from django.urls import path
from . import views

urlpatterns = [
    path('', views.boot_screen, name='boot'),
    path('home/', views.home, name='home'),

    # Voter
    path('voter/register/', views.voter_register, name='voter_register'),
    path('voter/login/', views.voter_login, name='voter_login'),
    path('voter/logout/', views.voter_logout, name='voter_logout'),
    path('voter/verify-face/', views.verify_face, name='verify_face'),
    path('voter/dashboard/', views.voter_dashboard, name='voter_dashboard'),
    path('voter/cast-vote/', views.cast_vote, name='cast_vote'),
    path('voter/barcode-login/', views.barcode_login, name='barcode_login'),
    path('voter/captcha/', views.get_captcha, name='get_captcha'),

    # Admin
    path('admin-panel/login/', views.admin_login, name='admin_login'),
    path('admin-panel/verify-face/', views.admin_verify_face, name='admin_verify_face'),
    path('admin-panel/logout/', views.admin_logout, name='admin_logout'),
    path('admin-panel/dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/candidate/add/', views.add_candidate, name='add_candidate'),
    path('admin-panel/candidate/delete/<int:pk>/', views.delete_candidate, name='delete_candidate'),
    path('admin-panel/voters/', views.admin_voters, name='admin_voters'),
    path('admin-panel/captcha/', views.get_captcha, name='admin_captcha'),

    path('admin-panel/declare-results/', views.declare_results, name='declare_results'),

    # PDF downloads (admin only)
    path('admin-panel/pdf/results/', views.pdf_results, name='pdf_results'),
    path('admin-panel/pdf/candidates/', views.pdf_candidates, name='pdf_candidates'),

    # Public
    path('results/', views.results, name='results'),
    path('blockchain/', views.blockchain_explorer, name='blockchain_explorer'),
    path('api/results/', views.api_results, name='api_results'),
]
