from app import app, db
from app.models import User, Capsule, Files
from flask import send_file, render_template, request, jsonify 
from flask_login import login_user, current_user, logout_user, login_required
import sqlalchemy as sa
from dateutil import parser
import os
import tempfile
import zipfile
from flask_jwt_extended import decode_token, create_access_token, jwt_required, get_jwt_identity
from functools import wraps
from werkzeug.utils import secure_filename
from azure.storage.blob import BlobServiceClient

API_KEY = os.getenv("API_KEY")


@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500


@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.route('/', methods=['GET'])
def index():
    return jsonify({"homepage": "Home Sweet Home"}), 200

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None

        if 'Authorization' in request.headers:
            token = request.headers['Authorization'].split(" ")[1]
        if not token:
            return jsonify({"message": "Token is missing"}), 403
        try:
            decoded_token = decode_token(token)
            current_user = db.session.scalar(
                sa.select(User).where(User.username == decoded_token['sub'])
            )
        except Exception as e:
            return jsonify({"message": "An error occurred"}), 403
        return f(current_user, *args, **kwargs)
    return decorated


@app.route('/login', methods=['POST'])
def login():
    if current_user.is_authenticated:
        return jsonify({"error": "Already logged in"}), 200
    
    data = request.get_json()
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({"Error": "Username and password are required"}), 400
    
    user = db.session.scalar(sa.select(User).where(User.username == data["username"]))
    if user is None or not user.check_password(data["password"]):
        return jsonify({"Error": "Invalid credentials"}), 401
        
    login_user(user)
    access_token = create_access_token(identity=user.username)
    return jsonify({"login": f"{user.username} is logged in", "access_token": access_token}), 200

@app.route('/auth/validate', methods=['GET'])
@jwt_required()
def validate_token():
    current_user = get_jwt_identity()
    return jsonify({"isAuthenticated": True, "user": current_user}), 200

@app.route('/register', methods=['POST'])
def register():
    if current_user.is_authenticated:
        return jsonify({"error": "Already logged in"}), 403
        
    data = request.get_json()
    if not data or 'username' not in data or 'email' not in data or 'password' not in data:
        return jsonify({"Error": "Username, email and password are required"}), 400

    if User.query.filter_by(username=data["username"]).first():
        return jsonify({"Error": "Username already exists"}), 409
    
    if User.query.filter_by(email=data["email"]).first():
        return jsonify({"Error": "Email already exists"}), 409
    
    user = User(username=data["username"], email=data["email"])
    user.set_password(data["password"])
    db.session.add(user)
    db.session.commit()

    user_info = {
        "id": user.id,
        "username": user.username,
        "email": user.email
    }

    return jsonify({"message": "User created successfully", "user": user_info}), 201


@app.route("/logout", methods=['POST'])
@login_required
def logout():
    logout_user()
    return jsonify({"message": "User logged out successfully"}), 200


@app.route('/capsules', methods=['GET'])
@token_required
def listCapsules(current_user):
    capsules = db.session.scalars(sa.select(Capsule).where(Capsule.user_id == current_user.id)).all()
    caps = {}
    if capsules:
        for i, k in enumerate(capsules):
            caps[f"{capsules[i].id}"] = {
                "id": capsules[i].id,
                "name": capsules[i].name,
                "created_at": capsules[i].created_at,
                "expires" : capsules[i].expire,
                "user_id": capsules[i].user_id,
                "owner": capsules[i].owner.username}
        return jsonify(caps), 200
    else:
        return jsonify({"error": "Uh! You have no capsules..."}), 200

@app.route('/capsules/create', methods=['POST'])
@token_required
def createCapsule(current_user):
    data = request.get_json()
    if data:
        try:
            cap = Capsule(name=data["name"], expire=parser.parse(data['expires']), user_id=current_user.id)
            db.session.add(cap)
            db.session.commit()
            capsule_info = {
                "id": cap.id,
                "name": cap.name,
                "created_at": cap.created_at,
                "expires" : cap.expire,
                "user_id": cap.user_id,
                "owner": cap.owner.username
            }
            return jsonify({"message": "Capsule was created", "capsule": capsule_info}), 200
        except Exception as e:
            db.session.rollback()
            return jsonify({"error": "Faild to create Capsule", "details": str(e)}), 500
    else:
        return jsonify({"error": "Capsule data missing"}), 400



