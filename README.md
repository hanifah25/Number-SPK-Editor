# SPK Number Editor

Aplikasi Python + Gradio untuk mengoreksi teks SPK pada foto dan menyimpan hasil sebagai JPG.

## Menjalankan secara lokal

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Buka alamat lokal yang ditampilkan di terminal.

## Deploy ke Render

1. Buat Web Service dari repository GitHub ini.
2. Runtime: Python 3.
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python app.py`
5. Pilih instance untuk pengujian.

Aplikasi membaca port dari environment variable `PORT` yang disediakan Render. Hasil disimpan sementara pada `/tmp/hasil_koreksi_spk`; penyimpanan lokal server gratis tidak permanen.

## Fitur

- Upload beberapa foto JPG/JPEG/PNG.
- Pengaturan ROI X/Y, lebar, dan tinggi.
- Sensitivitas deteksi tulisan.
- Pembersihan area menggunakan OpenCV inpainting.
- Teks pengganti putih dan opsional label KOREKSI SPK.
- Preview, galeri, dan unduhan JPG.
- Foto asli tidak ditimpa.

## Catatan

Gunakan ROI yang hanya mencakup tulisan yang memang berwenang dikoreksi. Periksa preview dan hasil akhir sebelum digunakan. Jangan unggah foto sensitif ke layanan hosting publik tanpa memahami kebijakan penyimpanan dan aksesnya.
