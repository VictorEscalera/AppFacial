from flask import Flask, request, jsonify, send_file
from pymongo import MongoClient
from flask_cors import CORS
import os
import io
import base64
from urllib.parse import unquote
from werkzeug.security import generate_password_hash, check_password_hash

# Opcional: soporte serial controlado por variable de entorno ENABLE_SERIAL
ENABLE_SERIAL = os.environ.get('ENABLE_SERIAL', '0').lower() in ('1', 'true', 'yes')
arduino = None
if ENABLE_SERIAL:
    try:
        import serial
        ARDUINO_PORT = os.environ.get('ARDUINO_PORT', 'COM3')
        ARDUINO_BAUD = int(os.environ.get('ARDUINO_BAUD', '9600'))
        arduino = serial.Serial(ARDUINO_PORT, ARDUINO_BAUD, timeout=1)
        print(f"🤖 [Flask] Conectado al Arduino en {ARDUINO_PORT} a {ARDUINO_BAUD} baudios.")
    except Exception as e:
        arduino = None
        print(f"⚠️ [Flask] Advertencia: No se pudo conectar al Arduino por serial: {e}")

app = Flask(__name__)

# Permite CORS para todos los orígenes (útil en desarrollo)
CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=True)

# --- CONFIGURACIÓN DE MONGODB ---
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")

try:
    client = MongoClient(MONGO_URI)
    db = client['AppFacial']
    coleccion_usuarios = db['Usuarios']
    print("✅ Conexión exitosa a MongoDB")
except Exception as e:
    print(f"❌ Error al conectar a MongoDB: {e}")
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

    if isinstance(foto_input, bytes):
        foto_input = foto_input.decode('utf-8', errors='ignore')

    if isinstance(foto_input, str) and foto_input.startswith('data:'):
        try:
            header, b64 = foto_input.split(',', 1)
            mime = header.split(';')[0].split(':')[1] if ':' in header else 'image/jpeg'
            return b64, mime
        except Exception:
            return foto_input, 'image/jpeg'
    else:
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

        # Si no se envía email, devolver login "admin de pruebas"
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

        # Si ENABLE_SERIAL está activado y hay conexion serial, enviar comando al Arduino
        if ENABLE_SERIAL and arduino:
            try:
                # 'A' coincide con lo que el puente-arduino envía al Arduino
                arduino.write(b'A')
                arduino.flush()
                print("⚡ [Flask] Orden 'A' enviada al Arduino por serial.")
            except Exception as e:
                print(f"⚠️ [Flask] Error enviando serial al Arduino: {e}")

        # Responder normalmente; el control físico por defecto lo hace el puente-arduino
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
        if isinstance(foto_data, str) and ',' in foto_data and not foto_data.strip().startswith('/'):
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
    # Ejecutar en 5001 para no chocar con puente-arduino (5000)
    app.run(host='0.0.0.0', port=5001, debug=True)