@app.route('/capsules/delete/<int:id>', methods=['DELETE'])
@token_required
def deleteCapsule(current_user, id):
    capsule = Capsule.query.get(id)
    if not capsule:
        return jsonify({"error": "capsule not found"}), 404
    
    if capsule.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    
    try:
        db.session.delete(capsule)
        db.session.commit()
        return jsonify({"delete": "Capsule was deleted successfully"}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": "Failed to delete capsule", "message": str(e)}), 500
    

@app.route('/capsules/<int:id>', methods=['GET'])
@token_required
def readCapsule(current_user, id):
    cap = Capsule.query.get(id)

    if not cap:
        return jsonify({"error": "Capsule not found"}), 404

    if cap.user_id == current_user.id:
        return jsonify({
            "id": cap.id,
            "name": cap.name,
            "created_at": cap.created_at.isoformat(), 
            "expires" : cap.expire.isoformat(), 
            "user_id": cap.user_id, 
            "owner": cap.owner.username
        }), 200
    else:
        return jsonify({"error": "you don't own this capsule"}), 403
    

@app.route('/upload-files', methods=['POST'])
@token_required
def upload_files(current_user):
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400
    files = request.files.getlist('file')

    if not files or len(files) == 0:
        return jsonify({"error": "No file selected for uploading"}), 400
    
    try:
        connection_string = 'DefaultEndpointsProtocol=https;AccountName=capsules;AccountKey=BfK5EHMEa6X9OpWrkqibzub7TLYLvZyeA6qxbLLf6XE8RUNfxzzqvW3n+1YglyYfoZNiXdf9IgvW+AStLw0mZw==;EndpointSuffix=core.windows.net'
        blob_service_client = BlobServiceClient.from_connection_string(connection_string)
        container_name = 'capsules-media'

        for file in files:
            if file.filename == '':
                continue
            filename = secure_filename(file.filename)
            blob_client = blob_service_client.get_blob_client(container=container_name, blob=filename)
            blob_client.upload_blob(file.read(), overwrite=True)
            
            file_details = {
                "filename": filename,
                "filepath": f"https://capsules.blob.core.windows.net/{container_name}/{filename}",
                "capsule_id": db.session.scalar(sa.select(Capsule.id).where(Capsule.name == request.args.get('capsuleName')))
            }
            add_To_Files(**file_details)
            print("here")
        return jsonify({"message": "Files uploaded successfully"}), 201
    except Exception as e:
        return jsonify({"error": f"Failed to upload files: {str(e)}"}), 500
    
@app.route('/download-files', methods=['GET'])
@token_required
def download_files(current_user):
    capsule_id = request.args.get('capsule_id')
    if not capsule_id:
        return jsonify({"error": "Capsule ID is required"}), 400

    try:
        files_info = query_database_for_files(capsule_id)
        if not files_info:
            return jsonify({"error": "No files found for the given capsule ID"}), 404
        connection_string = 'DefaultEndpointsProtocol=https;AccountName=capsules;AccountKey=BfK5EHMEa6X9OpWrkqibzub7TLYLvZyeA6qxbLLf6XE8RUNfxzzqvW3n+1YglyYfoZNiXdf9IgvW+AStLw0mZw==;EndpointSuffix=core.windows.net'
        blob_service_client = BlobServiceClient.from_connection_string(connection_string)
        container_name = 'capsules-media'

        with tempfile.TemporaryDirectory() as temp_dir:
            zip_path = os.path.join(temp_dir, f"capsule_{capsule_id}_files.zip")
            with zipfile.ZipFile(zip_path, 'w') as zipf:
                for file_info in files_info:
                    print(file_info.filepath)
                    # Adjusted to use dot notation for accessing attributes
                    blob_client = blob_service_client.get_blob_client(container=container_name, blob=file_info.filename)
                    print(blob_client.exists())
                    download_file_path = os.path.join(temp_dir, file_info.filename)
                    
                    with open(download_file_path, "wb") as download_file:
                        
                        download_file.write(blob_client.download_blob().readall())
                        print("here")
                    zipf.write(download_file_path, arcname=file_info.filename)

            return send_file(zip_path, as_attachment=True, download_name=f"capsule_{capsule_id}_files.zip")

    except Exception as e:
        return jsonify({"error": f"Failed to download files: {str(e)}"}), 500
        

def query_database_for_files(capsule_id):
    files = sa.select(Files).where(Files.capsule_id == capsule_id)
    return db.session.scalars(files).all()

def add_To_Files(filename, filepath, capsule_id):
    try:
        # Create a new File record
        new_file = Files(filename=filename, filepath=filepath, capsule_id=capsule_id)
        
        # Add to the database and commit
        db.session.add(new_file)
        db.session.commit()

        return jsonify({"message": "File details stored successfully", "file_id": new_file.id}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": "Failed to store file details", "details": str(e)}), 500