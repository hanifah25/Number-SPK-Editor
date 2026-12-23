# ============================================================
# SPK NUMBER EDITOR
# Koreksi teks pada foto dan simpan hasil langsung ke server
# Output: JPG | Tanpa Excel dan ZIP
# ============================================================

import os
from datetime import datetime

import cv2
import gradio as gr
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


# ============================================================
# 1. PENGATURAN FOLDER DAN FONT
# ============================================================

OUTPUT_DIR = os.environ.get("SPK_OUTPUT_DIR", "/tmp/hasil_koreksi_spk")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Font pengganti dirender dengan OpenCV Hershey; tidak perlu file .ttf.


# ============================================================
# 2. MEMBERSIHKAN FILE EXCEL DAN ZIP LAMA
# ============================================================

def clean_old_files():
    for root, _, filenames in os.walk(OUTPUT_DIR):
        for filename in filenames:
            ext = os.path.splitext(filename)[1].lower()
            if ext in (".xlsx", ".xls", ".zip"):
                filepath = os.path.join(root, filename)
                try:
                    os.remove(filepath)
                except OSError as exc:
                    print(f"Gagal menghapus {filepath}: {exc}")


# ============================================================
# 3. MEMBACA FOTO
# ============================================================

def get_file_path(file_item):
    """Mendukung format file Gradio berupa string, dict, atau objek."""
    if isinstance(file_item, dict):
        return file_item.get("path") or file_item.get("name")
    if hasattr(file_item, "path"):
        return file_item.path
    return str(file_item)


def load_image(path):
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"Foto tidak ditemukan: {path}")

    with Image.open(path) as img:
        return ImageOps.exif_transpose(img).convert("RGB")


# ============================================================
# 4. MENGHITUNG AREA KOREKSI (ROI)
# ============================================================

def get_roi(image, x, y, w, h):
    width, height = image.size

    x1 = int(width * x / 100)
    y1 = int(height * y / 100)
    x2 = int(width * min(x + w, 100) / 100)
    y2 = int(height * min(y + h, 100) / 100)

    return x1, y1, x2, y2


# ============================================================
# 5. MEMILIH FONT DAN UKURAN OTOMATIS
# ============================================================

def get_opencv_text_settings(text, max_width, max_height):
    """
    Menghitung skala font OpenCV berdasarkan tinggi ROI.
    Tidak membutuhkan file font eksternal sehingga tidak gagal
    pada environment Colab yang tidak memiliki Liberation/DejaVu.
    """
    font_face = cv2.FONT_HERSHEY_SIMPLEX
    thickness = max(1, int(round(max_height * 0.055)))
    target_height = max(6, int(max_height * 0.88))

    # Skala awal berdasarkan tinggi huruf aktual dari OpenCV.
    (base_w, base_h), baseline = cv2.getTextSize(
        text, font_face, 1.0, thickness
    )
    if base_h <= 0:
        raise ValueError("Tidak dapat menghitung ukuran teks.")

    scale = target_height / base_h
    (text_w, text_h), baseline = cv2.getTextSize(
        text, font_face, scale, thickness
    )

    # Jika tulisan lebih lebar dari kotak, padatkan secara horizontal
    # melalui kanvas teks, bukan mengecilkan tinggi font.
    return font_face, scale, thickness, text_w, text_h, baseline


# ============================================================
# 6. PREVIEW AREA KOREKSI
# ============================================================

