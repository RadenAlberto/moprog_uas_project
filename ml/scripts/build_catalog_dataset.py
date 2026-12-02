#!/usr/bin/env python3
"""Membuat dataset warna dari KATALOG produk UNIQLO PLUS sendiri.

Membaca assets/data/products.json (data nyata toko Anda) dan menulis
ml/data/raw/katalog_styles.csv dengan kolom yang sama seperti
"Fashion Product Images Dataset" (id, gender, masterCategory, baseColour, usage, ...),
sehingga langsung bisa dipakai tombol "Latih ulang model" di panel admin.

  python scripts/build_catalog_dataset.py
Catatan: ini menggambarkan warna yang DIJUAL toko, bukan selera pembeli.
Selera pembeli datang dari umpan balik pengguna (tombol Cocok/Kurang cocok)."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'assets' / 'data' / 'products.json'
OUT = ROOT / 'ml' / 'data' / 'raw' / 'katalog_styles.csv'

# Nama warna katalog (Indonesia) -> nama warna dataset Kaggle (Inggris).
COLOR = {
    'hitam': 'Black', 'putih': 'White', 'putih gading': 'Off White', 'krem': 'Cream', 'natural': 'Beige',
    'abu-abu': 'Grey', 'abu-abu tua': 'Charcoal', 'abu-abu muda': 'Grey', 'biru': 'Blue', 'biru navy': 'Navy Blue',
    'biru muda': 'Blue', 'merah muda': 'Pink', 'merah': 'Red', 'merah anggur': 'Burgundy', 'cokelat': 'Brown',
    'cokelat tua': 'Brown', 'beige': 'Beige', 'khaki': 'Khaki', 'olive': 'Olive', 'hijau': 'Green',
    'hijau tua': 'Green', 'hijau muda': 'Lime Green', 'kuning': 'Yellow', 'oranye': 'Orange',
    'oranye tua': 'Orange', 'oranye muda': 'Orange', 'ungu': 'Purple', 'ungu muda': 'Lavender',
    'ungu tua': 'Purple', 'mustard': 'Mustard',
}
GENDER = {'Women': 'Women', 'Men': 'Men', 'Unisex': 'Unisex', 'Kids': 'Boys', 'Baby': 'Girls'}
MASTER = {'Accessories': 'Accessories'}  # kategori lain = Apparel


def main():
    products = json.loads(SRC.read_text(encoding='utf8'))
    products = products if isinstance(products, list) else products.get('products', [])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with OUT.open('w', newline='', encoding='utf8') as fh:
        w = csv.writer(fh)
        w.writerow(['id', 'gender', 'masterCategory', 'subCategory', 'articleType', 'baseColour',
                    'season', 'year', 'usage', 'productDisplayName'])
        for p in products:
            for name in p.get('color_names') or []:
                base = COLOR.get(str(name).strip().lower())
                if not base:  # "Warna Lain 91" dst. tidak punya nama warna jelas
                    continue
                n += 1
                w.writerow([f"{p['id']}-{n}", GENDER.get(p.get('audience'), 'Unisex'),
                            MASTER.get(p.get('category'), 'Apparel'), p.get('category', ''),
                            p.get('category', ''), base, 'All', 2026, 'Casual', p.get('name', '')])
    print(f'{n} baris ditulis ke {OUT}')


if __name__ == '__main__':
    main()
