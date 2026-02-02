from flask import Flask, request, render_template_string, send_file
import pandas as pd
import os
import io
import matplotlib.pyplot as plt
import base64

app = Flask(__name__)
UPLOAD_FOLDER = '/tmp'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {'xlsx'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def standardize_data(df):
    # Ketentuan standarisasi (sama seperti sebelumnya)
    df = df.applymap(lambda x: x.strip() if isinstance(x, str) else x)
    df.columns = [col.upper().replace(' ', '_') for col in df.columns]
    df = df.infer_objects()
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = pd.to_datetime(df[col]).dt.strftime('%Y-%m-%d')
    df.fillna(value={'object': 'N/A'}, inplace=True)  # Koreksi: fillna lebih fleksibel
    numeric_cols = df.select_dtypes(include=['float', 'int']).columns
    df[numeric_cols] = df[numeric_cols].fillna(0)
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].str.lower()
    df = df.drop_duplicates()
    return df

def generate_visualizations(df):
    visualizations = []
    for col in df.columns:
        buf = io.BytesIO()
        if pd.api.types.is_numeric_dtype(df[col]):
            # Histogram untuk numerik
            plt.figure(figsize=(6, 4))
            df[col].hist(bins=20)
            plt.title(f'Histogram untuk {col}')
            plt.xlabel(col)
            plt.ylabel('Frekuensi')
            plt.tight_layout()
            plt.savefig(buf, format='png')
            plt.close()
            buf.seek(0)
            img_base64 = base64.b64encode(buf.read()).decode('utf-8')
            visualizations.append((col, img_base64))
        elif pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            # Pie chart untuk kategorikal (top 10)
            value_counts = df[col].value_counts().head(10)
            if len(value_counts) > 1:  # Minimal 2 kategori
                plt.figure(figsize=(6, 4))
                value_counts.plot.pie(autopct='%1.1f%%')
                plt.title(f'Pie Chart untuk {col} (Top 10)')
                plt.ylabel('')
                plt.tight_layout()
                plt.savefig(buf, format='png')
                plt.close()
                buf.seek(0)
                img_base64 = base64.b64encode(buf.read()).decode('utf-8')
                visualizations.append((col, img_base64))
        elif pd.api.types.is_datetime64_any_dtype(df[col]):
            # Line chart untuk tanggal (count per date)
            df['temp_date'] = pd.to_datetime(df[col], errors='coerce')
            count_per_date = df['temp_date'].value_counts().sort_index()
            plt.figure(figsize=(6, 4))
            count_per_date.plot.line()
            plt.title(f'Line Chart Count per Tanggal untuk {col}')
            plt.xlabel('Tanggal')
            plt.ylabel('Count')
            plt.tight_layout()
            plt.savefig(buf, format='png')
            plt.close()
            buf.seek(0)
            img_base64 = base64.b64encode(buf.read()).decode('utf-8')
            visualizations.append((col, img_base64))
            df.drop('temp_date', axis=1, inplace=True)
    return visualizations[:5]  # Batasi max 5 visualisasi

@app.route('/', methods=['GET', 'POST'])
def upload_file():
    if request.method == 'POST':
        if 'file' not in request.files:
            return 'No file part'
        file = request.files['file']
        if file.filename == '':
            return 'No selected file'
        if file and allowed_file(file.filename):
            filename = 'upload.xlsx'
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            try:
                df = pd.read_excel(filepath)
                df_standardized = standardize_data(df)
                
                # Generate HTML table
                table_html = df_standardized.to_html(classes='table table-striped', index=False)
                
                # Ketentuan standarisasi
                standards = [
                    "Membersihkan whitespace ekstra pada nilai string.",
                    "Mengubah nama kolom menjadi uppercase dan spasi diganti underscore.",
                    "Konversi tipe data: Tanggal ke YYYY-MM-DD, numerik infer otomatis.",
                    "Isi missing values: N/A untuk string, 0 untuk numerik.",
                    "Ubah semua string ke lowercase.",
                    "Hapus baris duplikat."
                ]
                
                # Generate visualisasi
                vis_list = generate_visualizations(df_standardized)
                
                # Simpan file hasil untuk download
                output = io.BytesIO()
                df_standardized.to_excel(output, index=False)
                output.seek(0)
                
                # Simpan output di app untuk download (hack sederhana; gunakan session untuk produksi)
                app.output = output
                
                os.remove(filepath)  # Hapus temp file
                
                return render_template_string('''
                    <html>
                    <head><title>Hasil Standarisasi</title>
                    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@4.6.0/dist/css/bootstrap.min.css">
                    <style>.vis-gallery { display: flex; flex-wrap: wrap; justify-content: center; }</style>
                    </head>
                    <body>
                    <div class="container">
                        <h1>Hasil Standarisasi Data</h1>
                        <h3>Ketentuan Standarisasi yang Diterapkan:</h3>
                        <ul>
                            {% for std in standards %}
                            <li>{{ std }}</li>
                            {% endfor %}
                        </ul>
                        <h3>Data Terstandarisasi:</h3>
                        {{ table_html | safe }}
                        <h3>Visualisasi Data:</h3>
                        {% if vis_list %}
                        <div class="vis-gallery">
                            {% for col, img in vis_list %}
                            <div style="margin: 10px; text-align: center;">
                                <img src="data:image/png;base64,{{ img }}" alt="Visualisasi {{ col }}" style="max-width: 400px;">
                                <p>Visualisasi untuk {{ col }}</p>
                            </div>
                            {% endfor %}
                        </div>
                        {% else %}
                        <p>Tidak ada data yang cocok untuk visualisasi otomatis.</p>
                        {% endif %}
                        <a href="/download" class="btn btn-primary">Unduh Hasil (.xlsx)</a>
                    </div>
                    </body>
                    </html>
                ''', standards=standards, table_html=table_html, vis_list=vis_list)
            
            except Exception as e:
                return f'Error: {str(e)}'
    
    return '''
    <html>
    <head><title>Upload Excel</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@4.6.0/dist/css/bootstrap.min.css">
    </head>
    <body>
    <div class="container">
        <h1>Website Standarisasi Data Excel</h1>
        <p>Upload file Excel mentah Anda untuk distandarisasi dan visualisasi.</p>
        <form method="post" enctype="multipart/form-data">
            <input type="file" name="file" accept=".xlsx">
            <button type="submit" class="btn btn-primary">Upload & Standarisasi</button>
        </form>
    </div>
    </body>
    </html>
    '''

@app.route('/download')
def download_file():
    if hasattr(app, 'output'):
        app.output.seek(0)
        return send_file(app.output, as_attachment=True, download_name='standardized.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    return 'No file to download'

if __name__ == '__main__':
    # app.run(debug=True)          # comment baris ini
    # Ganti dengan:
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)