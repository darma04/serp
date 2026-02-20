"""
==========================================================================
 PRODUK FORMS - Form Django untuk Produk
==========================================================================
 File ini berisi ProdukForm — form untuk menambah dan mengedit produk.

 Apa itu ModelForm?
 - Form yang otomatis di-generate dari Model Django
 - Field form = field model, validasi otomatis
 - form.save() langsung menyimpan ke database

 Kustomisasi di form ini:
 - widgets: Atribut HTML untuk setiap field (class CSS, placeholder, ID)
 - __init__: Override field properties (required, label)

 Koneksi:
 - apps/produk/models.py → Produk model
 - apps/produk/views.py → ProdukCreateView, ProdukUpdateView
 - templates/produk/produk_form.html → Render form ini
==========================================================================
"""

from django import forms                                    # Django forms framework
from apps.produk.models import Produk, Kategori, Satuan, Gudang  # Model terkait


class ProdukForm(forms.ModelForm):
    """
    Form untuk menambah dan mengedit produk.
    Menggunakan ModelForm → field otomatis dari model Produk.

    Widgets:
    - TextInput → Input teks biasa (SKU, nama, barcode)
    - Select → Dropdown pilihan (kategori, satuan, cabang)
    - NumberInput → Input angka (harga beli, harga jual)
    - Textarea → Input teks panjang (deskripsi)
    - FileInput → Upload file (gambar)
    - CheckboxInput → Checkbox (aktif/tidak)
    """

    class Meta:
        """Konfigurasi form Produk — field dan widget termasuk Select2 dropdown."""
        model = Produk  # Form berdasarkan model Produk
        # Field yang ditampilkan di form (urutan sesuai tampilan)
        fields = ['sku', 'barcode', 'nama', 'kategori', 'satuan', 'cabang',
                  'harga_beli', 'harga_jual', 'deskripsi', 'gambar', 'aktif']

        # Kustomisasi widget HTML untuk setiap field
        widgets = {
            'sku': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'SKU (Auto-generated jika kosong)',
                'id': 'productSKU'
            }),
            'barcode': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Barcode (Opsional)',
                'id': 'productBarcode'
            }),
            'nama': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nama Produk',
                'id': 'productName',
                'required': True
            }),
            'kategori': forms.Select(attrs={
                'class': 'select2 form-select form-select-lg',  # Select2 dropdown
                'id': 'productCategory',
                'data-allow-clear': 'true'  # Select2: bisa clear pilihan
            }),
            'satuan': forms.Select(attrs={
                'class': 'select2 form-select form-select-lg',
                'id': 'productUnit',
                'data-allow-clear': 'true'
            }),
            'cabang': forms.Select(attrs={
                'class': 'select2 form-select form-select-lg',
                'id': 'productCabang',
                'data-allow-clear': 'true'
            }),
            'harga_beli': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': '0',
                'id': 'harga_beli',
                'min': '0',
                'step': '0.01'  # Bisa input desimal
            }),
            'harga_jual': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': '0',
                'id': 'harga_jual',
                'min': '0',
                'step': '0.01'
            }),
            'deskripsi': forms.Textarea(attrs={
                'class': 'form-control h-px-100',
                'placeholder': 'Deskripsi produk...',
                'id': 'deskripsi',
                'rows': 4
            }),
            'gambar': forms.FileInput(attrs={
                'class': 'form-control',
                'id': 'formFile',
                'accept': 'image/*'  # Hanya terima file gambar
            }),
            'aktif': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
                'id': 'productActive'
            })
        }

    def __init__(self, *args, **kwargs):
        """
        Override konstruktor untuk mengatur field properties.

        Di sini kita:
        - Set field opsional (required=False)
        - Set label dalam Bahasa Indonesia
        """
        super().__init__(*args, **kwargs)

        # Field yang TIDAK wajib diisi
        self.fields['sku'].required = False       # Auto-generate jika kosong
        self.fields['barcode'].required = False
        self.fields['deskripsi'].required = False
        self.fields['gambar'].required = False
        self.fields['cabang'].required = False

        # Label dalam Bahasa Indonesia
        self.fields['sku'].label = 'SKU'
        self.fields['barcode'].label = 'Barcode'
        self.fields['nama'].label = 'Nama Produk'
        self.fields['kategori'].label = 'Kategori'
        self.fields['satuan'].label = 'Satuan'
        self.fields['cabang'].label = 'Cabang'
        self.fields['harga_beli'].label = 'Harga Beli'
        self.fields['harga_jual'].label = 'Harga Jual'
        self.fields['deskripsi'].label = 'Deskripsi'
        self.fields['gambar'].label = 'Gambar Produk'
        self.fields['aktif'].label = 'Produk Aktif'