def preview_region(files, x, y, w, h):
    if not files:
        return None, "Upload foto terlebih dahulu."

    try:
        path = get_file_path(files[0])
        img = load_image(path)

        x1, y1, x2, y2 = get_roi(img, x, y, w, h)

        if x2 <= x1 or y2 <= y1:
            return img, "Area koreksi tidak valid."

        draw = ImageDraw.Draw(img)
        draw.rectangle(
            (x1, y1, x2, y2),
            outline="red",
            width=max(2, img.width // 500),
        )

        return img, (
            "Kotak merah adalah area penulisan. Teks baru akan dibuat setinggi "
            "kotak dan disesuaikan lebarnya agar memenuhi area tersebut. "
            "Atur kotak tepat mengelilingi tulisan lama."
        )

    except Exception as exc:
        return None, f"Preview gagal: {exc}"


# ============================================================
# 7. PROSES KOREKSI TEKS
# ============================================================

def correct_spk(
    image,
    new_spk,
    x,
    y,
    w,
    h,
    threshold=170,
    add_label=True,
):
    image = image.copy().convert("RGB")

    x1, y1, x2, y2 = get_roi(image, x, y, w, h)

    if x2 - x1 < 10 or y2 - y1 < 10:
        raise ValueError("Area koreksi terlalu kecil atau tidak valid.")

    # Ambil area yang akan dibersihkan.
    roi = np.array(image.crop((x1, y1, x2, y2)))

    # Deteksi piksel terang pada tulisan lama.
    gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
    mask = np.where(gray > int(threshold), 255, 0).astype(np.uint8)

    # Perluas mask sedikit agar sisa tepi huruf ikut dibersihkan.
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.dilate(mask, kernel, iterations=1)

    # Bersihkan tulisan lama menggunakan inpainting.
    cleaned = cv2.inpaint(roi, mask, 3, cv2.INPAINT_TELEA)
    image.paste(Image.fromarray(cleaned), (x1, y1))

    # --------------------------------------------------------
    # TULIS TEKS BARU: PUTIH DAN MENGIKUTI UKURAN KOTAK MERAH
    # --------------------------------------------------------

    roi_width = x2 - x1
    roi_height = y2 - y1

    font_face, font_scale, thickness, text_w, text_h, baseline = (
        get_opencv_text_settings(new_spk, roi_width, roi_height)
    )

    # Buat layer teks dengan tinggi yang dihitung dari tinggi ROI.
    # OpenCV Hershey font tersedia bersama cv2 dan tidak memerlukan
    # file .ttf di server/Google Colab.
    margin = max(2, int(roi_height * 0.04))
    layer_height = max(1, text_h + baseline + margin * 2)
    layer_width = max(1, text_w + margin * 2)

    text_layer = np.zeros((layer_height, layer_width), dtype=np.uint8)

    origin = (margin, margin + text_h)
    cv2.putText(
        text_layer,
        new_spk,
        origin,
        font_face,
        font_scale,
        255,
        thickness,
        cv2.LINE_AA,
    )

    # Crop ketat mengikuti piksel tulisan.
    nonzero = cv2.findNonZero(text_layer)
    if nonzero is None:
        raise ValueError("Teks pengganti tidak dapat dirender.")
    bx, by, bw, bh = cv2.boundingRect(nonzero)
    text_layer = text_layer[by:by + bh, bx:bx + bw]

    # Target area di dalam kotak merah. Tinggi dibuat hampir penuh
    # agar huruf pas dengan tinggi ROI. Lebar mengikuti panjang teks.
    target_height = max(1, int(roi_height * 0.88))
    target_width = max(1, int(roi_width * 0.98))

    # Jaga tinggi huruf sesuai kotak; jika teks terlalu panjang,
    # skala horizontal saja supaya tidak keluar dari kotak merah.
    resized_width = max(
        1,
        min(
            target_width,
            int(text_layer.shape[1] * target_height / text_layer.shape[0]),
        ),
    )
    resized_text = cv2.resize(
        text_layer,
        (resized_width, target_height),
        interpolation=cv2.INTER_AREA if target_height < text_layer.shape[0]
        else cv2.INTER_CUBIC,
    )

    # Posisi tengah horizontal dan vertikal dalam kotak merah.
    paste_x = x1 + (roi_width - resized_width) // 2
    paste_y = y1 + (roi_height - target_height) // 2

    # Terapkan bayangan tipis dan tulisan putih memakai mask antialias.
    image_array = np.array(image).copy()

    y_end = min(image_array.shape[0], paste_y + target_height)
    x_end = min(image_array.shape[1], paste_x + resized_width)
    mask = resized_text[:y_end - paste_y, :x_end - paste_x]

    # Bayangan tipis untuk keterbacaan.
    shadow_y1 = min(image_array.shape[0], paste_y + 1)
    shadow_x1 = min(image_array.shape[1], paste_x + 1)
    shadow_mask = resized_text[
        :max(0, min(target_height, image_array.shape[0] - shadow_y1)),
        :max(0, min(resized_width, image_array.shape[1] - shadow_x1)),
    ]
    if shadow_mask.size:
        alpha_shadow = (shadow_mask.astype(np.float32) / 255.0 * 0.35)[..., None]
        shadow_region = image_array[
            shadow_y1:shadow_y1 + shadow_mask.shape[0],
            shadow_x1:shadow_x1 + shadow_mask.shape[1],
        ]
        image_array[
            shadow_y1:shadow_y1 + shadow_mask.shape[0],
            shadow_x1:shadow_x1 + shadow_mask.shape[1],
        ] = (
            shadow_region * (1.0 - alpha_shadow)
        ).astype(np.uint8)

    if mask.size:
        alpha = (mask.astype(np.float32) / 255.0)[..., None]
        target_region = image_array[
            paste_y:paste_y + mask.shape[0],
            paste_x:paste_x + mask.shape[1],
        ]
        white = np.full_like(target_region, 255)
        image_array[
            paste_y:paste_y + mask.shape[0],
            paste_x:paste_x + mask.shape[1],
        ] = (
            target_region * (1.0 - alpha) + white * alpha
        ).clip(0, 255).astype(np.uint8)

    image = Image.fromarray(image_array)
    draw = ImageDraw.Draw(image)

    # --------------------------------------------------------
    # PENANDA KOREKSI (OPSIONAL)
    # --------------------------------------------------------

    if add_label:
        # Penanda memakai OpenCV agar tidak bergantung pada file font.
        label_array = np.array(image).copy()
        label_scale = max(0.3, image.width * 0.00045)
        label_thickness = max(1, int(round(label_scale * 2)))
        label_y = min(y2 + max(12, int(image.height * 0.018)), image.height - 5)

        cv2.putText(
            label_array,
            "KOREKSI SPK",
            (x1, label_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            label_scale,
            (0, 0, 0),
            label_thickness + 2,
            cv2.LINE_AA,
        )
        cv2.putText(
            label_array,
            "KOREKSI SPK",
            (x1, label_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            label_scale,
            (0, 220, 255),
            label_thickness,
            cv2.LINE_AA,
        )
        image = Image.fromarray(label_array)

    return image


# ============================================================
# 8. PROSES BANYAK FOTO DAN SIMPAN JPG
# ============================================================

def process_batch(
    files,
    new_spk,
    x,
    y,
    w,
    h,
    threshold,
    add_label,
):
    if not files:
        raise gr.Error("Silakan upload foto terlebih dahulu.")

    if not new_spk or not new_spk.strip():
        raise gr.Error("Teks atau nomor pengganti belum diisi.")

    new_spk = new_spk.strip()

    if any(char in new_spk for char in ("/", "\\", "\n", "\r")):
        raise gr.Error("Teks mengandung karakter yang tidak diizinkan.")

    clean_old_files()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_dir = os.path.join(OUTPUT_DIR, timestamp)
    os.makedirs(batch_dir, exist_ok=True)

    records = []
    result_files = []
    first_preview = None

    for index, file_item in enumerate(files):
        filename = f"Foto_{index + 1}"

        try:
            path = get_file_path(file_item)

            if not path or not os.path.isfile(path):
                raise FileNotFoundError("Lokasi file foto tidak ditemukan.")

            filename = os.path.basename(path)
            original = load_image(path)

            corrected = correct_spk(
                original,
                new_spk,
                x,
                y,
                w,
                h,
                threshold,
                add_label,
            )

            base_name = os.path.splitext(filename)[0]
            output_name = f"{base_name}_KOREKSI.jpg"
            output_path = os.path.join(batch_dir, output_name)

            if os.path.exists(output_path):
                output_name = f"{base_name}_KOREKSI_{index + 1}.jpg"
                output_path = os.path.join(batch_dir, output_name)

            corrected.save(
                output_path,
                format="JPEG",
                quality=95,
                optimize=True,
            )

            if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
                raise IOError("File JPG gagal disimpan atau kosong.")

            result_files.append(output_path)

            if first_preview is None:
                first_preview = corrected

            records.append({
                "Nama File": filename,
                "File Hasil": output_name,
                "Status": "BERHASIL",
                "Keterangan": "JPG berhasil disimpan.",
            })

        except Exception as exc:
            records.append({
                "Nama File": filename,
                "File Hasil": "-",
                "Status": "GAGAL",
                "Keterangan": str(exc),
            })
            print(f"ERROR FOTO {filename}: {repr(exc)}")

    success = len(result_files)
    failed = len(records) - success

    detail = "\n\n".join(
        f"{item['Nama File']}\n"
        f"Status: {item['Status']}\n"
        f"Keterangan: {item['Keterangan']}"
        for item in records
    )

    status_text = (
        "PROSES SELESAI!\n\n"
        f"Total foto: {len(records)}\n"
        f"Berhasil: {success}\n"
        f"Gagal: {failed}\n"
        f"Teks pengganti: {new_spk}\n\n"
        "FORMAT PENYIMPANAN: JPG\n"
        f"LOKASI SERVER:\n{batch_dir}\n\n"
        f"DETAIL PROSES:\n{detail}"
    )

    gallery_files = [
        (path, os.path.basename(path))
        for path in result_files
    ]

    return (
        first_preview,
        gallery_files,
        result_files,
        status_text,
    )


# ============================================================
# 9. TAMPILAN APLIKASI GRADIO
# ============================================================

with gr.Blocks(
    title="SPK Number Editor",
    theme=gr.themes.Soft(),
) as app:

    gr.Markdown(
        """
        # SPK NUMBER EDITOR

        Upload foto, tentukan area tulisan yang akan diganti,
        masukkan teks baru, lalu proses koreksi.

        **FORMAT HASIL: JPG**

        - Foto asli tidak diubah.
        - Hasil koreksi tersimpan di server.
        - Tidak membuat file Excel atau ZIP.
        - Tinggi teks mengikuti tinggi kotak merah; lebar disesuaikan agar tetap berada di dalam kotak.
        """
    )

    with gr.Row():

        # ----------------------------------------------------
        # KOLOM PENGATURAN
        # ----------------------------------------------------

        with gr.Column():

            photos = gr.File(
                label="UPLOAD FOTO",
                file_count="multiple",
                file_types=[".jpg", ".jpeg", ".png"],
                type="filepath",
            )

            new_spk = gr.Textbox(
                label="TEKS / NOMOR PENGGANTI",
                placeholder="Contoh: WERINGIN 9)200 KE 5",
            )

            gr.Markdown("### PENGATURAN AREA TULISAN")

            x = gr.Slider(
                minimum=0,
                maximum=100,
                value=0,
                step=0.5,
                label="Posisi X (%)",
            )

            y = gr.Slider(
                minimum=0,
                maximum=100,
                value=75,
                step=0.5,
                label="Posisi Y (%)",
            )

            w = gr.Slider(
                minimum=1,
                maximum=100,
                value=40,
                step=0.5,
                label="Lebar Area (%)",
            )

            h = gr.Slider(
                minimum=1,
                maximum=30,
                value=8,
                step=0.5,
                label="Tinggi Area (%)",
            )

            threshold = gr.Slider(
                minimum=100,
                maximum=250,
                value=170,
                step=5,
                label="Sensitivitas Deteksi Tulisan",
            )

            add_label = gr.Checkbox(
                value=True,
                label="Tambahkan penanda KOREKSI SPK",
            )

            preview_btn = gr.Button("PREVIEW AREA TULISAN")

            process_btn = gr.Button(
                "PROSES DAN SIMPAN JPG",
                variant="primary",
            )

        # ----------------------------------------------------
        # KOLOM HASIL
        # ----------------------------------------------------

        with gr.Column():

            preview = gr.Image(
                label="PREVIEW FOTO / HASIL KOREKSI",
                type="pil",
            )

            preview_status = gr.Textbox(
                label="INFORMASI PREVIEW",
            )

            result_gallery = gr.Gallery(
                label="HASIL KOREKSI JPG",
                columns=2,
                height="auto",
                object_fit="contain",
            )

            download = gr.File(
                label="DOWNLOAD HASIL JPG",
                file_count="multiple",
                type="filepath",
            )

            status = gr.Textbox(
                label="STATUS PROSES",
                lines=15,
            )

    # --------------------------------------------------------
    # EVENT PREVIEW
    # --------------------------------------------------------

    preview_btn.click(
        fn=preview_region,
        inputs=[photos, x, y, w, h],
        outputs=[preview, preview_status],
    )

    # --------------------------------------------------------
    # EVENT PROSES KOREKSI
    # --------------------------------------------------------

    process_btn.click(
        fn=process_batch,
        inputs=[
            photos,
            new_spk,
            x,
            y,
            w,
            h,
            threshold,
            add_label,
        ],
        outputs=[
            preview,
            result_gallery,
            download,
            status,
        ],
    )


# ============================================================
# 10. JALANKAN APLIKASI
# ============================================================

clean_old_files()
app.launch(
    server_name="0.0.0.0",
    server_port=int(os.environ.get("PORT", "10000")),
    share=False,
)
