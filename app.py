from flask import Flask, request, jsonify
from pymongo import MongoClient
from flask_cors import CORS
import os

app = Flask(__name__)
CORS(app) # Permite que tu app de Ionic se comunique con la API sin bloqueos de navegador

# --- CONFIGURACIÓN DE MONGODB ---
# Se mantiene os.environ.get para que cuando lo subas a Vercel jale de forma segura desde las Environment Variables
MONGO_URI = os.environ.get("MONGO_URI")

try:
    client = MongoClient(MONGO_URI)
    # Creamos una base de datos específica para este proyecto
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

        # Validación estricta por si se intenta saltar el formulario
        if not email or not password or not nombre:
            return jsonify({"error": "Todos los campos son obligatorios"}), 400

        # Verificar si el correo ya existe en la base de datos
        usuario_existente = coleccion_usuarios.find_one({"email": email.lower()})
        if usuario_existente:
            return jsonify({"error": "El correo electrónico ya está registrado"}), 400

        # Guardamos los datos directamente en texto plano para el prototipo
        nuevo_usuario = {
            "nombre": nombre,
            "email": email.lower(),
            "password": password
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

        # Tu lógica original: si el correo viene vacío, lo dejamos pasar como Admin local
        if not email:
            return jsonify({
                "mensaje": "Inicio de sesión como Administrador de pruebas",
                "usuario": "Administrador"
            }), 200

        # Buscar al usuario en la colección de MongoDB
        usuario = coleccion_usuarios.find_one({"email": email.lower()})

        # Validación directa de contraseñas en texto plano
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


# Ruta de diagnóstico para verificar que la API corre en internet
@app.route('/', methods=['GET'])
def index():
    return jsonify({
        "status": "API de AppFacial corriendo perfectamente",
        "endpoints": ["/register", "/login"]
    }), 200

if __name__ == '__main__':
    app.run(debug=True, port=5000)
