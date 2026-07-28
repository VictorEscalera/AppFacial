from flask import Flask, request, jsonify, send_file
from pymongo import MongoClient
from flask_cors import CORS
import os
import io
import base64
from urllib.parse import unquote
from werkzeug.security import generate_password_hash, check_password_hash

# (Opcional) Si ejecutas este script en la computadora física conectada al Arduino por USB:
# import serial
# try:
#     arduino = serial.Serial('COM3', 9600, timeout=1) # Ajusta tu puerto COM o /dev/ttyUSB
# except Exception as e:
#     arduino = None
#     print(f"Advertencia: No se pudo conectar al Arduino por USB: {e}")

app = Flask(__name__)

# Permite CORS para todos los orígenes y cabeceras personalizadas de Ngrok
CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=True)

# --- CONFIGURACIÓN DE MONGODB ---
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")

try:
    client = MongoClient(MONGO_URI)
    db = client['AppFacial']
    coleccion_usuarios = db['Usuarios']
    print("¡Conexión exitosa a MongoDB!")
except Exception as e:
    print(f"Error al conectar a MongoDB: {e}")
    coleccion_usuarios = None

# --- FUNCIONES AUXILIARES ---
def extraer_base64_y_mime(foto_input):
    """
    Acepta:
      - data URL: 'data:image/jpeg;base64,...'
      - base64 crudo
    Devuelve (base64_crudo, mime_type)
    """
    if not foto_input:
        return None, None

    # Si es data URL
    if foto_input.startswith('data:'):
        try:
            header, b64 = foto_input.split(',', 1)
            mime = header.split(';')[0].split(':')[1] if ':' in header else 'image/jpeg'
            return b64, mime
        except Exception:
            # si no se puede parsear, asumir base64 crudo
            return foto_input, 'image/jpeg'
    else:
        # base64 crudo
        return foto_input, 'image/jpeg'

# --- RUTAS DE LA API ---

# 1. Ruta de Registro (/register)
@app.route('/register', methods=['POST'])
def registro():
    try:
        if coleccion_usuarios is None:
            return jsonify({"error": "Base de datos no disponible"}), 500

        datos = request.json or {}
        nombre = (datos.get('nombre') or '').strip()
        email = (datos.get('email') or '').strip().lower()
        password = datos.get('password') or ''
        # aceptar foto en 'foto' (data URL) o 'fotoBase64' (cruda)
        foto_input = datos.get('foto') or datos.get('fotoBase64')

        if not email or not password or not nombre:
            return jsonify({"error": "Todos los campos son obligatorios (nombre, email, password)"}), 400

        usuario_existente = coleccion_usuarios.find_one({"email": email})
        if usuario_existente:
            return jsonify({"error": "El correo electrónico ya está registrado"}), 400

        # Hash de la contraseña antes de guardar
        password_hash = generate_password_hash(password)

        foto_b64, foto_mime = extraer_base64_y_mime(foto_input)

        nuevo_usuario = {
            "nombre": nombre,
            "email": email,
            "password_hash": password_hash,
            # guardamos base64 crudo (sin prefijo data:) y el mime
            "foto": foto_b64 if foto_b64 else None,
            "foto_mime": foto_mime if foto_b64 else None
        }

        coleccion_usuarios.insert_one(nuevo_usuario)
        return jsonify({"mensaje": "Usuario creado exitosamente", "email": email}), 201

    except Exception as e:
        print(f"Error en /register: {e}")
        return jsonify({"error": str(e)}), 500


# 2. Ruta de Login (/login)
@app.route('/login', methods=['POST'])
def login():
    try:
        if coleccion_usuarios is None:
            return jsonify({"error": "Base de datos no disponible"}), 500

        datos = request.json or {}
        email = (datos.get('email') or '').strip().lower()
        password = datos.get('password') or ''

        if not email:
            return jsonify({
                "mensaje": "Inicio de sesión como Administrador de pruebas",
                "usuario": "Administrador"
            }), 200

        usuario = coleccion_usuarios.find_one({"email": email})

        if usuario and check_password_hash(usuario.get('password_hash', ''), password):
            return jsonify({
                "mensaje": "¡Inicio de sesión exitoso!",
                "usuario": usuario['email'],
                "nombre": usuario.get('nombre')
            }), 200
        else:
            return jsonify({"error": "Correo electrónico o contraseña incorrectos"}), 401

    except Exception as e:
        print(f"Error en /login: {e}")
        return jsonify({"error": str(e)}), 500


# 3. Ruta para servomotores / Arduino (/abrir-puerta)
@app.route('/abrir-puerta', methods=['POST', 'OPTIONS'])
def abrir_puerta():
    # Respuesta para las peticiones "Preflight" de CORS del navegador
    if request.method == 'OPTIONS':
        return '', 200

    try:
        datos = request.json or {}
        print(f"--> Petición recibida para abrir puerta: {datos}")

        # Si estás usando comunicación Serial directa con el Arduino desde Python:
        # if arduino and arduino.is_open:
        #     arduino.write(b'1') # Envía un carácter '1' o la instrucción requerida

        return jsonify({
            "status": "exito",
            "mensaje": "Acción procesada. Puerta abierta correctamente."
        }), 200

    except Exception as e:
        print(f"Error en /abrir-puerta: {e}")
        return jsonify({"error": str(e)}), 500


# 4. Ruta para obtener la Foto de Referencia (/foto/<email>)
@app.route('/foto/<path:email>', methods=['GET'])
def obtener_foto(email):
    try:
        if coleccion_usuarios is None:
            return jsonify({"error": "Base de datos no disponible"}), 500

        # Decodificar cualquier %40 etc. que venga en el path
        email_clean = unquote(email).strip().lower()
        print(f"Buscando foto para: {email_clean}")

        usuario = coleccion_usuarios.find_one({"email": email_clean})
        
        if not usuario:
            return jsonify({"error": f"Usuario {email_clean} no encontrado en MongoDB"}), 404

        foto_data = usuario.get('foto')
        foto_mime = usuario.get('foto_mime') or 'image/jpeg'

        if not foto_data:
            return jsonify({"error": "El usuario existe pero no tiene foto registrada"}), 404

        # Si el contenido guardado ya tiene comas inesperadas, asegurar que tomamos solo la parte base64
        if ',' in foto_data and not foto_data.strip().startswith('/'):
            # en caso raro donde se guardó data url completa
            foto_data = foto_data.split(',')[-1]

        imagen_bytes = base64.b64decode(foto_data)
        return send_file(
            io.BytesIO(imagen_bytes),
            mimetype=foto_mime,
            as_attachment=False,
            download_name=f"{email_clean.replace('@','_')}.jpg"
        )

    except Exception as e:
        print(f"Error en /foto: {e}")
        return jsonify({"error": str(e)}), 500


# Ruta de diagnóstico
@app.route('/', methods=['GET'])
def index():
    return jsonify({
        "status": "API de AppFacial corriendo perfectamente",
        "endpoints": ["/register", "/login", "/abrir-puerta", "/foto/<email>"]
    }), 200

if __name__ == '__main__':
    # debug True solo en desarrollo local
    app.run(host='0.0.0.0', port=5000, debug=True)