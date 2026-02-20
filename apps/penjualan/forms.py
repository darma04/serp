"""
==========================================================================
 PENJUALAN FORMS - Form Customer, SO, dan SO Items Formset
==========================================================================
 File ini berisi:
 1. CustomerForm → Form CRUD customer
 2. SalesOrderForm → Form utama SO (customer, gudang, tanggal, dll)
 3. SalesOrderItemForm → Form per-item SO (produk, jumlah, harga, diskon)
 4. SalesOrderItemFormSet → Formset items SO

 Perbedaan dengan PO Forms:
 - SO punya field 'diskon' per-item (PO tidak)
 - SO menggunakan produk existing (PO bisa buat produk baru)
==========================================================================
"""

from django import forms
from django.forms import inlineformset_factory
from apps.penjualan.models import Customer, SalesOrder, SalesOrderItem
from apps.produk.models import Gudang, Produk


class CustomerForm(forms.ModelForm):
    """
    Form CRUD Customer.
    Fields: kode, nama, telepon, email, alamat, aktif
    """
    
    class Meta:
        """Konfigurasi form Customer — field identitas dan kontak."""
        model = Customer
        fields = ['kode', 'nama', 'telepon', 'email', 'alamat', 'aktif']
        widgets = {
            'kode': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CUST-001'}),
            'nama': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nama Customer'}),
            'telepon': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '021-12345678'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'email@customer.com'}),
            'alamat': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Alamat Customer'}),
            'aktif': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class SalesOrderForm(forms.ModelForm):
    """
    Form utama SALES ORDER.
    
    Fitur:
    - nomor_so bisa auto-generate jika dikosongkan
    - tanggal menggunakan datetime-local widget
    - diskon dan pajak level header (bukan per-item)
    - Customer dan gudang dropdown hanya yg aktif
    """
    
    class Meta:
        """Konfigurasi form SalesOrder — field utama SO termasuk diskon dan pajak."""
        model = SalesOrder
        fields = ['nomor_so', 'tanggal', 'customer', 'gudang', 'status', 'catatan', 'diskon', 'pajak']
        widgets = {
            'nomor_so': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Auto-generate jika kosong'}),
            'tanggal': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'customer': forms.Select(attrs={'class': 'form-select select2'}),
            'gudang': forms.Select(attrs={'class': 'form-select select2'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'catatan': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'diskon': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': '0'}),
            'pajak': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': '0'}),
        }
    
    def __init__(self, *args, **kwargs):
        """Inisialisasi form — filter dropdown aktif, set label Indonesia, format tanggal edit."""
        super().__init__(*args, **kwargs)
        # Filter dropdown → hanya data aktif
        self.fields['customer'].queryset = Customer.objects.filter(aktif=True)
        self.fields['gudang'].queryset = Gudang.objects.filter(aktif=True)
        
        # Label Indonesia
        self.fields['nomor_so'].label = 'Nomor SO'
        self.fields['tanggal'].label = 'Tanggal'
        self.fields['customer'].label = 'Customer'
        self.fields['gudang'].label = 'Gudang'
        self.fields['status'].label = 'Status'
        self.fields['catatan'].label = 'Catatan'
        self.fields['diskon'].label = 'Diskon (Rp)'
        self.fields['pajak'].label = 'Pajak (Rp)'
        
        # Placeholder dropdown kosong
        self.fields['customer'].empty_label = 'Pilih Customer'
        self.fields['gudang'].empty_label = 'Pilih Gudang'
        
        # Format tanggal saat edit (datetime-local format: YYYY-MM-DDThh:mm)
        if self.instance and self.instance.pk and self.instance.tanggal:
            self.initial['tanggal'] = self.instance.tanggal.strftime('%Y-%m-%dT%H:%M')


class SalesOrderItemForm(forms.ModelForm):
    """
    Form per-item SO — pilih produk existing, jumlah, harga, diskon.
    Digunakan dalam SalesOrderItemFormSet.
    """
    
    class Meta:
        """Konfigurasi form item SO — field produk, jumlah, harga, diskon, catatan."""
        model = SalesOrderItem
        fields = ['produk', 'jumlah', 'harga_satuan', 'diskon', 'catatan']
        widgets = {
            'produk': forms.Select(attrs={'class': 'form-select select2-item'}),
            'jumlah': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'harga_satuan': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'diskon': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'catatan': forms.TextInput(attrs={'class': 'form-control'}),
        }
    
    def __init__(self, *args, **kwargs):
        """Inisialisasi form — filter dropdown produk aktif saja."""
        super().__init__(*args, **kwargs)
        self.fields['produk'].queryset = Produk.objects.filter(aktif=True)
        self.fields['produk'].empty_label = 'Pilih Produk'


# ============================================================
# FORMSET — Items SO (inline formset)
# ============================================================
SalesOrderItemFormSet = inlineformset_factory(
    SalesOrder,              # Parent model
    SalesOrderItem,          # Child model
    form=SalesOrderItemForm,
    fields=['produk', 'jumlah', 'harga_satuan', 'diskon', 'catatan'],
    extra=1,                 # 1 form kosong extra
    can_delete=True,         # Bisa hapus item
    widgets={
        'produk': forms.Select(attrs={'class': 'form-select select2-item'}),
        'jumlah': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
        'harga_satuan': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
        'diskon': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
        'catatan': forms.TextInput(attrs={'class': 'form-control'}),
    }
)
