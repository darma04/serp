"""
==========================================================================
 BIAYA FORMS - Form Kategori Biaya & Transaksi Biaya
==========================================================================
 1. KategoriBiayaForm → Form CRUD kategori biaya (nama, deskripsi, aktif)
 2. TransaksiBiayaForm → Form catat pengeluaran biaya

 Fitur TransaksiBiayaForm:
 - Tanggal default ke hari ini (untuk record baru)
 - Dropdown kategori: hanya aktif, fallback ke semua jika tidak ada
 - Metode pembayaran: dari model MetodePembayaran (shared dengan POS)
 - Upload bukti (foto/PDF) untuk lampiran
==========================================================================
"""

from django import forms
from apps.biaya.models import KategoriBiaya, TransaksiBiaya
from apps.pos.models import MetodePembayaran
from datetime import date


class KategoriBiayaForm(forms.ModelForm):
    """Form CRUD Kategori Biaya."""
    class Meta:
        """Konfigurasi metadata model untuk Django."""
        model = KategoriBiaya
        fields = ['nama', 'deskripsi', 'aktif']
        widgets = {
            'nama': forms.TextInput(attrs={'class': 'form-control'}),
            'deskripsi': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'aktif': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class TransaksiBiayaForm(forms.ModelForm):
    """
    Form catat pengeluaran biaya.
    
    Fitur khusus:
    - Default tanggal = hari ini (hanya untuk record baru)
    - Kategori dropdown: prioritas aktif, fallback ke semua
    - Metode pembayaran: shared model dari apps.pos (MetodePembayaran)
    - Bukti: upload file (foto/PDF) sebagai lampiran
    """
    class Meta:
        """Konfigurasi metadata model untuk Django."""
        model = TransaksiBiaya
        fields = ['tanggal', 'kategori', 'jumlah', 'metode_pembayaran', 'deskripsi', 'bukti']
        widgets = {
            'tanggal': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'kategori': forms.Select(attrs={'class': 'form-select'}),
            'jumlah': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'metode_pembayaran': forms.Select(attrs={'class': 'form-select'}),
            'deskripsi': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'bukti': forms.FileInput(attrs={'class': 'form-control'}),
        }
        labels = {
            'tanggal': 'Tanggal Transaksi',
            'kategori': 'Kategori Biaya',
            'jumlah': 'Jumlah (Rp)',
            'metode_pembayaran': 'Metode Pembayaran',
            'deskripsi': 'Deskripsi/Keterangan',
            'bukti': 'Upload Bukti (Foto/PDF)',
        }
    
    def __init__(self, *args, **kwargs):
        """Inisialisasi form — konfigurasi field dan widget."""
        super().__init__(*args, **kwargs)
        # Dropdown kategori: prioritas aktif, fallback ke semua jika kosong
        active_kategori = KategoriBiaya.objects.filter(aktif=True)
        if active_kategori.exists():
            self.fields['kategori'].queryset = active_kategori
        else:
            self.fields['kategori'].queryset = KategoriBiaya.objects.all()
        self.fields['kategori'].empty_label = 'Pilih Kategori Biaya'
        
        # Metode pembayaran hanya yang aktif
        self.fields['metode_pembayaran'].queryset = MetodePembayaran.objects.filter(aktif=True)
        self.fields['metode_pembayaran'].empty_label = 'Pilih Metode Pembayaran (Opsional)'
        
        # Default tanggal ke hari ini untuk record baru
        if not self.instance.pk:
            self.fields['tanggal'].initial = date.today()
