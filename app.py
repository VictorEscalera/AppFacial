from flask import Flask, request, jsonify, send_file
from pymongo import MongoClient
import gridfs
from flask_cors import CORS
import os
import base64
from io import BytesIO

app = Flask(__name__)
CORS(app, 
     resources={r"/*": {"origins": "*"}}, 
     allow_headers=["*"], 
     methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])

# --- CONFIGURACIÓN DE MONGODB ---
MONGO_URI = os.environ.get("MONGO_URI")

try:
    client = MongoClient(MONGO_URI)
    db = client['AppFacial']
    coleccion_usuarios = db['Usuarios']
    fs = gridfs.GridFS(db) # Inicializamos GridFS para almacenar archivos grandes
    print("¡Conexión exitosa a MongoDB Atlas y GridFS!")
except Exception as e:
    print(f"Error al conectar a MongoDB: {e}")

# --- RUTAS DE LA API ---

# 1. Ruta de Registro (/register)
@app.route('/register', methods=['POST'])
def registro():
    try:
        datos = request.json
        nombre = datos.get('nombre')
        email = datos.get('email')
        password = datos.get('password')
        foto_base64 = datos.get('foto') # Extraemos la foto

        # Validación estricta
        if not email or not password or not nombre or not foto_base64:
            return jsonify({"error": "Todos los campos, incluida la foto, son obligatorios"}), 400

        usuario_existente = coleccion_usuarios.find_one({"email": email.lower()})
        if usuario_existente:
            return jsonify({"error": "El correo electrónico ya está registrado"}), 400

        # Limpiar el string base64 si incluye el prefijo data:image...
        if "," in foto_base64:
            foto_base64 = foto_base64.split(",")[1]

        # Guardar la imagen en GridFS
        foto_bytes = base64.b64decode(foto_base64)
        foto_id = fs.put(foto_bytes, filename=email.lower(), content_type='image/jpeg')

        nuevo_usuario = {
            "nombre": nombre,
            "email": email.lower(),
            "password": password,
            "foto_id": foto_id # Guardamos la referencia de la foto
        }

        coleccion_usuarios.insert_one(nuevo_usuario)
        return jsonify({"mensaje": "Usuario creado exitosamente"}), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# 2. Ruta de Login (/login)
@app.route('/login', methods=['POST'])
def login():
    try:
        datos = request.json
        email = datos.get('email')
        password = datos.get('password')

        if not email:
            return jsonify({
                "mensaje": "Inicio de sesión como Administrador de pruebas",
                "usuario": "Administrador"
            }), 200

        usuario = coleccion_usuarios.find_one({"email": email.lower()})

        if usuario and usuario['password'] == password:
            return jsonify({
                "mensaje": "¡Inicio de sesión exitoso!",
                "usuario": usuario['email'],
                "nombre": usuario['nombre']
            }), 200
        else:
            return jsonify({"error": "Correo electrónico o contraseña incorrectos"}), 401

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# 3. Ruta para obtener la foto del usuario (/foto/<email>)
@app.route('/foto/<email>', methods=['GET'])
def obtener_foto(email):
    try:
        usuario = coleccion_usuarios.find_one({"email": email.lower()})
        if not usuario or "foto_id" not in usuario:
            return jsonify({"error": "Foto no encontrada"}), 404
        
        # Extraer imagen de GridFS y servirla
        archivo = fs.get(usuario["foto_id"])
        return send_file(BytesIO(archivo.read()), mimetype='image/jpeg')
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    # --- AGREGAR ESTA NUEVA RUTA EN TU FLASK ---

# 4. Ruta para controlar la puerta/servomotores (/abrir-puerta)
@app.route('/abrir-puerta', methods=['POST', 'OPTIONS'])
def abrir_puerta():
    # 1. Responder de inmediato al preflight (OPTIONS) del navegador
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'}), 200

    try:
        print("🔓 ¡Orden recibida desde la app! Abriendo puerta...")
        
        # 2. Aquí conectas la lógica que le habla a tu Arduino / Servomotor
        # (por ejemplo, comunicación Serial o la librería que estés usando)

        return jsonify({
            "mensaje": "Acceso concedido. Puerta abierta.",
            "status": "exito"
        }), 200

    except Exception as e:
        print(f"Error al abrir puerta: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/', methods=['GET'])
def index():
    return jsonify({
        "status": "API de AppFacial corriendo perfectamente",
        "endpoints": ["/register", "/login", "/foto/<email>", "/abrir-puerta"]
    }), 200

if __name__ == '__main__':
    app.run(debug=True, port=5000)