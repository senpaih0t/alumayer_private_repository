from flask import Flask, render_template, request, redirect, url_for, send_from_directory, session, flash, jsonify
import os
import sqlite3
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import shutil
from functools import wraps

app = Flask(__name__)
app.secret_key = "supersecretkey"
UPLOAD_FOLDER = "uploads"
DB_PATH = "database.db"
ADMIN_PASSWORD = "Abhi@8314"

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['DB_PATH'] = DB_PATH
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'zip', 'rar', '7z', 'mp4', 'mp3'}

# ============ HELPER FUNCTIONS ============

def get_items(folder_path=None):
    """Get items from database - for root or specific folder"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        if folder_path and folder_path != '/' and folder_path != '' and folder_path != 'root':
            c.execute("SELECT * FROM items WHERE folder_path = ? ORDER BY CASE WHEN type='folder' THEN 0 ELSE 1 END, date DESC", ('/' + folder_path,))
        else:
            # Get root items (folder_path = '/')
            c.execute("SELECT * FROM items WHERE folder_path = '/' ORDER BY CASE WHEN type='folder' THEN 0 ELSE 1 END, date DESC")
        items = c.fetchall()
        conn.close()
        return items
    except Exception as e:
        print(f"Error in get_items: {e}")
        return []

def get_all_items():
    """Get ALL items from database for dashboard"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM items ORDER BY CASE WHEN type='folder' THEN 0 ELSE 1 END, date DESC")
        items = c.fetchall()
        conn.close()
        return items
    except Exception as e:
        print(f"Error in get_all_items: {e}")
        return []

def get_storage():
    """Calculate total storage used in MB"""
    total = 0
    if os.path.exists(UPLOAD_FOLDER):
        for root, dirs, files in os.walk(UPLOAD_FOLDER):
            for file in files:
                file_path = os.path.join(root, file)
                total += os.path.getsize(file_path)
    return round(total / (1024 * 1024), 2)

def get_starred_count():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM items WHERE star = 1")
        count = c.fetchone()[0]
        conn.close()
        return count
    except:
        return 0

def get_recent_items(limit=10):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM items ORDER BY date DESC LIMIT ?", (limit,))
        items = c.fetchall()
        conn.close()
        return items
    except:
        return []

def get_weekly_activity():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        today = datetime.now()
        week_data = []
        labels = []
        for i in range(6, -1, -1):
            date = (today - timedelta(days=i)).strftime("%Y-%m-%d")
            labels.append(date[5:])
            c.execute("SELECT COUNT(*) FROM items WHERE date LIKE ?", (f"{date}%",))
            count = c.fetchone()[0]
            week_data.append(count)
        conn.close()
        return labels, week_data
    except:
        return ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], [0, 0, 0, 0, 0, 0, 0]

