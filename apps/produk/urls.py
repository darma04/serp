"""
==========================================================================
 PRODUK URLS - Routing URL Modul Produk (SubCRUD)
==========================================================================
 Peta URL modul produk — menggunakan SubCRUD:

 Kategori (SubCRUD):
 - /produk/kategori/              → Daftar kategori produk
 - /produk/kategori/add/          → Tambah kategori
 - /produk/kategori/<id>/edit/    → Edit kategori
 - /produk/kategori/<id>/delete/  → Hapus kategori

 Satuan (SubCRUD):
 - /produk/satuan/                → Daftar satuan (unit of measure)
 - /produk/satuan/add/            → Tambah satuan
 - /produk/satuan/<id>/edit/      → Edit satuan
 - /produk/satuan/<id>/delete/    → Hapus satuan

 Produk (CRUD utama):
 - /produk/list/                  → Daftar produk
 - /produk/tambah/                → Tambah produk
 - /produk/import/                → Import produk dari file
 - /produk/<id>/edit/             → Edit produk
 - /produk/<id>/delete/           → Hapus produk

 Didaftarkan di config/urls.py: path('produk/', include('apps.produk.urls'))
==========================================================================
"""
from django.urls import path
from . import views

app_name = 'produk'  # Namespace URL — {% url 'produk:list' %}

urlpatterns = [
    # Kategori URLs
    path('kategori/', views.KategoriListView.as_view(), name='kategori'),
    path('kategori/add/', views.KategoriCreateView.as_view(), name='kategori_add'),
    path('kategori/<int:pk>/edit/', views.KategoriUpdateView.as_view(), name='kategori_edit'),
    path('kategori/<int:pk>/delete/', views.KategoriDeleteView.as_view(), name='kategori_delete'),
    
    # Satuan URLs
    path('satuan/', views.SatuanListView.as_view(), name='satuan'),
    path('satuan/add/', views.SatuanCreateView.as_view(), name='satuan_add'),
    path('satuan/<int:pk>/edit/', views.SatuanUpdateView.as_view(), name='satuan_edit'),
    path('satuan/<int:pk>/delete/', views.SatuanDeleteView.as_view(), name='satuan_delete'),
    
    # Produk URLs
    path('list/', views.ProdukListView.as_view(), name='list'),
    path('tambah/', views.ProdukCreateView.as_view(), name='tambah'),
    path('import/', views.ProdukImportView.as_view(), name='import'),
    path('<int:pk>/edit/', views.ProdukUpdateView.as_view(), name='edit'),
    path('<int:pk>/delete/', views.ProdukDeleteView.as_view(), name='delete'),
]
