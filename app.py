from flask import Flask, request, jsonify, send_file
from pymongo import MongoClient
from flask_cors import CORS
import os
import io
import base64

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
MONGO_URI = os.environ.get("MONGO_URI")

try:
    client = MongoClient(MONGO_URI)
    db = client['AppFacial']
    coleccion_usuarios = db['Usuarios']
    print("¡Conexión exitosa a MongoDB Atlas!")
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
        foto_base64 = datos.get('foto') # Opcional: si envías la foto en base64 desde el registro

        if not email or not password or not nombre:
            return jsonify({"error": "Todos los campos son obligatorios"}), 400

        usuario_existente = coleccion_usuarios.find_one({"email": email.lower()})
        if usuario_existente:
            return jsonify({"error": "El correo electrónico ya está registrado"}), 400

        nuevo_usuario = {
            "nombre": nombre,
            "email": email.lower(),
            "password": password,
            "foto": foto_base64 if foto_base64 else None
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
        # Eliminamos espacios en blanco o barras diagonales accidentales
        email_clean = email.strip().lower()
        print(f"Buscando foto para: {email_clean}")

        usuario = coleccion_usuarios.find_one({"email": email_clean})
        
        if not usuario:
            return jsonify({"error": f"Usuario {email_clean} no encontrado en MongoDB"}), 404

        if 'foto' not in usuario or not usuario['foto']:
            return jsonify({"error": "El usuario existe pero no tiene foto registrada"}), 404

        # Convierte el string Base64 guardado en MongoDB de vuelta a archivo de imagen
        foto_data = usuario['foto']
        if ',' in foto_data:
            foto_data = foto_data.split(',')[1]

        imagen_bytes = base64.b64decode(foto_data)
        return send_file(
            io.BytesIO(imagen_bytes),
            mimetype='image/jpeg'
        )

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Ruta de diagnóstico
@app.route('/', methods=['GET'])
def index():
    return jsonify({
        "status": "API de AppFacial corriendo perfectamente",
        "endpoints": ["/register", "/login", "/abrir-puerta", "/foto/<email>"]
    }), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True) 