def get_file_type_stats():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM items WHERE filename LIKE '%.pdf' OR filename LIKE '%.PDF'")
        pdf_count = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM items WHERE filename LIKE '%.doc%' OR filename LIKE '%.txt%' OR filename LIKE '%.md%'")
        doc_count = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM items WHERE filename LIKE '%.jpg%' OR filename LIKE '%.jpeg%' OR filename LIKE '%.png%' OR filename LIKE '%.gif%'")
        image_count = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM items WHERE filename NOT LIKE '%.pdf%' AND filename NOT LIKE '%.doc%' AND filename NOT LIKE '%.txt%' AND filename NOT LIKE '%.jpg%' AND filename NOT LIKE '%.jpeg%' AND filename NOT LIKE '%.png%'")
        other_count = c.fetchone()[0]
        conn.close()
        return {'pdf': pdf_count, 'documents': doc_count, 'image': image_count, 'others': other_count}
    except:
        return {'pdf': 0, 'documents': 0, 'image': 0, 'others': 0}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def init_db():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                filename TEXT,
                date TEXT,
                star INTEGER DEFAULT 0,
                type TEXT,
                size INTEGER DEFAULT 0,
                folder_path TEXT DEFAULT '/'
            )
        """)
        conn.commit()
        conn.close()
        print("✅ Database initialized!")
    except Exception as e:
        print(f"❌ Database error: {e}")

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin"):
            flash("Admin login required", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

init_db()

# ============ ROUTES ============

@app.route("/")
def index():
    admin = session.get("admin", False)
    items = get_items()  # This gets ONLY root items (folder_path = '/')
    storage = get_storage()
    print(f"🏠 Index page: {len(items)} root items")
    return render_template("index.html", items=items, storage=storage, admin=admin)

@app.route("/folder/<path:folder_path>")
def view_folder(folder_path):
    admin = session.get("admin", False)
    folder_full = os.path.join(UPLOAD_FOLDER, folder_path)
    
    if not os.path.exists(folder_full):
        flash("Folder not found", "error")
        return redirect(url_for("index"))
    
    items = get_items(folder_path)
    print(f"📁 Folder '{folder_path}': {len(items)} items")
    
    return render_template("folder.html", folder=folder_path, items=items, admin=admin)

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin"] = True
            flash("Login successful!", "success")
            return redirect(url_for("index"))
        else:
            error = "Invalid password"
    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.pop("admin", None)
    flash("Logged out successfully", "success")
    return redirect(url_for("index"))

@app.route("/dashboard")
@admin_required
def dashboard():
    items = get_all_items()
    
    total_files = sum(1 for item in items if item[5] == 'file')
    total_folders = sum(1 for item in items if item[5] == 'folder')
    starred_count = sum(1 for item in items if item[4] == 1)
    
    recent_items = get_recent_items(10)
    storage = get_storage()
    week_labels, week_data = get_weekly_activity()
    file_types = get_file_type_stats()
    
    storage_limit = 5 * 1024
    storage_percent = (storage / storage_limit) * 100 if storage_limit > 0 else 0
    
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        last_month = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        c.execute("SELECT COUNT(*) FROM items WHERE date < ?", (last_month,))
        old_count = c.fetchone()[0]
        monthly_change = ((len(items) - old_count) / max(old_count, 1)) * 100
        conn.close()
    except:
        monthly_change = 0
    
    print(f"📊 Dashboard: {len(items)} total, {total_files} files, {total_folders} folders")
    
    return render_template("dashboard.html",
                         total_files=total_files,
                         total_folders=total_folders,
                         starred_files=starred_count,
                         recent_items=recent_items,
                         storage_used=storage,
                         storage_limit=storage_limit,
                         storage_percent=round(storage_percent, 1),
                         week_labels=week_labels,
                         week_data=week_data,
                         pdf_count=file_types['pdf'],
                         doc_count=file_types['documents'],
                         image_count=file_types['image'],
                         other_count=file_types['others'],
                         monthly_change=round(monthly_change, 1))

@app.route("/upload", methods=["POST"])
@admin_required
def upload():
    file_count = 0
    
    if 'files' not in request.files:
        flash("No files selected", "error")
        return redirect(request.referrer or url_for("index"))
    
    uploaded_files = request.files.getlist("files")
    
    for file in uploaded_files:
        if file and file.filename:
            if not allowed_file(file.filename):
                flash(f"File type not allowed: {file.filename}", "error")
                continue
            
            filename = secure_filename(file.filename)
            if not filename:
                continue
            
            # Always upload to root directory
            save_path = os.path.join(UPLOAD_FOLDER, filename)
            
            # Handle duplicates
            counter = 1
            original = filename
            while os.path.exists(save_path):
                name, ext = os.path.splitext(original)
                filename = f"{name}_{counter}{ext}"
                save_path = os.path.join(UPLOAD_FOLDER, filename)
                counter += 1
            
            try:
                file.save(save_path)
                file_size = os.path.getsize(save_path)
                conn = sqlite3.connect(DB_PATH)
                c = conn.cursor()
                c.execute("""
                    INSERT INTO items (name, filename, date, type, size, star, folder_path) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (filename, filename, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "file", file_size, 0, '/'))
                conn.commit()
                conn.close()
                file_count += 1
                print(f"✅ Uploaded file to root: {filename}")
            except Exception as e:
                print(f"Error: {e}")
                if os.path.exists(save_path):
                    os.remove(save_path)
    
    if file_count > 0:
        flash(f"✅ Uploaded {file_count} file(s)", "success")
    return redirect(request.referrer or url_for("index"))

@app.route("/create-folder", methods=["POST"])
@admin_required
def create_folder():
    folder_name = request.form.get("folder_name", "").strip()
    
    if not folder_name:
        flash("Folder name cannot be empty", "error")
        return redirect(url_for("index"))
    
    safe_name = secure_filename(folder_name)
    if not safe_name:
        flash("Invalid folder name", "error")
        return redirect(url_for("index"))
    
    folder_path = os.path.join(UPLOAD_FOLDER, safe_name)
    
    if os.path.exists(folder_path):
        flash(f"Folder '{folder_name}' already exists", "error")
        return redirect(request.referrer or url_for("index"))
    
    try:
        os.makedirs(folder_path)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""
            INSERT INTO items (name, filename, date, type, size, star, folder_path) 
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (safe_name, safe_name + '/', datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "folder", 0, 0, '/'))
        conn.commit()
        conn.close()
        flash(f"Folder '{folder_name}' created", "success")
        print(f"✅ Created folder: {safe_name}")
    except Exception as e:
        flash(f"Error: {str(e)}", "error")
    
    return redirect(request.referrer or url_for("index"))

