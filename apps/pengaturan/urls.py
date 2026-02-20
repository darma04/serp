"""
==========================================================================
 PENGATURAN URLS - Routing URL untuk modul Pengaturan (Settings)
==========================================================================
 app_name = 'pengaturan' → Namespace URL

 /pengaturan/profil/                → Edit profil user
 /pengaturan/perusahaan/            → Pengaturan perusahaan + sistem

 /pengaturan/pembayaran/...         → Metode pembayaran CRUD + toggle
 /pengaturan/template-cetak/...     → Template cetak CRUD

 /pengaturan/manajemen-data/        → Statistik DB + riwayat backup
 /pengaturan/manajemen-data/backup/ → Export DB ke JSON
 /pengaturan/manajemen-data/restore/→ Import DB dari JSON
 /pengaturan/manajemen-data/reset/  → ⚠ Hapus semua transaksi
==========================================================================
"""

from django.urls import path
from . import views

app_name = 'pengaturan'  # Namespace URL

urlpatterns = [
    path('profil/', views.ProfilView.as_view(), name='profil'),
    path('perusahaan/', views.PerusahaanView.as_view(), name='perusahaan'),
    
    # Metode Pembayaran
    path('pembayaran/', views.MetodePembayaranListView.as_view(), name='metode_pembayaran_list'),
    path('pembayaran/tambah/', views.MetodePembayaranCreateView.as_view(), name='metode_pembayaran_create'),
    path('pembayaran/<int:pk>/', views.MetodePembayaranDetailView.as_view(), name='metode_pembayaran_detail'),
    path('pembayaran/<int:pk>/edit/', views.MetodePembayaranUpdateView.as_view(), name='metode_pembayaran_update'),
    path('pembayaran/<int:pk>/hapus/', views.MetodePembayaranDeleteView.as_view(), name='metode_pembayaran_delete'),
    path('pembayaran/<int:pk>/toggle/', views.toggle_metode_pembayaran, name='metode_pembayaran_toggle'),
    
    # Template Cetak
    path('template-cetak/', views.TemplateCetakListView.as_view(), name='template_cetak_list'),
    path('template-cetak/tambah/', views.TemplateCetakCreateView.as_view(), name='template_cetak_create'),
    path('template-cetak/<int:pk>/edit/', views.TemplateCetakUpdateView.as_view(), name='template_cetak_update'),
    
    # Manajemen Data
    path('manajemen-data/', views.ManajemenDataView.as_view(), name='manajemen_data'),
    path('manajemen-data/backup/', views.backup_data, name='backup_data'),
    path('manajemen-data/restore/', views.restore_data, name='restore_data'),
    path('manajemen-data/reset/', views.reset_data, name='reset_data'),
    path('manajemen-data/riwayat/<int:pk>/hapus/', views.hapus_riwayat_backup, name='hapus_riwayat_backup'),
]