@app.route("/delete/<int:item_id>")
@admin_required
def delete(item_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT filename, type FROM items WHERE id=?", (item_id,))
        item = c.fetchone()
        
        if item:
            filename = item[0]
            item_type = item[1]
            
            if item_type == 'folder':
                folder_name = filename.rstrip('/')
                folder_path = os.path.join(UPLOAD_FOLDER, folder_name)
                
                if os.path.exists(folder_path):
                    shutil.rmtree(folder_path)
                    print(f"✅ Folder deleted: {folder_path}")
                
                search_path = folder_name + '/'
                c.execute("DELETE FROM items WHERE filename LIKE ?", (search_path + '%',))
                c.execute("DELETE FROM items WHERE id=?", (item_id,))
                
            else:
                file_path = os.path.join(UPLOAD_FOLDER, filename)
                if os.path.exists(file_path):
                    os.remove(file_path)
                    print(f"✅ File deleted: {file_path}")
                
                c.execute("DELETE FROM items WHERE id=?", (item_id,))
            
            conn.commit()
            flash("Deleted successfully", "success")
        else:
            flash("Item not found", "error")
        
        conn.close()
    except Exception as e:
        flash(f"Error deleting: {str(e)}", "error")
        print(f"❌ Delete error: {e}")
    
    return redirect(request.referrer or url_for("index"))

@app.route("/rename/<int:item_id>", methods=["GET", "POST"])
@admin_required
def rename(item_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT name, filename, type, folder_path FROM items WHERE id=?", (item_id,))
    item = c.fetchone()
    conn.close()
    
    if not item:
        flash("Item not found", "error")
        return redirect(url_for("index"))
    
    if request.method == "POST":
        new_name = request.form.get("new_name", "").strip()
        if not new_name:
            flash("Name cannot be empty", "error")
            return render_template("rename.html", old_name=item[0])
        
        new_filename = secure_filename(new_name)
        item_type = item[2]
        old_filename = item[1]
        
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        try:
            if item_type == 'folder':
                old_path = os.path.join(UPLOAD_FOLDER, old_filename.rstrip('/'))
                new_path = os.path.join(UPLOAD_FOLDER, new_filename)
                new_db_filename = new_filename + '/'
                c.execute("UPDATE items SET name=?, filename=? WHERE id=?", (new_name, new_db_filename, item_id))
                
                old_prefix = old_filename.rstrip('/') + '/'
                new_prefix = new_filename + '/'
                c.execute("UPDATE items SET filename = REPLACE(filename, ?, ?) WHERE filename LIKE ?", 
                         (old_prefix, new_prefix, old_prefix + '%'))
            else:
                old_path = os.path.join(UPLOAD_FOLDER, old_filename)
                new_path = os.path.join(UPLOAD_FOLDER, new_filename)
                c.execute("UPDATE items SET name=?, filename=? WHERE id=?", (new_name, new_filename, item_id))
            
            if os.path.exists(old_path):
                os.rename(old_path, new_path)
                conn.commit()
                flash("Renamed successfully", "success")
            else:
                flash("Item not found", "error")
        except Exception as e:
            flash(f"Error: {str(e)}", "error")
        
        conn.close()
        return redirect(url_for("index"))
    
    return render_template("rename.html", old_name=item[0])

@app.route("/star/<int:item_id>")
def star(item_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT star FROM items WHERE id=?", (item_id,))
        result = c.fetchone()
        if result:
            c.execute("UPDATE items SET star=? WHERE id=?", (0 if result[0] else 1, item_id))
            conn.commit()
        conn.close()
    except:
        pass
    return redirect(request.referrer or url_for("index"))

@app.route("/download/<path:filename>")
def download(filename):
    try:
        return send_from_directory(UPLOAD_FOLDER, filename, as_attachment=True)
    except Exception as e:
        flash(f"Error: {str(e)}", "error")
        return redirect(url_for("index"))

@app.route("/view/<path:filename>")
def view_file(filename):
    try:
        return send_from_directory(UPLOAD_FOLDER, filename)
    except Exception as e:
        flash(f"Error: {str(e)}", "error")
        return redirect(url_for("index"))

@app.route("/search")
def search():
    q = request.args.get("q", "")
    admin = session.get("admin", False)
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM items WHERE name LIKE ? ORDER BY date DESC", (f"%{q}%",))
        items = c.fetchall()
        conn.close()
    except:
        items = []
    return render_template("index.html", items=items, storage=get_storage(), admin=admin)

@app.route("/batch-delete")
@admin_required
def batch_delete():
    ids = request.args.get('ids', '')
    if not ids:
        flash("No items selected", "error")
        return redirect(url_for("index"))
    
    id_list = ids.split(',')
    success = 0
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    for item_id in id_list:
        try:
            c.execute("SELECT filename, type FROM items WHERE id=?", (item_id,))
            item = c.fetchone()
            if item:
                filename = item[0]
                item_type = item[1]
                
                if item_type == 'folder':
                    folder_name = filename.rstrip('/')
                    folder_path = os.path.join(UPLOAD_FOLDER, folder_name)
                    
                    if os.path.exists(folder_path):
                        shutil.rmtree(folder_path)
                    
                    search_path = folder_name + '/'
                    c.execute("DELETE FROM items WHERE filename LIKE ?", (search_path + '%',))
                    c.execute("DELETE FROM items WHERE id=?", (item_id,))
                    
                else:
                    file_path = os.path.join(UPLOAD_FOLDER, filename)
                    if os.path.exists(file_path):
                        os.remove(file_path)
                    c.execute("DELETE FROM items WHERE id=?", (item_id,))
                
                success += 1
        except Exception as e:
            print(f"Error deleting item {item_id}: {e}")
    
    conn.commit()
    conn.close()
    flash(f"Deleted {success} items", "success")
    return redirect(request.referrer or url_for("index"))

@app.route("/batch-move")
@admin_required
def batch_move():
    ids = request.args.get('ids', '')
    target = request.args.get('folder', '')
    
    if not ids:
        flash("No items selected", "error")
        return redirect(url_for("index"))
    
    id_list = ids.split(',')
    success = 0
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    for item_id in id_list:
        try:
            c.execute("SELECT filename, name, type, folder_path FROM items WHERE id=?", (item_id,))
            item = c.fetchone()
            if item:
                old_filename = item[0]
                item_type = item[2]
                
                if item_type == 'folder':
                    old_path = os.path.join(UPLOAD_FOLDER, old_filename.rstrip('/'))
                    base_name = old_filename.rstrip('/')
                else:
                    old_path = os.path.join(UPLOAD_FOLDER, old_filename)
                    base_name = os.path.basename(old_filename)
                
                if os.path.exists(old_path):
                    if target:
                        target_path = os.path.join(UPLOAD_FOLDER, target)
                        os.makedirs(target_path, exist_ok=True)
                        if item_type == 'folder':
                            new_filename = os.path.join(target, base_name) + '/'
                            new_path = os.path.join(target_path, base_name)
                        else:
                            new_filename = os.path.join(target, base_name)
                            new_path = os.path.join(target_path, base_name)
                        new_folder_path = '/' + target
                    else:
                        if item_type == 'folder':
                            new_filename = base_name + '/'
                            new_path = os.path.join(UPLOAD_FOLDER, base_name)
                        else:
                            new_filename = base_name
                            new_path = os.path.join(UPLOAD_FOLDER, base_name)
                        new_folder_path = '/'
                    
                    shutil.move(old_path, new_path)
                    c.execute("UPDATE items SET filename=?, name=?, folder_path=? WHERE id=?", 
                             (new_filename, base_name, new_folder_path, item_id))
                    
                    if item_type == 'folder':
                        old_prefix = old_filename.rstrip('/') + '/'
                        new_prefix = new_filename.rstrip('/') + '/'
                        c.execute("UPDATE items SET filename = REPLACE(filename, ?, ?), folder_path = ? WHERE filename LIKE ?", 
                                 (old_prefix, new_prefix, new_folder_path + '/' + base_name, old_prefix + '%'))
                    
                    success += 1
        except Exception as e:
            print(f"Error moving item {item_id}: {e}")
    
    conn.commit()
    conn.close()
    flash(f"Moved {success} items", "success")
    return redirect(request.referrer or url_for("index"))

@app.route("/remove-from-folder/<int:item_id>")
@admin_required
def remove_from_folder(item_id):
    """Move a file from current folder to root"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT filename, name, type, folder_path FROM items WHERE id=?", (item_id,))
        item = c.fetchone()
        
        if item and item[2] == 'file':
            old_filename = item[0]
            old_path = os.path.join(UPLOAD_FOLDER, old_filename)
            
            if os.path.exists(old_path):
                base_name = os.path.basename(old_filename)
                new_path = os.path.join(UPLOAD_FOLDER, base_name)
                shutil.move(old_path, new_path)
                
                c.execute("UPDATE items SET filename=?, folder_path=? WHERE id=?", 
                         (base_name, '/', item_id))
                conn.commit()
                flash("File moved to root directory", "success")
            else:
                flash("File not found", "error")
        else:
            flash("Only files can be removed from folders", "error")
        
        conn.close()
    except Exception as e:
        flash(f"Error: {str(e)}", "error")
    
    return redirect(request.referrer or url_for("index"))

@app.route("/upload-to-folder", methods=["POST"])
@admin_required
def upload_to_folder():
    """Upload file directly to a specific folder"""
    file_count = 0
    folder_path = request.form.get("folder_path", "")
    
    if 'files' not in request.files:
        flash("No files selected", "error")
        return redirect(url_for("view_folder", folder_path=folder_path))
    
    uploaded_files = request.files.getlist("files")
    
    for file in uploaded_files:
        if file and file.filename:
            if not allowed_file(file.filename):
                flash(f"File type not allowed: {file.filename}", "error")
                continue
            
            filename = secure_filename(file.filename)
            if not filename:
                continue
            
            full_folder_path = os.path.join(UPLOAD_FOLDER, folder_path)
            os.makedirs(full_folder_path, exist_ok=True)
            
            save_path = os.path.join(full_folder_path, filename)
            db_filename = os.path.join(folder_path, filename)
            
            counter = 1
            original = filename
            while os.path.exists(save_path):
                name, ext = os.path.splitext(original)
                filename = f"{name}_{counter}{ext}"
                save_path = os.path.join(full_folder_path, filename)
                db_filename = os.path.join(folder_path, filename)
                counter += 1
            
            try:
                file.save(save_path)
                file_size = os.path.getsize(save_path)
                conn = sqlite3.connect(DB_PATH)
                c = conn.cursor()
                c.execute("""
                    INSERT INTO items (name, filename, date, type, size, star, folder_path) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (filename, db_filename, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "file", file_size, 0, '/' + folder_path))
                conn.commit()
                conn.close()
                file_count += 1
            except Exception as e:
                print(f"Error: {e}")
                if os.path.exists(save_path):
                    os.remove(save_path)
    
    if file_count > 0:
        flash(f"✅ Uploaded {file_count} file(s) to folder", "success")
    return redirect(url_for("view_folder", folder_path=folder_path))

@app.route("/get-folders")
def get_folders():
    folders = []
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT filename FROM items WHERE type='folder'")
        for f in c.fetchall():
            name = f[0].rstrip('/')
            if name:
                folders.append(name)
        conn.close()
    except:
        pass
    return jsonify({'folders': folders})

@app.route("/reset-all")
@admin_required
def reset_all():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            filename TEXT,
            date TEXT,
            star INTEGER DEFAULT 0,
            type TEXT,
            size INTEGER DEFAULT 0,
            folder_path TEXT DEFAULT '/'
        )
    """)
    
    folders_added = 0
    files_added = 0
    
    if os.path.exists(UPLOAD_FOLDER):
        for root, dirs, files in os.walk(UPLOAD_FOLDER):
            for dir_name in dirs:
                rel_path = os.path.relpath(os.path.join(root, dir_name), UPLOAD_FOLDER).replace('\\', '/')
                folder_parent = '/' + os.path.dirname(rel_path) if os.path.dirname(rel_path) != '.' else '/'
                c.execute("""
                    INSERT INTO items (name, filename, date, type, size, star, folder_path) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (os.path.basename(rel_path), rel_path + '/', datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "folder", 0, 0, folder_parent))
                folders_added += 1
            
            for file in files:
                rel_path = os.path.relpath(os.path.join(root, file), UPLOAD_FOLDER).replace('\\', '/')
                file_parent = '/' + os.path.dirname(rel_path) if os.path.dirname(rel_path) != '.' else '/'
                c.execute("""
                    INSERT INTO items (name, filename, date, type, size, star, folder_path) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (os.path.basename(rel_path), rel_path, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "file", os.path.getsize(os.path.join(root, file)), 0, file_parent))
                files_added += 1
    
    conn.commit()
    conn.close()
    flash(f"Reset complete! Added {folders_added} folders and {files_added} files.", "success")
    return redirect(url_for("index"))

@app.route("/debug")
def debug():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM items")
        items = c.fetchall()
        conn.close()
    except:
        items = []
    
    # Get root items count
    root_items = [i for i in items if i[7] == '/']
    
    return {
        'all_items': len(items),
        'root_items': len(root_items),
        'filesystem_storage_mb': get_storage(),
        'database_items': items
    }

if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)